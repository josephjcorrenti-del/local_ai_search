import json

from local_search import cli


def test_web_search_json_reports_status_and_attempts(capsys, monkeypatch) -> None:
    monkeypatch.setattr("sys.argv", ["local-search", "web-search", "python release", "--json"])

    assert cli.main() == 0

    payload = json.loads(capsys.readouterr().out)

    assert payload["status"] == "unavailable"
    assert payload["results"] == []
    assert [a["outcome"] for a in payload["attempts"]] == [
        "skipped_network_disabled",
        "skipped_network_disabled",
        "skipped_network_disabled",
        "skipped_network_disabled",
    ]
    assert payload["warnings"]


def test_web_search_passes_fresh_flag(monkeypatch, capsys) -> None:
    from local_search import web_search
    from local_search.retrieval_chain import RetrievalResult

    seen = {}

    def fake_run(query, *, limit, freshness_critical=None, paid=True):
        seen.update(query=query, limit=limit, fresh=freshness_critical)
        return RetrievalResult(query=query, status="zero_results")

    monkeypatch.setattr(web_search, "web_search_run", fake_run)
    monkeypatch.setattr(
        "sys.argv",
        ["local-search", "web-search", "weather", "--fresh", "--limit", "3"],
    )

    assert cli.main() == 0
    assert seen == {"query": "weather", "limit": 3, "fresh": True}
    assert "status: zero_results" in capsys.readouterr().out


def test_web_search_rejects_empty_query(capsys) -> None:
    assert cli.web_search_command("  ", limit=5, json_output=True) == 2


def test_no_paid_wraps_tavily_so_it_makes_no_new_search(monkeypatch) -> None:
    from types import SimpleNamespace

    from local_search import web_search
    from local_search.retrieval_chain import RetrievalResult

    discovery = SimpleNamespace(name="discovery")
    tavily = SimpleNamespace(name="tavily", skip_reason=lambda **kwargs: None)
    seen = {}

    monkeypatch.setattr(web_search, "default_providers_build", lambda path: [discovery, tavily])
    monkeypatch.setattr(web_search, "result_filter_build", lambda path: None)
    monkeypatch.setattr(
        web_search,
        "retrieve",
        lambda query, providers, **kwargs: seen.update(providers=providers)
        or RetrievalResult(query=query, status="zero_results"),
    )

    web_search.web_search_run("q", paid=False)

    wrapped = seen["providers"][1]
    assert seen["providers"][0] is discovery
    assert wrapped.name == "tavily"
    assert wrapped.skip_reason(freshness_critical=False) == "evaluation credit cap reached"

    web_search.web_search_run("q")
    assert seen["providers"][1] is tavily
