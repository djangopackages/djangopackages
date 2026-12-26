"""The probe stats pages, shown to visitors as Ecosystem Stats.

Linked from the footer. The overview is indexable; the per-table and
per-symbol pages stay noindex, and the overview asks crawlers not to
follow its links, because there are over ten thousand per-symbol pages
and each one costs a full scan on a cold cache.

Two views over the same six tables: an overview that shows the head of
each, and a page per table that shows all of it with a search box. The
tables are defined once, in SECTIONS, so the two cannot drift.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView

from package.models import Package
from probes import stats as probe_stats
from probes.models import Library


def _totals():
    return probe_stats.rollup("totals")


def _unresolved_rows():
    return probe_stats.rollup("unresolved")


def _gone_label():
    """Not named for a version: the table spans every release."""
    return _("APIs Django has removed")


@dataclass(frozen=True)
class SectionSpec:
    """One table, described once and rendered by both views.

    `columns` pairs each heading with the field it reads, so a table
    that wants "required by" in its third column gets that rather than
    whatever the third field happens to be.
    """

    param: str
    label: str | Callable[[], str]
    columns: tuple[tuple[str, str], ...]
    rows: Callable[[], list]

    # An optional filter offered on the section's own page. `facets`
    # returns one row per value worth offering, counted from the rows
    # themselves, so a value that nothing hits is never shown.
    facet_param: str = ""
    facet_label: str = ""
    facet_field: str = ""
    facets: Callable[[list], list] | None = None

    # Which packages one row stands for, as (package_id, uses), most
    # uses first. Set when the table's labels are worth a page of their
    # own; each label then links to the packages that use it.
    users: Callable[[str], list[tuple[int, int]]] | None = None
    # Whether the second value `users` returns is a count worth showing.
    # A dependency is declared or not, so its page has no uses column.
    counts_uses: bool = True

    @property
    def heading(self) -> str:
        return self.label() if callable(self.label) else self.label

    @property
    def url(self) -> str:
        return reverse("probes:section", kwargs={"section": self.param})

    def users_url(self, label: str) -> str:
        if self.users is None:
            return ""
        return reverse("probes:users", kwargs={"section": self.param, "label": label})


SECTIONS: dict[str, SectionSpec] = {
    spec.param: spec
    for spec in (
        SectionSpec(
            param="libraries",
            label=_("Libraries used"),
            columns=(
                (_("Library"), "label"),
                (_("Packages"), "packages"),
                (_("Uses"), "uses"),
                (_("Scanned for"), "extra"),
            ),
            rows=lambda: probe_stats.rollup("libraries"),
            users=probe_stats.library_users,
        ),
        SectionSpec(
            param="patterns",
            label=_("Patterns"),
            columns=(
                (_("Pattern"), "label"),
                (_("Packages"), "packages"),
                (_("Hits"), "uses"),
            ),
            rows=lambda: probe_stats.rollup("patterns"),
            users=probe_stats.pattern_users,
        ),
        SectionSpec(
            param="settings",
            label=_("Settings read"),
            columns=(
                (_("Setting"), "label"),
                (_("Packages"), "packages"),
                (_("Uses"), "uses"),
            ),
            rows=lambda: probe_stats.rollup("settings"),
            users=probe_stats.setting_users,
        ),
        SectionSpec(
            param="symbols",
            label=_("Symbols"),
            columns=(
                (_("Symbol"), "label"),
                (_("Packages"), "packages"),
                (_("Uses"), "uses"),
            ),
            rows=lambda: probe_stats.rollup("symbols"),
            users=probe_stats.symbol_users,
            facet_param="library",
            facet_label=_("Library"),
            facet_field="library",
            facets=probe_stats.symbol_libraries,
        ),
        SectionSpec(
            param="deps",
            label=_("Declared dependencies"),
            columns=(
                (_("Package"), "label"),
                (_("Depended on by"), "packages"),
                (_("Required by"), "extra"),
            ),
            rows=lambda: probe_stats.rollup("dependencies"),
            users=probe_stats.dependency_users,
            counts_uses=False,
        ),
        # Last, because it is the most opinionated table on the page and
        # the least use as an opening fact about what we scanned.
        SectionSpec(
            param="gone",
            label=_gone_label,
            columns=(
                (_("Symbol"), "label"),
                (_("Packages"), "packages"),
                (_("Uses"), "uses"),
                (_("Removed in"), "note"),
            ),
            rows=_unresolved_rows,
            users=probe_stats.symbol_users,
            facet_param="removed_in",
            facet_label=_("Removed in Django"),
            facet_field="note",
            facets=probe_stats.removal_versions,
        ),
    )
}


def search(rows, query: str) -> list:
    """Rows whose label contains the query, matched without case."""
    needle = query.strip().casefold()
    if not needle:
        return rows
    return [row for row in rows if needle in row.label.casefold()]


class SectionMixin:
    """Shared pagination for the overview and the per-table pages.

    Each table lives in an element whose id is this prefix plus its page
    parameter, which is also what htmx sends back in HX-Target. That
    header is how a view knows which table to re-render, so paging needs
    no extra query parameter.
    """

    section_template_name = "probes/partials/section.html"
    SECTION_PREFIX = "probe-section-"

    def requested_section(self) -> str | None:
        """The page parameter of the one table htmx asked us to swap."""
        htmx = getattr(self.request, "htmx", None)
        target = (htmx.target or "") if htmx else ""
        if not target.startswith(self.SECTION_PREFIX):
            return None
        return target.removeprefix(self.SECTION_PREFIX)

    def build_section(self, spec, rows, *, param, per_page, label=None, url=""):
        """One paginated table, with the bar chart's scale worked out.

        The bars are drawn against the widest row on the page rather
        than the overall maximum, so a long tail is still readable
        instead of collapsing into nothing.
        """
        paginator = Paginator(rows, per_page)
        page = paginator.get_page(self.request.GET.get(param))
        widest = max((row.packages for row in page.object_list), default=0)

        def swap_url(number):
            query = self.request.GET.copy()
            query[param] = number
            return f"{self.request.path}?{query.urlencode()}"

        def page_url(number):
            if not url:
                return swap_url(number)
            # On the overview, the plain link goes to the table's own page.
            # Pages there are longer, so aim for the one with the same rows.
            first_row = (number - 1) * per_page
            target = first_row // ProbeSectionView.PER_PAGE + 1
            if target == 1:
                return url
            return f"{url}?{urlencode({ProbeSectionView.PARAM: target})}"

        def link(number):
            return {"href": page_url(number), "swap": swap_url(number)}

        fields = [field for _heading, field in spec.columns[1:]]

        return {
            "label": spec.heading if label is None else label,
            "columns": [heading for heading, _field in spec.columns],
            "param": param,
            "url": url,
            "dom_id": f"{self.SECTION_PREFIX}{param}",
            "page": page,
            "paginator": paginator,
            "rows": [
                {
                    "label": row.label,
                    "url": spec.users_url(row.label),
                    "values": [getattr(row, field) for field in fields],
                    "width": (row.packages / widest * 100) if widest else 0,
                }
                for row in page.object_list
            ],
            # The overview redirects its own query strings away, so paging
            # there must not leave one in the address bar.
            "push_url": not url,
            "first": link(1) if page.number > 2 else None,
            "last": (
                link(paginator.num_pages)
                if page.number < paginator.num_pages - 1
                else None
            ),
            "previous": (
                link(page.previous_page_number()) if page.has_previous() else None
            ),
            "next": link(page.next_page_number()) if page.has_next() else None,
        }


class ProbeStatsView(SectionMixin, TemplateView):
    """Ecosystem Stats: what the probe profiles add up to.

    No login, because there is nothing here that is not already public
    once a package page shows it. Linked from the footer and indexable,
    but marked nofollow so crawlers stay off the per-symbol pages.

    Every table is its own paginator with its own query parameter, which
    only htmx uses. Six independent parameters make a near-endless set of
    URLs, and crawlers walking them took the site down, so any other
    request with a query string is redirected to the bare page.
    """

    template_name = "probes/stats.html"
    PER_PAGE = 25

    def get(self, request, *args, **kwargs):
        """Swap one table for htmx, render the whole page otherwise.

        Without htmx the paging links go to the table's own page. The
        redirect is temporary on purpose: htmx requests the same URLs,
        and a browser that cached a permanent one would break its paging.
        """
        param = self.requested_section()
        if param is None:
            if request.META.get("QUERY_STRING"):
                return redirect(request.path)
            return super().get(request, *args, **kwargs)
        if param not in SECTIONS:
            raise Http404(f"No probe stats section named {param!r}")

        spec = SECTIONS[param]
        section = self.build_section(
            spec, spec.rows(), param=param, per_page=self.PER_PAGE, url=spec.url
        )
        return render(request, self.section_template_name, {"section": section})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        counts = _totals()
        counts.removed_symbols = len(_unresolved_rows())

        context["totals"] = counts
        context["django_versions"] = probe_stats.rollup("django_versions")
        context["python_versions"] = probe_stats.rollup("python_versions")
        context["django_sources"] = probe_stats.rollup("django_source")
        context["python_sources"] = probe_stats.rollup("python_source")
        context["wagtail_versions"] = probe_stats.rollup("wagtail_versions")
        context["django_cms_versions"] = probe_stats.rollup("django_cms_versions")
        context["libraries"] = Library.objects.filter(scan=True).order_by("import_name")
        context["sections"] = [
            self.overview_section(spec) for spec in SECTIONS.values()
        ]
        return context

    def overview_section(self, spec) -> dict:
        """One table for the overview, with its filters as links.

        The overview does not filter in place; each button opens the
        table's own page already narrowed, so a reader who wants only
        rest_framework gets there in one click instead of having to
        know the filter exists.
        """
        rows = spec.rows()
        section = self.build_section(
            spec, rows, param=spec.param, per_page=self.PER_PAGE, url=spec.url
        )
        if spec.facets is not None:
            section["facet_label"] = spec.facet_label
            section["facets"] = [
                {
                    "label": row.label,
                    "count": row.packages,
                    "url": f"{spec.url}?{urlencode({spec.facet_param: row.label})}",
                }
                for row in spec.facets(rows)
            ]
        return section


class ProbeSectionView(SectionMixin, TemplateView):
    """One table on its own page: all of it, paginated, with a search box.

    The search is a plain substring match on the label done in Python
    rather than in SQL, because the rows it filters are already a cached
    list. Going back to the database to narrow a list we are holding
    would cost a full scan of the JSON to save a few microseconds of
    string matching.
    """

    template_name = "probes/section.html"
    PER_PAGE = 50
    PARAM = "page"

    def get_spec(self):
        try:
            return SECTIONS[self.kwargs["section"]]
        except KeyError:
            raise Http404(
                f"No probe stats section named {self.kwargs['section']!r}"
            ) from None

    def get(self, request, *args, **kwargs):
        """Swap the table for htmx, whether that was paging or searching."""
        spec = self.get_spec()
        if self.requested_section() != self.PARAM:
            return super().get(request, *args, **kwargs)
        return render(
            request, self.section_template_name, {"section": self.section(spec)}
        )

    def chosen_facet(self, spec) -> str:
        """The facet value asked for, if this section offers that filter."""
        if not spec.facet_param:
            return ""
        return self.request.GET.get(spec.facet_param, "")

    def visible_rows(self, spec) -> list:
        """The rows left after the facet filter and the search."""
        rows = spec.rows()
        chosen = self.chosen_facet(spec)
        if chosen:
            rows = [row for row in rows if getattr(row, spec.facet_field) == chosen]
        return search(rows, self.request.GET.get("q", ""))

    def section(self, spec):
        return self.build_section(
            spec,
            self.visible_rows(spec),
            param=self.PARAM,
            per_page=self.PER_PAGE,
            label="",
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        spec = self.get_spec()
        context["spec"] = spec
        context["heading"] = spec.heading
        context["query"] = self.request.GET.get("q", "")
        context["total_rows"] = len(spec.rows())
        context["section"] = self.section(spec)
        context["facets"] = self.facets(spec)
        context["facet_label"] = spec.facet_label
        context["facet_param"] = spec.facet_param
        context["chosen_facet"] = self.chosen_facet(spec)
        return context

    def facets(self, spec) -> list[dict]:
        """The filter buttons, each with the URL that applies it.

        Built from the unfiltered rows, so choosing one does not make
        the others disappear, and only from values something actually
        hit, so none of them leads to an empty table.
        """
        if spec.facets is None:
            return []

        chosen = self.chosen_facet(spec)

        def link(value):
            query = self.request.GET.copy()
            query.pop(self.PARAM, None)
            if value:
                query[spec.facet_param] = value
            else:
                query.pop(spec.facet_param, None)
            encoded = query.urlencode()
            return f"{self.request.path}?{encoded}" if encoded else self.request.path

        rows = spec.rows()
        buttons = [
            {
                "label": _("All"),
                "count": len(rows),
                "url": link(""),
                "chosen": not chosen,
            }
        ]
        buttons += [
            {
                "label": row.label,
                "count": row.packages,
                "url": link(row.label),
                "chosen": row.label == chosen,
            }
            for row in spec.facets(rows)
        ]
        return buttons


class ProbeUsersView(SectionMixin, TemplateView):
    """The packages behind one row of a table: who uses this symbol or library.

    The symbol and library tables say how many packages use a thing.
    This is the page that says which. The package ids and their use
    counts come from one cached query over the profiles; the packages
    themselves are read fresh so the titles and descriptions are current,
    and the search is applied to those in SQL rather than to the
    cached list, since that is where the text lives.
    """

    template_name = "probes/users.html"
    PER_PAGE = 50
    PARAM = "page"
    DOM_PARAM = "users"

    def get_spec(self):
        spec = SECTIONS.get(self.kwargs["section"])
        if spec is None or spec.users is None:
            raise Http404(
                f"No per-package view for probe section {self.kwargs['section']!r}"
            )
        return spec

    def get(self, request, *args, **kwargs):
        spec = self.get_spec()
        if self.requested_section() != self.DOM_PARAM:
            return super().get(request, *args, **kwargs)
        return render(
            request,
            "probes/partials/users.html",
            {"users": self.users(spec, self.kwargs["label"])},
        )

    def usage(self, spec, label: str) -> list[tuple[int, int]]:
        found = probe_stats.cached(
            f"users:{spec.param}:{label}", lambda: spec.users(label)
        )
        if not found:
            raise Http404(f"Nothing in {spec.param} is named {label!r}")
        return found

    def users(self, spec, label: str) -> dict:
        usage = self.usage(spec, label)
        uses = dict(usage)

        packages = Package.objects.filter(id__in=uses)
        query = self.request.GET.get("q", "").strip()
        if query:
            packages = packages.filter(
                Q(title__icontains=query)
                | Q(slug__icontains=query)
                | Q(repo_description__icontains=query)
            )
        by_id = {package.id: package for package in packages}
        # The cached list already has the order; keep it rather than
        # sorting again, so a package's position never depends on the
        # search that found it.
        matched = [by_id[pk] for pk, _count in usage if pk in by_id]

        paginator = Paginator(matched, self.PER_PAGE)
        page = paginator.get_page(self.request.GET.get(self.PARAM))
        widest = max((uses[p.id] for p in page.object_list), default=0)

        def link(number):
            params = self.request.GET.copy()
            params[self.PARAM] = number
            return f"{self.request.path}?{params.urlencode()}"

        return {
            "dom_id": f"{self.SECTION_PREFIX}{self.DOM_PARAM}",
            "page": page,
            "paginator": paginator,
            "counts_uses": spec.counts_uses,
            "total_uses": sum(uses.values()),
            "rows": [
                {
                    "package": package,
                    "uses": uses[package.id],
                    "width": (uses[package.id] / widest * 100) if widest else 0,
                }
                for package in page.object_list
            ],
            "first_url": link(1) if page.number > 2 else "",
            "last_url": (
                link(paginator.num_pages)
                if page.number < paginator.num_pages - 1
                else ""
            ),
            "previous_url": link(page.previous_page_number())
            if page.has_previous()
            else "",
            "next_url": link(page.next_page_number()) if page.has_next() else "",
        }

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        spec = self.get_spec()
        label = self.kwargs["label"]
        users = self.users(spec, label)
        context["spec"] = spec
        context["label"] = label
        context["query"] = self.request.GET.get("q", "")
        context["users"] = users
        context["total_packages"] = len(self.usage(spec, label))
        return context
