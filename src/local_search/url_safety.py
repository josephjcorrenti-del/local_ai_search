"""Reject URLs that point at the local machine or a private network.

Discovery fetches URLs it finds on its own, and the API may later accept
URLs from clients. Neither may be used to reach services that are not on
the public internet, such as the Ollama API, a router admin page, or a
cloud metadata endpoint.

The check resolves the hostname and rejects it when any resolved address
is not globally routable. It is re-applied to every redirect target.
A DNS answer that changes between this check and the connection
(DNS rebinding) is not prevented; that would need a pinned resolver.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
import ipaddress
import socket
from urllib.parse import urlparse


AddressResolver = Callable[[str], Iterable[str]]


class UnsafeUrlError(ValueError):
    """A URL targets a non-public address."""


def host_addresses_resolve(hostname: str) -> list[str]:
    """Return every address a hostname resolves to."""
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"cannot resolve host: {hostname}") from exc

    return sorted({str(info[4][0]) for info in infos})


def address_is_public(address: str) -> bool:
    """Return True for globally routable unicast addresses only."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    return ip.is_global and not ip.is_multicast


def url_public_validate(
    url: str,
    *,
    resolver: AddressResolver | None = None,
) -> None:
    """Raise UnsafeUrlError unless the URL's host is publicly routable."""
    hostname = urlparse(url).hostname

    if not hostname:
        raise UnsafeUrlError("URL must include a hostname")

    host = hostname.strip("[]").rstrip(".").lower()

    if host == "localhost" or host.endswith(".localhost"):
        raise UnsafeUrlError(f"URL targets a local address: {hostname}")

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        addresses: Iterable[str] = [str(literal)]
    else:
        addresses = (resolver or host_addresses_resolve)(host)

    addresses = list(addresses)

    if not addresses:
        raise UnsafeUrlError(f"host has no addresses: {hostname}")

    for address in addresses:
        if not address_is_public(address):
            raise UnsafeUrlError(
                f"URL targets a non-public address: {hostname} ({address})"
            )
