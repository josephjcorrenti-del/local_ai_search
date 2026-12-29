from datetime import datetime, timezone

from local_search.provider_contract import SearchProviderResponse, SearchProviderResult
from local_search.outcome_cache import OutcomeCache
from local_search.provider_state import ProviderStateStore
from local_search.result_filter import ResultFilterSettings, results_filter
from local_search.retrieval_chain import retrieve
from local_search.title_spelling import query_corrected

ASKED = "what is the oddesey about?"


def page(title: str, site: str, text: str = "A long Greek poem.") -> SearchProviderResult:
    return SearchProviderResult(title=title, url=f"https://{site}/p", snippet=text)


PAGES = [page("Odyssey", "a.org"), page("The Odyssey: Summary", "b.org"), page("Homer", "c.org")]


def test_a_name_is_written_as_in_the_titles() -> None:
    assert query_corrected(ASKED, PAGES) == "what is the Odyssey about?"


def test_two_sites_must_agree() -> None:
    assert query_corrected(ASKED, PAGES[:1]) is None
    assert query_corrected(ASKED, [PAGES[0], page("Odyssey", "a.org")]) is None


def test_two_equally_common_spellings_decide_nothing() -> None:
    pages = [page("Smith Smyth", "a.org"), page("Smith Smyth", "b.org")]
    assert query_corrected("who is smithe", pages) is None


def test_words_on_the_pages_and_real_words_stay() -> None:
    assert query_corrected(ASKED, [*PAGES, page("Oddesey", "d.org")]) is None
    lakes = [page("Casino", "a.org"), page("Casino", "b.org")]
    assert query_corrected("what is casein", lakes) is None
    march = [page("Sherman march", "a.org"), page("Sherman march", "b.org")]
    assert query_corrected("shermans march", march) is None


class Exa:
    name = "exa"
    requires_network = False

    def search(self, query, *, limit):
        return SearchProviderResponse(
            provider=self.name, query=query, outcome="results", results=tuple(PAGES[:2])
        )


def test_the_search_keeps_the_pages_and_names_the_corrected_question(tmp_path) -> None:
    def run():
        return retrieve(
            ASKED,
            [Exa()],
            now=datetime(2026, 12, 29, tzinfo=timezone.utc),
            state_store=ProviderStateStore(tmp_path / "state.json"),
            cache=OutcomeCache(tmp_path / "cache.json"),
            artifact_dir=tmp_path / "web",
            indexer=lambda path: {"status": "indexed"},
            result_filter=lambda q, r: results_filter(q, r, ResultFilterSettings()),
        )

    first, again = run(), run()
    assert first.query == again.query == "what is the Odyssey about?"
    assert len(first.results) == len(again.results) == 2
    assert again.status == "cached"
