from local_search.discovery_parse import (
    feed_parse,
    html_feed_links_extract,
    html_links_extract,
    sitemap_parse,
    url_is_page_like,
    url_normalize,
)
from local_search.robots import (
    robots_rules_for_status,
    robots_rules_parse,
    url_origin,
)


BASE = "https://example.com/blog/post"


def test_url_normalize_resolves_relative_and_drops_fragment() -> None:
    assert url_normalize("../about#team", BASE) == "https://example.com/about"
    assert url_normalize("mailto:me@example.com", BASE) is None
    assert url_normalize("javascript:void(0)", BASE) is None
    assert url_normalize("", BASE) is None


def test_url_is_page_like_skips_binary_files() -> None:
    assert url_is_page_like("https://example.com/page")
    assert url_is_page_like("https://example.com/page.html")
    assert url_is_page_like("https://example.com/v1.2/docs")
    assert not url_is_page_like("https://example.com/photo.JPG")
    assert not url_is_page_like("https://example.com/report.pdf")


def test_html_links_extract_returns_unique_page_links_with_text() -> None:
    html = """
    <a href="/python/release">Python <b>release</b> notes</a>
    <a class='x' href='https://other.test/news'>News</a>
    <a href="/python/release#top">duplicate</a>
    <a href="/logo.png">logo</a>
    <a name="anchor-only">no href</a>
    """

    links = html_links_extract(html, BASE)

    assert [(link.url, link.text) for link in links] == [
        ("https://example.com/python/release", "Python release notes"),
        ("https://other.test/news", "News"),
    ]


def test_html_feed_links_extract_finds_rss_and_atom() -> None:
    html = """
    <link rel="alternate" type="application/rss+xml" href="/feed.xml">
    <link rel="alternate" type="application/atom+xml" href="https://example.com/atom">
    <link rel="stylesheet" type="text/css" href="/style.css">
    """

    assert html_feed_links_extract(html, BASE) == [
        "https://example.com/feed.xml",
        "https://example.com/atom",
    ]


def test_sitemap_parse_urlset_and_index() -> None:
    urlset = """<?xml version="1.0"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://example.com/a</loc></url>
      <url><loc>https://example.com/b.pdf</loc></url>
      <url><loc>https://example.com/c</loc></url>
    </urlset>"""
    index = """<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <sitemap><loc>https://example.com/sitemap-posts.xml</loc></sitemap>
    </sitemapindex>"""

    pages = sitemap_parse(urlset, max_urls=10)
    nested = sitemap_parse(index, max_urls=10)

    assert [page.url for page in pages.pages] == [
        "https://example.com/a",
        "https://example.com/c",
    ]
    assert nested.sitemaps == ("https://example.com/sitemap-posts.xml",)


def test_sitemap_parse_is_bounded_and_tolerates_bad_xml() -> None:
    entries = "".join(
        f"<url><loc>https://example.com/{n}</loc></url>" for n in range(20)
    )

    assert len(sitemap_parse(f"<urlset>{entries}</urlset>", max_urls=5).pages) == 5
    assert sitemap_parse("<not xml", max_urls=5).pages == ()


def test_feed_parse_rss_and_atom() -> None:
    rss = """<rss><channel>
      <item><title>Python 3.14 released</title><link>/news/314</link></item>
      <item><title>No link</title></item>
    </channel></rss>"""
    atom = """<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>Atom post</title>
        <link rel="self" href="https://example.com/self"/>
        <link href="https://example.com/atom-post"/>
      </entry>
    </feed>"""

    rss_entries = feed_parse(rss, "https://example.com/feed.xml", max_entries=10)
    atom_entries = feed_parse(atom, "https://example.com/atom", max_entries=10)

    assert [(e.url, e.text) for e in rss_entries] == [
        ("https://example.com/news/314", "Python 3.14 released"),
    ]
    assert [(e.url, e.text) for e in atom_entries] == [
        ("https://example.com/atom-post", "Atom post"),
    ]


def test_robots_rules_apply_disallow_crawl_delay_and_sitemaps() -> None:
    rules = robots_rules_parse(
        "https://example.com",
        """
        User-agent: *
        Disallow: /private/
        Crawl-delay: 2
        Sitemap: https://example.com/sitemap.xml
        """,
    )

    assert rules.can_fetch("local_search", "https://example.com/public")
    assert not rules.can_fetch("local_search", "https://example.com/private/x")
    assert rules.crawl_delay("local_search") == 2.0
    assert rules.sitemaps == ("https://example.com/sitemap.xml",)


def test_robots_rules_for_agent_specific_block() -> None:
    rules = robots_rules_parse(
        "https://example.com",
        "User-agent: local_search\nDisallow: /\n\nUser-agent: *\nAllow: /\n",
    )

    assert not rules.can_fetch("local_search", "https://example.com/page")


def test_robots_status_rules_follow_rfc_9309() -> None:
    missing = robots_rules_for_status("https://example.com", 404)
    forbidden = robots_rules_for_status("https://example.com", 403)
    server_error = robots_rules_for_status("https://example.com", 503)
    unreachable = robots_rules_for_status("https://example.com", None)

    assert missing.can_fetch("local_search", "https://example.com/x")
    assert forbidden.can_fetch("local_search", "https://example.com/x")
    assert not server_error.can_fetch("local_search", "https://example.com/x")
    assert not unreachable.can_fetch("local_search", "https://example.com/x")


def test_url_origin_keeps_port() -> None:
    assert url_origin("https://Example.com:8443/a?b") == "https://example.com:8443"
