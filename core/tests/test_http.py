from unittest.mock import patch

import httpx2

from core import __version__, http


def test_the_agent_names_us_and_the_version():
    assert (
        http.USER_AGENT == f"djangopackages/{__version__} (+https://djangopackages.org)"
    )
    for default in ("python-requests", "python-httpx", "python-urllib"):
        assert default not in http.USER_AGENT


def test_get_and_head_send_it():
    for name in ("get", "head"):
        with patch(f"core.http.httpx2.{name}") as call:
            getattr(http, name)("https://example.org", timeout=3)
        kwargs = call.call_args.kwargs
        assert kwargs["headers"]["User-Agent"] == http.USER_AGENT
        assert kwargs["timeout"] == 3


def test_other_headers_are_kept_and_an_explicit_agent_wins():
    assert http.headers({"Accept": "application/json"}) == {
        "User-Agent": http.USER_AGENT,
        "Accept": "application/json",
    }
    assert http.headers({"User-Agent": "custom"})["User-Agent"] == "custom"


def test_a_client_sends_it():
    client = http.client(timeout=5)
    assert isinstance(client, httpx2.Client)
    assert client.headers["User-Agent"] == http.USER_AGENT


def test_the_pypi_and_ecosystems_clients_send_it():
    from package.pypi import PyPIClient
    from probes.ecosystems import EcosystemsClient

    assert PyPIClient()._session.headers["User-Agent"] == http.USER_AGENT
    eco = EcosystemsClient(contact_email="")
    assert eco._session.headers["User-Agent"] == http.USER_AGENT


def test_the_github_and_gitlab_clients_send_it(settings):
    from package.repos.github import GitHubHandler
    from package.repos.gitlab import GitLabHandler

    settings.GITHUB_TOKEN = ""
    assert GitHubHandler().github.session.headers["User-Agent"] == http.USER_AGENT

    handler = GitLabHandler()
    client = handler.get_client("https://gitlab.example.org/x/y")
    assert client.headers["User-Agent"] == http.USER_AGENT
