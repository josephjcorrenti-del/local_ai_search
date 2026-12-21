"""robots.txt rules for one site, following RFC 9309.

* 2xx: the rules in the file apply.
* 4xx (including 404): the site has no usable rules; everything is allowed.
* 5xx, network errors, or an unsafe address: the site is treated as
  unreachable and nothing is fetched from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser


@dataclass
class RobotsRules:
    """Parsed robots.txt for one origin."""

    origin: str
    allow_all: bool = False
    disallow_all: bool = False
    parser: RobotFileParser | None = None
    sitemaps: tuple[str, ...] = field(default_factory=tuple)

    def can_fetch(self, user_agent: str, url: str) -> bool:
        if self.disallow_all:
            return False

        if self.allow_all or self.parser is None:
            return True

        return self.parser.can_fetch(user_agent, url)

    def crawl_delay(self, user_agent: str) -> float | None:
        if self.parser is None:
            return None

        delay = self.parser.crawl_delay(user_agent)

        if delay is None:
            rate = self.parser.request_rate(user_agent)

            if rate is not None and rate.requests > 0:
                return rate.seconds / rate.requests

            return None

        try:
            return float(delay)
        except (TypeError, ValueError):
            return None


def url_origin(url: str) -> str:
    """Return scheme://host[:port] for a URL."""
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def robots_url(origin: str) -> str:
    return f"{origin}/robots.txt"


def robots_rules_parse(origin: str, text: str) -> RobotsRules:
    """Build rules from the body of a robots.txt file."""
    parser = RobotFileParser()
    parser.parse(text.splitlines())

    return RobotsRules(
        origin=origin,
        parser=parser,
        sitemaps=tuple(parser.site_maps() or ()),
    )


def robots_rules_for_status(origin: str, status: int | None) -> RobotsRules:
    """Rules to use when robots.txt could not be read."""
    if status is not None and 400 <= status < 500:
        return RobotsRules(origin=origin, allow_all=True)

    return RobotsRules(origin=origin, disallow_all=True)
