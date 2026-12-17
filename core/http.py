"""Outbound HTTP that says who we are.

Every request we make goes out with `USER_AGENT` instead of the HTTP
library's default (`python-httpx2/2.x`, `python-requests/2.x`). Services
block those defaults when bot traffic hides behind them: crates.io
blocked python-requests outright, and packages.ecosyste.ms said in
November 2026 it would block a `python-requests` botnet that may catch
real users too. A unique agent with a URL keeps us out of those blocks
and tells an operator who to contact.

Use `get`/`head` for one-off requests and `client()` for a session.
Pass `headers=` as usual; the user agent is added unless one is given.
"""

from __future__ import annotations

from typing import Any

import httpx2

from core import __version__

USER_AGENT = f"djangopackages/{__version__} (+https://djangopackages.org)"


def headers(extra: Any = None) -> dict[str, str]:
    merged = {"User-Agent": USER_AGENT}
    if extra:
        merged.update(dict(extra))
    return merged


def get(url: str, **kwargs: Any) -> httpx2.Response:
    kwargs["headers"] = headers(kwargs.get("headers"))
    return httpx2.get(url, **kwargs)


def head(url: str, **kwargs: Any) -> httpx2.Response:
    kwargs["headers"] = headers(kwargs.get("headers"))
    return httpx2.head(url, **kwargs)


def client(**kwargs: Any) -> httpx2.Client:
    kwargs["headers"] = headers(kwargs.get("headers"))
    return httpx2.Client(**kwargs)
