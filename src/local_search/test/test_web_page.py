from email.message import Message

import pytest

from local_search import web_page


class FakeResponse:
    def __init__(
        self,
        body: bytes,
        *,
        url: str = "https://example.com/page",
        content_type: str = "text/html; charset=utf-8",
    ) -> None:
        self.body = body
        self.url = url
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def geturl(self) -> str:
        return self.url

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]


def test_web_page_fetch_returns_normalized_page(monkeypatch) -> None:
    monkeypatch.setattr(
        web_page,
        "urlopen",
        lambda request, timeout: FakeResponse(
            b"""
            <html>
              <head><title>Example Page</title></head>
              <body>
                <p>Current information.</p>
                <script>ignored()</script>
              </body>
            </html>
            """
        ),
    )

    result = web_page.web_page_fetch(
        "https://example.com/page"
    )

    assert result["url"] == "https://example.com/page"
    assert result["title"] == "Example Page"
    assert "Current information." in result["content_text"]
    assert "ignored()" not in result["content_text"]
    assert result["fetched_at"]


def test_web_page_fetch_accepts_plain_text(monkeypatch) -> None:
    monkeypatch.setattr(
        web_page,
        "urlopen",
        lambda request, timeout: FakeResponse(
            b"plain text content",
            content_type="text/plain",
        ),
    )

    result = web_page.web_page_fetch(
        "https://example.com/page"
    )

    assert result["title"] is None
    assert result["content_text"] == "plain text content"


def test_web_page_fetch_rejects_invalid_scheme() -> None:
    with pytest.raises(ValueError, match="http or https"):
        web_page.web_page_fetch("file:///tmp/private.txt")


def test_web_page_fetch_bounds_response_size(monkeypatch) -> None:
    monkeypatch.setattr(
        web_page,
        "urlopen",
        lambda request, timeout: FakeResponse(b"x" * 11),
    )

    with pytest.raises(RuntimeError, match="exceeds 10 bytes"):
        web_page.web_page_fetch(
            "https://example.com/page",
            max_bytes=10,
        )


def test_web_page_fetch_rejects_unsupported_content(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        web_page,
        "urlopen",
        lambda request, timeout: FakeResponse(
            b"%PDF",
            content_type="application/pdf",
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="unsupported web content type",
    ):
        web_page.web_page_fetch(
            "https://example.com/file.pdf"
        )


def test_connection_cut_mid_page_is_a_fetch_error(monkeypatch) -> None:
    """Regression: IncompleteRead escaped, so discovery counted one bad
    weather page as a provider outage and skipped the next six questions."""
    from http.client import IncompleteRead

    import pytest

    class CutResponse(FakeResponse):
        def read(self, size: int = -1) -> bytes:
            raise IncompleteRead(b"partial", 100)

    monkeypatch.setattr(web_page, "urlopen", lambda request, timeout: CutResponse(b""))

    with pytest.raises(web_page.WebFetchError, match="IncompleteRead"):
        web_page.web_page_fetch("https://example.com/page")


@pytest.mark.parametrize(
    ("html", "day"),
    [
        ('<meta property="article:published_time" content="2024-05-31T08:00:00+00:00">', "2024-05-31"),
        ('<meta content="2024-05-31" itemprop="datePublished">', "2024-05-31"),
        ('<script type="application/ld+json">{"datePublished": "2022-01-02"}</script>', "2022-01-02"),
        ('<meta property="article:published_time" content="May 31">', None),
        ("<p>Published 2024-05-31</p>", None),
    ],
)
def test_published_day_comes_from_page_metadata(html, day):
    from local_search.web_page import html_published_get

    assert html_published_get(html) == day
