import pytest

from local_search import web_page
from local_search.url_safety import (
    UnsafeUrlError,
    address_is_public,
    url_public_validate,
)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.5",
        "192.168.1.60",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "fd00::1",
        "::ffff:192.168.1.1",
        "224.0.0.1",
        "not-an-ip",
    ],
)
def test_non_public_addresses_are_rejected(address: str) -> None:
    assert address_is_public(address) is False


@pytest.mark.parametrize("address", ["93.184.216.34", "2606:4700::1111"])
def test_public_addresses_are_accepted(address: str) -> None:
    assert address_is_public(address) is True


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:11434/api/tags",
        "http://app.localhost/",
        "http://127.0.0.1:8765/",
        "http://[::1]/",
        "http://192.168.1.60:8765/search/",
        "http://169.254.169.254/latest/meta-data/",
    ],
)
def test_local_and_private_urls_are_rejected(url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        url_public_validate(url, resolver=lambda host: ["93.184.216.34"])


def test_hostname_resolving_to_private_address_is_rejected() -> None:
    with pytest.raises(UnsafeUrlError, match="non-public"):
        url_public_validate(
            "https://intranet.example/",
            resolver=lambda host: ["93.184.216.34", "10.0.0.7"],
        )


def test_public_hostname_is_accepted() -> None:
    url_public_validate(
        "https://example.com/",
        resolver=lambda host: ["93.184.216.34"],
    )


def test_web_page_fetch_blocks_private_address_before_connecting(
    monkeypatch,
) -> None:
    def never_called(request, timeout):
        raise AssertionError("must not connect")

    monkeypatch.setattr(web_page, "urlopen", never_called)

    with pytest.raises(UnsafeUrlError):
        web_page.web_page_fetch("http://127.0.0.1:11434/")


def test_web_page_fetch_can_explicitly_allow_private_networks(
    monkeypatch,
) -> None:
    from local_search.test.test_web_page import FakeResponse

    monkeypatch.setattr(
        web_page,
        "urlopen",
        lambda request, timeout: FakeResponse(
            b"<p>local page</p>",
            url="http://127.0.0.1:8000/",
        ),
    )

    page = web_page.web_page_fetch(
        "http://127.0.0.1:8000/",
        allow_private_networks=True,
    )

    assert page["content_text"] == "local page"


def test_redirect_to_private_address_is_blocked() -> None:
    handler = web_page._SafeRedirectHandler()
    request = web_page.Request("https://example.com/")
    request.allow_private_networks = False

    with pytest.raises(UnsafeUrlError):
        handler.redirect_request(
            request, None, 302, "Found", {}, "http://192.168.1.1/admin"
        )


def test_redirect_to_public_address_is_followed() -> None:
    handler = web_page._SafeRedirectHandler()
    request = web_page.Request("https://example.com/")
    request.allow_private_networks = False

    new_request = handler.redirect_request(
        request, None, 302, "Found", {}, "https://www.example.com/"
    )

    assert new_request.full_url == "https://www.example.com/"
    assert new_request.allow_private_networks is False


def test_redirect_to_non_http_scheme_is_blocked() -> None:
    handler = web_page._SafeRedirectHandler()
    request = web_page.Request("https://example.com/")

    with pytest.raises(ValueError, match="http or https"):
        handler.redirect_request(
            request, None, 302, "Found", {}, "file:///etc/passwd"
        )
