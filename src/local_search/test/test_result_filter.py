"""Shop search-result pages in the result filter."""

from local_search.provider_contract import SearchProviderResult
from local_search.result_filter import ResultFilterSettings, results_filter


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
