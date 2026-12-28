"""Shop search-result pages in the result filter."""

from local_search.provider_contract import SearchProviderResult
from local_search.result_filter import ResultFilterSettings, results_filter


def test_other_language_wikipedias_are_dropped():
    def kept(host, query="best pie", language="en"):
        result = SearchProviderResult(title="Pie", url=f"https://{host}/wiki/Pie", snippet="best pie")
        settings = ResultFilterSettings(wikipedia_language=language)
        return bool(results_filter(query, [result], settings).kept)

    assert not kept("es.wikipedia.org")
    assert not kept("es.m.wikipedia.org")
    assert not kept("en.wikipedia.org", language="de")
    for host in ("en.wikipedia.org", "en.m.wikipedia.org", "simple.wikipedia.org", "es.example.org"):
        assert kept(host)


def test_lists_of_meanings_are_dropped():
    def kept(snippet):
        result = SearchProviderResult(
            title="Presidential pets", url="https://en.wikipedia.org/wiki/P", snippet=snippet
        )
        return bool(results_filter("presidential pets", [result], ResultFilterSettings()).kept)

    assert not kept("Presidential pets may refer to: United States presidential pets")
    assert kept("Presidential pets are animals. The term may refer to dogs.")


def test_shop_search_pages_are_dropped_but_product_pages_kept():
    from local_search.result_filter import REASON_SEARCH_PAGE, search_page

    assert search_page("https://www.amazon.ca/linux-laptop/s?k=linux+laptop")
    assert search_page("https://www.amazon.com/s?k=thinkpad&ref=nb")
    assert search_page("https://amazon.co.uk/s?k=x")
    # Product and review pages are evidence.
    assert not search_page("https://www.amazon.com/dp/B0CX1234")
    assert not search_page("https://www.amazon.com/s/ref=nb")
    # Only the site name, not any host containing it.
    assert not search_page("https://example.com/s?k=amazon")

    outcome = results_filter(
        "linux laptop",
        [
            SearchProviderResult(
                title="Amazon.ca : linux laptop",
                url="https://www.amazon.ca/linux-laptop/s?k=linux+laptop",
                snippet="linux laptop results",
            )
        ],
        ResultFilterSettings(),
    )

    assert outcome.kept == ()
    assert outcome.dropped == ((REASON_SEARCH_PAGE, 1),)
