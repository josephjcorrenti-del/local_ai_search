"""Build the configured retrieval providers from config.ini.

Order: topic wikis and Wikipedia (free; ``[retrieval] wiki_first``), then
provider-independent discovery, then
one paid search: Tavily or Exa, whichever has used less of its monthly
budget (``[retrieval] balance_paid``). While enough paid searches are left,
the paid search goes before discovery (``search_budget``). A later provider is used only when
the earlier ones together return fewer than ``[retrieval] min_results``.
"""

from __future__ import annotations

import configparser
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from local_search.config import _config_path
from local_search.discovery import DiscoveryPolicy, DiscoveryProvider
from local_search.wikipedia import WikipediaProvider, WikipediaSettings
from local_search.wikis import WikiRules, WikiSite, WikisProvider
from local_search.exa import (
    DEFAULT_KEY_FILE as EXA_DEFAULT_KEY_FILE,
    MICRODOLLARS,
    ExaProvider,
    ExaSettings,
    exa_api_key_get,
)
from local_search.provider_usage import ProviderUsageLedger
from local_search.result_filter import (
    DEFAULT_EXCLUDED_DOMAINS,
    DEFAULT_MAX_PER_SITE,
    ResultFilterSettings,
    domains_parse,
    results_filter,
)
from local_search.retrieval_chain import (
    PROVIDER_STATE_PATH,
    RETRIEVAL_STATE_DIR,
    ResultFilter,
)
from local_search.provider_state import ProviderStateStore
from local_search.search_budget import SearchBudget, search_budget_get
from local_search.search_provider import SearchProvider
from local_search.tavily import (
    DEFAULT_KEY_FILE,
    TavilyProvider,
    TavilySettings,
    tavily_api_key_get,
)


PROVIDER_USAGE_PATH = RETRIEVAL_STATE_DIR / "provider_usage.json"


@dataclass(frozen=True)
class RetrievalSettings:
    """Options from the [retrieval] section of config.ini."""

    min_results: int = 5
    discovery_enabled: bool = True
    excluded_domains: tuple[str, ...] = DEFAULT_EXCLUDED_DOMAINS
    latin_script_only: bool = True
    max_results_per_site: int = DEFAULT_MAX_PER_SITE
    discovery_max_seconds: float = DiscoveryPolicy.max_run_seconds
    demoted_domains: tuple[str, ...] = ("quora.com",)
    balance_paid: bool = True
    paid_search_reserve: int = 500
    enough_after_paid: int = 3
    wiki_first: bool = True
    # Set from [wikipedia] language, not from [retrieval].
    wikipedia_language: str = "en"

    @property
    def result_filter_settings(self) -> ResultFilterSettings:
        return ResultFilterSettings(
            excluded_domains=self.excluded_domains,
            latin_script_only=self.latin_script_only,
            max_per_site=self.max_results_per_site,
            wikipedia_language=self.wikipedia_language,
        )

    def __post_init__(self) -> None:
        if self.min_results < 1:
            raise ValueError("[retrieval] min_results must be at least 1")

        if self.max_results_per_site < 1:
            raise ValueError("[retrieval] max_results_per_site must be at least 1")

        if self.paid_search_reserve < 0:
            raise ValueError("[retrieval] paid_search_reserve cannot be negative")

        if self.enough_after_paid < 1:
            raise ValueError("[retrieval] enough_after_paid must be at least 1")

        if self.discovery_max_seconds <= 0:
            raise ValueError("[retrieval] discovery_max_seconds must be above 0")


def _parser_load(config_path: Path | None) -> configparser.ConfigParser:
    parser = configparser.ConfigParser()
    parser.read(config_path or _config_path())
    return parser


def retrieval_settings_load(config_path: Path | None = None) -> RetrievalSettings:
    parser = _parser_load(config_path)

    if "retrieval" not in parser:
        return RetrievalSettings()

    section = parser["retrieval"]
    excluded = section.get("excluded_domains")
    return RetrievalSettings(
        min_results=section.getint("min_results", 5),
        discovery_enabled=section.getboolean("discovery_enabled", True),
        excluded_domains=(
            DEFAULT_EXCLUDED_DOMAINS if excluded is None else domains_parse(excluded)
        ),
        latin_script_only=section.getboolean("latin_script_only", True),
        max_results_per_site=section.getint(
            "max_results_per_site", DEFAULT_MAX_PER_SITE
        ),
        discovery_max_seconds=section.getfloat(
            "discovery_max_seconds", DiscoveryPolicy.max_run_seconds
        ),
        demoted_domains=(
            RetrievalSettings.demoted_domains
            if section.get("demoted_domains") is None
            else domains_parse(section.get("demoted_domains"))
        ),
        balance_paid=section.getboolean("balance_paid", True),
        paid_search_reserve=section.getint(
            "paid_search_reserve", RetrievalSettings.paid_search_reserve
        ),
        enough_after_paid=section.getint(
            "enough_after_paid", RetrievalSettings.enough_after_paid
        ),
        wiki_first=section.getboolean("wiki_first", True),
        wikipedia_language=parser.get("wikipedia", "language", fallback="en").strip() or "en",
    )


def result_filter_build(config_path: Path | None = None) -> ResultFilter:
    """Return the configured filter for the retrieval chain."""
    settings = retrieval_settings_load(config_path).result_filter_settings

    def result_filter(query, results):
        return results_filter(query, results, settings)

    return result_filter


def tavily_settings_load(config_path: Path | None = None) -> TavilySettings:
    parser = _parser_load(config_path)

    if "tavily" not in parser:
        return TavilySettings()

    section = parser["tavily"]

    if "api_key" in section:
        raise ValueError(
            "[tavily] api_key is not allowed in config.ini; set "
            "TAVILY_API_KEY or use key_file"
        )

    return TavilySettings(
        enabled=section.getboolean("enabled", True),
        search_depth=section.get("search_depth", "basic").strip(),
        max_results=section.getint("max_results", 5),
        timeout_seconds=section.getfloat("timeout_seconds", 20.0),
        monthly_credit_budget=section.getint("monthly_credit_budget", 1_000),
        plan_credits=section.getint("plan_credits", 1_000),
        freshness_reserve=section.getint("freshness_reserve", 100),
        key_file=Path(section.get("key_file", str(DEFAULT_KEY_FILE)).strip()),
        language=section.get("language", "").strip().lower(),
    )


def wikipedia_settings_load(config_path: Path | None = None) -> WikipediaSettings:
    parser = _parser_load(config_path)

    if "wikipedia" not in parser:
        return WikipediaSettings()

    section = parser["wikipedia"]
    defaults = WikipediaSettings()
    return WikipediaSettings(
        enabled=section.getboolean("enabled", defaults.enabled),
        language=section.get("language", defaults.language).strip().lower(),
        max_results=section.getint("max_results", defaults.max_results),
        timeout_seconds=section.getfloat("timeout_seconds", defaults.timeout_seconds),
        extract_chars=section.getint("extract_chars", defaults.extract_chars),
        contact=section.get("contact", defaults.contact).strip(),
        ask_ambiguous=section.getboolean("ask_ambiguous", defaults.ask_ambiguous),
        pictures=section.getboolean("pictures", defaults.pictures),
    )


def wiki_sites_load(config_path: Path | None = None) -> tuple[WikiSite, ...]:
    """The topic wikis: one ``[wiki.NAME]`` section each."""
    parser = _parser_load(config_path)
    return tuple(
        WikiSite(
            label=parser[name].get("label", "").strip(),
            names=tuple(
                item.strip() for item in parser[name].get("names", "").split(",") if item.strip()
            ),
            page_url=parser[name].get("page_url", "").strip(),
            api_url=parser[name].get("api_url", "").strip(),
        )
        for name in parser.sections()
        if name.startswith("wiki.") and parser[name].getboolean("enabled", True)
    )


def wiki_rules_build(config_path: Path | None = None) -> WikiRules | None:
    """The rules for the configured wikis, or None when wiki_first is off."""
    if not retrieval_settings_load(config_path).wiki_first:
        return None

    return WikiRules({site.host: site.label for site in wiki_sites_load(config_path)})


def exa_settings_load(config_path: Path | None = None) -> ExaSettings:
    parser = _parser_load(config_path)

    if "exa" not in parser:
        return ExaSettings()

    section = parser["exa"]

    if "api_key" in section:
        raise ValueError(
            "[exa] api_key is not allowed in config.ini; set EXA_API_KEY or use key_file"
        )

    defaults = ExaSettings()
    return ExaSettings(
        enabled=section.getboolean("enabled", defaults.enabled),
        search_type=section.get("search_type", defaults.search_type).strip(),
        max_results=section.getint("max_results", defaults.max_results),
        highlight_chars=section.getint("highlight_chars", defaults.highlight_chars),
        timeout_seconds=section.getfloat("timeout_seconds", defaults.timeout_seconds),
        monthly_budget_dollars=section.getfloat(
            "monthly_budget_dollars", defaults.monthly_budget_dollars
        ),
        plan_dollars=section.getfloat("plan_dollars", defaults.plan_dollars),
        key_file=Path(section.get("key_file", str(EXA_DEFAULT_KEY_FILE)).strip()),
    )


def paid_usage_lines(
    config_path: Path | None = None,
    *,
    usage_path: Path = PROVIDER_USAGE_PATH,
    now: datetime | None = None,
) -> list[str]:
    """This month's use of each paid provider's budget, for ``status``."""
    ledger = ProviderUsageLedger(usage_path)
    checked_at = now or datetime.now(timezone.utc)
    credits = ledger.used("tavily", checked_at)
    dollars = ledger.used("exa", checked_at) / MICRODOLLARS
    return [
        f"tavily: {credits} of {tavily_settings_load(config_path).monthly_credit_budget} credits",
        f"exa: ${dollars:.2f} of ${exa_settings_load(config_path).monthly_budget_dollars:.2f}",
    ]


def search_budget_load(
    providers: list[SearchProvider],
    config_path: Path | None = None,
    *,
    now: datetime | None = None,
) -> SearchBudget:
    """The paid searches left for these providers, and the configured reserve."""
    return search_budget_get(
        providers,
        reserve=retrieval_settings_load(config_path).paid_search_reserve,
        state_store=ProviderStateStore(PROVIDER_STATE_PATH),
        now=now or datetime.now(timezone.utc),
    )


def default_providers_build(
    config_path: Path | None = None,
    *,
    usage_path: Path = PROVIDER_USAGE_PATH,
) -> list[SearchProvider]:
    """Return the providers to pass to ``retrieve`` in their fallback order."""
    retrieval = retrieval_settings_load(config_path)
    tavily = tavily_settings_load(config_path)
    providers: list[SearchProvider] = []

    if retrieval.discovery_enabled:
        providers.append(
            DiscoveryProvider(
                excluded_domains=retrieval.excluded_domains,
                policy=DiscoveryPolicy(max_run_seconds=retrieval.discovery_max_seconds),
            )
        )

    wikipedia = wikipedia_settings_load(config_path)

    if wikipedia.enabled:
        providers.append(WikipediaProvider(settings=wikipedia))

    sites = wiki_sites_load(config_path)

    if sites:
        providers.append(WikisProvider(sites))

    if retrieval.wiki_first:
        # Topic wikis, Wikipedia, then discovery's crawl.
        providers.sort(
            key=lambda p: ("wikis", "wikipedia").index(p.name)
            if p.name in ("wikis", "wikipedia")
            else 2
        )

    if tavily.enabled:
        providers.append(
            TavilyProvider(
                settings=replace(
                    tavily,
                    exclude_domains=retrieval.excluded_domains,
                ),
                ledger=ProviderUsageLedger(usage_path),
                api_key=tavily_api_key_get(tavily.key_file),
            )
        )

    exa = exa_settings_load(config_path)

    if exa.enabled:
        providers.append(
            ExaProvider(
                settings=replace(exa, exclude_domains=retrieval.excluded_domains),
                ledger=ProviderUsageLedger(usage_path),
                api_key=exa_api_key_get(exa.key_file),
            )
        )

    return providers
