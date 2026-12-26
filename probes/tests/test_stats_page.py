"""The stats page, shown to visitors as Ecosystem Stats."""

import pytest
from django.core.cache import cache
from django.urls import reverse
from model_bakery import baker

from probes.models import PackageProbe

pytestmark = pytest.mark.django_db


@pytest.fixture()
def profile():
    package = baker.make(
        "package.Package",
        slug="a",
        title="a",
        repo_url="https://github.com/x/a",
    )
    return baker.make(
        PackageProbe,
        package=package,
        python_versions=["3.11", "3.12"],
        python_source=PackageProbe.Source.CLASSIFIERS,
        django_versions=["5.1", "5.2"],
        django_source=PackageProbe.Source.CLASSIFIERS,
        framework_versions={"wagtail": ["7", "8"], "django-cms": ["5.1"]},
        dependencies=[
            {"name": "django", "specifier": ">=5.1", "extra": "", "marker": ""}
        ],
        symbols=[
            {"symbol": "django.urls.path", "count": 3, "library": "django"},
            {
                "symbol": "django.utils.translation.ugettext_lazy",
                "count": 2,
                "library": "django",
            },
            {"symbol": "django.conf.settings.DEBUG", "count": 1, "library": "django"},
        ],
        patterns=[{"pattern": "probe:queryset_filter", "count": 5}],
        libraries=["django"],
        files_scanned=7,
    )


@pytest.fixture(autouse=True)
def empty_cache():
    """The roll-ups are cached, and one test's would answer the next.

    Cleared rather than swapped for a dummy backend, since other apps
    hold named caches that replacing CACHES would take away.
    """
    cache.clear()
    yield
    cache.clear()


@pytest.fixture()
def catalogued(profile):
    """A symbol somebody has curated as removed.

    The gone table has no built-in list any more, so a row only
    appears once a person sets `removed_in` on it in the admin.
    """
    from probes.models import ProbeSymbol

    baker.make(
        ProbeSymbol,
        kind=ProbeSymbol.Kind.SYMBOL,
        library="django",
        name="django.utils.translation.ugettext_lazy",
        removed_in="4.0",
    )
    cache.clear()
    return profile


class TestProbeStatsPage:
    def test_it_needs_no_login(self, client, profile):
        """Public: nothing here is not already on a package page."""
        response = client.get(reverse("probes:stats"))

        assert response.status_code == 200

    def test_it_can_be_indexed_but_not_followed(self, client, profile):
        response = client.get(reverse("probes:stats"))

        assert b'<meta name="robots" content="nofollow">' in response.content
        assert b"noindex" not in response.content

    def test_the_tables_still_ask_not_to_be_indexed(self, client, profile):
        response = client.get(reverse("probes:section", args=["symbols"]))

        assert b"noindex" in response.content

    def test_it_is_titled_ecosystem_stats(self, client, profile):
        response = client.get(reverse("probes:stats"))

        assert b"Ecosystem Stats" in response.content
        assert b"Probe stats" not in response.content

    def test_it_shows_the_version_shares(self, client, profile):
        response = client.get(reverse("probes:stats"))
        content = response.content.decode()

        assert "5.2" in content
        assert "3.12" in content

    def test_it_shows_the_other_framework_shares(self, client, profile):
        response = client.get(reverse("probes:stats"))
        content = response.content.decode()

        assert "Wagtail versions supported" in content
        assert "Django CMS versions supported" in content
        # The cycles from the fixture, drawn as bars.
        assert ">8<" in content
        assert ">5.1<" in content

    def test_counts_in_the_prose_get_thousands_separators(self, client, profile):
        """The numbers in the summary, chart subtitles and "N rows" labels.

        Each is a blocktranslate variable, which the humanize filter has
        to be applied to by hand. Fewer than a thousand of anything is
        made in a test, so the totals are patched and the symbol table is
        padded.
        """
        from unittest.mock import patch

        from probes.stats import Totals

        profile.symbols = [
            {"symbol": f"django.thing_{n}", "count": 1, "library": "django"}
            for n in range(1_200)
        ]
        profile.save()
        cache.clear()
        big = Totals(probed=4_270, with_python=3_116, with_django=2_070)
        with patch("probes.views._totals", return_value=big):
            content = client.get(reverse("probes:stats")).content.decode()

        assert "Of 4,270 profiles, 3,116 name" in content
        assert "share of the 2,070 that say" in content
        assert "1,200 rows" in content
        assert "4270" not in content
        assert "1200 rows" not in content

    def test_it_shows_patterns_and_settings(self, client, profile):
        response = client.get(reverse("probes:stats"))
        content = response.content.decode()

        assert "queryset_filter" in content
        assert "DEBUG" in content

    def test_it_names_the_apis_django_no_longer_has(self, client, profile):
        response = client.get(reverse("probes:stats"))

        assert b"ugettext_lazy" in response.content

    def test_each_table_has_its_own_parameter(self, client, profile):
        response = client.get(reverse("probes:stats"))

        sections = {section["param"] for section in response.context["sections"]}
        assert {"symbols", "settings", "patterns", "deps", "libraries"} <= sections

    def test_an_out_of_range_page_does_not_break_it(self, client, profile):
        response = client.get(
            reverse("probes:stats"),
            {"symbols": 9999},
            HTTP_HX_TARGET="probe-section-symbols",
            **HTMX,
        )

        assert response.status_code == 200

    def test_an_empty_database_says_so_rather_than_erroring(self, client):
        response = client.get(reverse("probes:stats"))

        assert response.status_code == 200
        assert b"No profiles yet" in response.content


class TestColumnsMatchTheirFields:
    """A table's third column must be the field it names."""

    def test_dependencies_report_how_many_require_them(self, client):
        package = baker.make(
            "package.Package", slug="d", title="d", repo_url="https://github.com/x/d"
        )
        baker.make(
            PackageProbe,
            package=package,
            dependencies=[
                {"name": "django", "specifier": "", "extra": "", "marker": ""},
                {"name": "boto3", "specifier": "", "extra": "s3", "marker": ""},
            ],
        )

        response = client.get(reverse("probes:stats"))
        section = next(s for s in response.context["sections"] if s["param"] == "deps")
        rows = {row["label"]: row["values"] for row in section["rows"]}

        # [depended on by, required by]: boto3 is behind an extra.
        assert rows["django"] == [1, 1]
        assert rows["boto3"] == [1, 0]


HTMX = {"HTTP_HX_REQUEST": "true"}


class TestHtmxPaging:
    """Paging swaps one table rather than reloading the page."""

    def test_it_returns_only_the_table_htmx_asked_for(self, client, profile):
        response = client.get(
            reverse("probes:stats"),
            HTTP_HX_TARGET="probe-section-symbols",
            **HTMX,
        )
        body = response.content.decode()

        assert response.status_code == 200
        assert "probe-section-symbols" in body
        # A fragment, not a page: no layout around it, and none of the
        # other five tables came along for the ride.
        assert "</html>" not in body
        assert "probe-section-settings" not in body

    def test_without_htmx_a_query_string_redirects_to_the_bare_page(
        self, client, profile, django_assert_num_queries
    ):
        """Crawlers walked every combination of these and took the site down."""
        url = reverse("probes:stats")
        with django_assert_num_queries(0):
            response = client.get(url, {"symbols": 401, "deps": 11, "gone": 3})

        assert response.status_code == 302
        assert response["Location"] == url

    def test_plain_links_go_to_the_page_holding_the_same_rows(self, client, profile):
        """The overview shows 25 rows a page and the table's own page 50."""
        profile.symbols = [
            {"symbol": f"django.thing_{n:03}", "count": 1, "library": "django"}
            for n in range(130)
        ]
        profile.save()
        cache.clear()
        overview = reverse("probes:stats")
        own_page = reverse("probes:section", kwargs={"section": "symbols"})

        response = client.get(overview)
        section = next(
            s for s in response.context["sections"] if s["param"] == "symbols"
        )
        assert section["next"] == {"href": own_page, "swap": f"{overview}?symbols=2"}
        assert section["last"] == {
            "href": f"{own_page}?page=3",
            "swap": f"{overview}?symbols=6",
        }
        assert f'href="{overview}?' not in response.content.decode()

        swapped = client.get(
            section["last"]["swap"], HTTP_HX_TARGET="probe-section-symbols", **HTMX
        )
        last_rows = [row["label"] for row in swapped.context["section"]["rows"]]
        landed = client.get(section["last"]["href"]).context["section"]
        assert last_rows
        assert set(last_rows) <= {row["label"] for row in landed["rows"]}
        assert 'hx-push-url="false"' in swapped.content.decode()

    def test_a_target_we_do_not_recognise_is_a_404(self, client, profile):
        response = client.get(
            reverse("probes:stats"), HTTP_HX_TARGET="probe-section-nope", **HTMX
        )

        assert response.status_code == 404

    def test_a_target_that_is_not_a_section_renders_the_page(self, client, profile):
        """Something else on the page asking for a swap is not our business."""
        response = client.get(
            reverse("probes:stats"), HTTP_HX_TARGET="search-results", **HTMX
        )

        assert "</html>" in response.content.decode()


class TestSectionPages:
    """Each table also gets a page of its own, with search."""

    @pytest.mark.parametrize(
        "section", ["libraries", "patterns", "settings", "gone", "symbols", "deps"]
    )
    def test_every_section_has_its_own_page(self, client, profile, section):
        response = client.get(reverse("probes:section", kwargs={"section": section}))

        assert response.status_code == 200
        assert response.context["section"]["paginator"] is not None

    def test_it_links_back_from_the_overview(self, client, profile):
        response = client.get(reverse("probes:stats"))
        urls = {section["url"] for section in response.context["sections"]}

        assert urls == {
            reverse("probes:section", kwargs={"section": param})
            for param in [
                "libraries",
                "patterns",
                "settings",
                "gone",
                "symbols",
                "deps",
            ]
        }

    def test_an_unknown_section_is_a_404(self, client, profile):
        response = client.get(reverse("probes:section", kwargs={"section": "nope"}))

        assert response.status_code == 404

    def test_search_narrows_the_rows(self, client, profile):
        url = reverse("probes:section", kwargs={"section": "symbols"})

        everything = client.get(url).context["section"]["paginator"].count
        matching = client.get(url, {"q": "ugettext"}).context["section"]
        labels = [row["label"] for row in matching["rows"]]

        assert matching["paginator"].count < everything
        assert labels == ["django.utils.translation.ugettext_lazy"]

    def test_search_ignores_case(self, client, profile):
        url = reverse("probes:section", kwargs={"section": "symbols"})

        assert client.get(url, {"q": "UGETTEXT"}).context["section"]["rows"]

    def test_search_that_matches_nothing_says_so(self, client, profile):
        url = reverse("probes:section", kwargs={"section": "symbols"})
        response = client.get(url, {"q": "zzzznope"})

        assert response.status_code == 200
        assert response.context["section"]["rows"] == []
        assert "Nothing found." in response.content.decode()

    def test_searching_over_htmx_returns_just_the_table(self, client, profile):
        response = client.get(
            reverse("probes:section", kwargs={"section": "symbols"}),
            {"q": "ugettext"},
            HTTP_HX_TARGET="probe-section-page",
            **HTMX,
        )
        body = response.content.decode()

        assert "</html>" not in body
        assert "ugettext_lazy" in body

    def test_paging_keeps_the_search(self, client, profile):
        """Or page two of a search would quietly be page two of everything."""
        url = reverse("probes:section", kwargs={"section": "symbols"})
        section = client.get(url, {"q": "django", "page": 1}).context["section"]

        for links in [section["next"], section["last"]]:
            for link in (links or {}).values():
                assert "q=django" in link


class TestVersionOrder:
    def test_newest_cycle_first(self, client, profile):
        """Reading starts at the top, and the current releases matter most."""
        response = client.get(reverse("probes:stats"))
        labels = [row.label for row in response.context["django_versions"]]

        assert labels == ["5.2", "5.1"]


class TestRemovalFilter:
    """The gone table filters by the Django version that dropped the API."""

    def url(self):
        return reverse("probes:section", kwargs={"section": "gone"})

    def test_it_offers_only_versions_something_hits(self, client, catalogued):
        """A filter that can return nothing is a filter nobody should see."""
        facets = client.get(self.url()).context["facets"]
        offered = {facet["label"] for facet in facets} - {"All"}

        # The fixture uses ugettext_lazy, which went in 4.0, and nothing
        # that went in any other release.
        assert offered == {"4.0"}
        assert all(facet["count"] for facet in facets)

    def test_choosing_a_version_narrows_the_table(self, client, catalogued):
        response = client.get(self.url(), {"removed_in": "4.0"})
        labels = [row["label"] for row in response.context["section"]["rows"]]

        assert labels == ["django.utils.translation.ugettext_lazy"]

    def test_all_is_chosen_by_default(self, client, profile):
        facets = client.get(self.url()).context["facets"]

        assert facets[0]["label"] == "All"
        assert facets[0]["chosen"] is True

    def test_the_filter_and_the_search_both_apply(self, client, profile):
        response = client.get(self.url(), {"removed_in": "4.0", "q": "zzzznope"})

        assert response.context["section"]["rows"] == []

    def test_sections_without_a_facet_offer_none(self, client, profile):
        response = client.get(reverse("probes:section", kwargs={"section": "patterns"}))

        assert response.context["facets"] == []

    def test_the_table_says_which_version_took_each_symbol(self, client, catalogued):
        response = client.get(self.url())
        row = next(
            row
            for row in response.context["section"]["rows"]
            if row["label"] == "django.utils.translation.ugettext_lazy"
        )

        assert "4.0" in [str(value) for value in row["values"]]

    def test_gone_is_the_last_table_on_the_overview(self, client, profile):
        """It is the most opinionated one, so it reads last."""
        sections = client.get(reverse("probes:stats")).context["sections"]

        assert sections[-1]["param"] == "gone"


class TestKnownRemovals:
    """The table of what Django removed and when, which ships empty."""

    def test_every_version_is_a_feature_release(self):
        """Django removes things in 4.0 or 4.1, never in 4.0.3.

        A three-part version would mean the import read a release
        number out of prose it did not understand.
        """
        import re

        from probes.removals import REMOVED_IN

        assert REMOVED_IN
        assert [
            v for v in REMOVED_IN.values() if not re.fullmatch(r"\d+\.\d+", v)
        ] == []

    def test_it_covers_what_packages_still_reach_for(self):
        """The handful that matter, so a thin import is noticed."""
        from probes.removals import removed_in

        assert removed_in("django.conf.urls.url") == "4.0"
        assert removed_in("django.utils.translation.ugettext_lazy") == "4.0"
        assert removed_in("django.core.urlresolvers.reverse") == "2.0"
        assert removed_in("django.utils.six") == "3.0"

    def test_what_we_do_not_know_stays_blank(self):
        from probes.removals import removed_in

        assert removed_in("django.db.models.CharField") == ""
        assert removed_in("django.core.mail.outbox") == ""

    def test_a_module_covers_what_lived_in_it(self, monkeypatch):
        from probes import removals

        monkeypatch.setattr(removals, "REMOVED_IN", {"django.core.urlresolvers": "2.0"})

        assert removals.removed_in("django.core.urlresolvers.reverse") == "2.0"

    def test_an_exact_entry_wins_over_a_prefix(self, monkeypatch):
        from probes import removals

        monkeypatch.setattr(
            removals,
            "REMOVED_IN",
            {"django.conf.urls": "1.6", "django.conf.urls.url": "4.0"},
        )

        assert removals.removed_in("django.conf.urls.url") == "4.0"
        assert removals.removed_in("django.conf.urls.include") == "1.6"

    def test_curation_in_the_catalogue_wins(self, profile):
        from probes import stats
        from probes.models import ProbeSymbol

        baker.make(
            ProbeSymbol,
            kind=ProbeSymbol.Kind.SYMBOL,
            library="django",
            name="django.utils.translation.ugettext_lazy",
            removed_in="9.9",
        )
        cache.clear()

        row = next(
            row
            for row in stats.unresolved_rows()
            if row.label == "django.utils.translation.ugettext_lazy"
        )
        assert row.note == "9.9"


class TestGoneRollupReadsTheTable:
    """The page must not import a module to answer a request.

    Resolving each dotted path live meant 4,765 imports on a cache miss
    against production data, which timed the page out, and two in five
    of the answers were wrong anyway.
    """

    def test_it_reports_only_what_somebody_curated(self, catalogued):
        from probes import stats

        assert [row.label for row in stats.unresolved_rows()] == [
            "django.utils.translation.ugettext_lazy"
        ]

    def test_a_live_symbol_never_appears(self, profile):
        from probes import stats

        cache.clear()
        labels = [row.label for row in stats.unresolved_rows()]

        assert "django.db.models.CharField" not in labels
        assert "django.urls.path" not in labels

    def test_it_imports_nothing(self, catalogued, monkeypatch):
        import importlib

        from probes import stats

        def explode(*args, **kwargs):
            raise AssertionError("a page request tried to import a module")

        monkeypatch.setattr(importlib, "import_module", explode)
        stats.unresolved_rows()


class TestNamesThatOnlyLookRemoved:
    """The old check called these removed. None of them are."""

    def test_gis_is_alive_even_without_gdal(self):
        from probes.removals import removed_in

        assert removed_in("django.contrib.gis.db.models.GeometryField") == ""
        assert removed_in("django.contrib.gis.geos.Point") == ""

    def test_an_app_we_do_not_install_is_alive(self):
        from probes.removals import removed_in

        assert removed_in("django.contrib.flatpages.models.FlatPage") == ""

    def test_a_driver_we_do_not_have_is_alive(self):
        from probes.removals import removed_in

        assert removed_in("django.db.backends.mysql.base.DatabaseWrapper") == ""

    def test_something_another_package_bolted_on_is_alive(self):
        """django-cockroachdb and friends patch methods onto Django."""
        from probes.removals import removed_in

        assert removed_in("django.db.models.functions.Coalesce.as_cockroachdb") == ""
        assert removed_in("django.core.cache.cache.ttl") == ""

    def test_a_test_only_name_is_alive(self):
        from probes.removals import removed_in

        assert removed_in("django.core.mail.outbox") == ""


@pytest.fixture()
def two_libraries(profile):
    """A second package scanned for rest_framework as well as Django."""
    package = baker.make(
        "package.Package",
        slug="drf-thing",
        title="drf-thing",
        repo_url="https://github.com/x/drf-thing",
    )
    baker.make(
        PackageProbe,
        package=package,
        symbols=[
            {"symbol": "django.urls.path", "count": 1, "library": "django"},
            {
                "symbol": "rest_framework.serializers.Serializer",
                "count": 4,
                "library": "rest_framework",
            },
        ],
        libraries=["django", "rest_framework"],
    )
    cache.clear()
    return profile


class TestLibraryFilter:
    """The symbols table filters by the library a symbol belongs to."""

    def url(self):
        return reverse("probes:section", kwargs={"section": "symbols"})

    def test_it_offers_the_libraries_something_uses(self, client, two_libraries):
        facets = client.get(self.url()).context["facets"]

        assert [facet["label"] for facet in facets] == [
            "All",
            "django",
            "rest_framework",
        ]
        # Counts are symbols, matching what "All" counts.
        assert facets[0]["count"] == 3
        assert facets[2]["count"] == 1

    def test_django_comes_first_even_with_fewer_symbols(self):
        from probes.stats import Row, symbol_libraries

        rows = [
            Row(label="wagtail.a", library="wagtail", packages=1),
            Row(label="wagtail.b", library="wagtail", packages=1),
            Row(label="django.a", library="django", packages=1),
        ]

        assert [row.label for row in symbol_libraries(rows)] == ["django", "wagtail"]

    def test_choosing_a_library_narrows_the_table(self, client, two_libraries):
        response = client.get(self.url(), {"library": "rest_framework"})
        labels = [row["label"] for row in response.context["section"]["rows"]]

        assert labels == ["rest_framework.serializers.Serializer"]

    def test_the_filter_and_the_search_both_apply(self, client, two_libraries):
        response = client.get(self.url(), {"library": "rest_framework", "q": "path"})

        assert response.context["section"]["rows"] == []

    def test_a_symbol_stored_without_a_library_is_read_off_its_path(
        self, client, profile
    ):
        """Older profiles predate the library key."""
        profile.symbols = [{"symbol": "ninja.NinjaAPI", "count": 2}]
        profile.save()
        cache.clear()

        facets = client.get(self.url()).context["facets"]

        assert "ninja" in [facet["label"] for facet in facets]

    def test_the_overview_links_to_each_library(self, client, two_libraries):
        """The buttons on the overview open the symbols page narrowed."""
        sections = client.get(reverse("probes:stats")).context["sections"]
        symbols = next(s for s in sections if s["param"] == "symbols")

        assert [f["label"] for f in symbols["facets"]] == ["django", "rest_framework"]
        assert symbols["facets"][1]["url"] == self.url() + "?library=rest_framework"

    def test_tables_without_a_filter_get_no_buttons(self, client, two_libraries):
        sections = client.get(reverse("probes:stats")).context["sections"]
        patterns = next(s for s in sections if s["param"] == "patterns")

        assert "facets" not in patterns
