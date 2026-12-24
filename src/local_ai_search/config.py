from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path


SUPPORTED_SEARCH_PROVIDERS = ("local_search", "duckduckgo")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class SearchConfig:
    provider: str
    default_limit: int


@dataclass(frozen=True)
class IntegrationConfig:
    default_mode: str
    evidence_limit: int
    evidence_max_chars: int
    evidence_cache_max_age_seconds: int
    spelling_fix: bool = True
    sub_questions: bool = True
    sub_question_min_sources: int = 3
    sub_question_max_sources: int = 6


@dataclass(frozen=True)
class ApiConfig:
    host: str = "127.0.0.1"
    port: int = 8765


@dataclass(frozen=True)
class AppConfig:
    search: SearchConfig
    integration: IntegrationConfig
    filesystem: FilesystemConfig
    api: ApiConfig = ApiConfig()

    @property
    def search_provider(self) -> str:
        return self.search.provider


@dataclass(frozen=True)
class FilesystemConfig:
    enabled: bool
    max_files: int
    max_chars_per_file: int
    supported_extensions: frozenset[str]
    ignored_directories: frozenset[str]
    ignored_filenames: frozenset[str]
    ignored_extensions: frozenset[str]


def default_config_path() -> Path:
    return Path(__file__).resolve().parents[2] / "config.ini"


def runtime_data_root(repo_root: Path | None = None) -> Path:
    parser = configparser.ConfigParser()
    config_path = default_config_path()
    parser.read(config_path)

    if "runtime" not in parser:
        raise RuntimeError(f"missing [runtime] section in {config_path}")

    configured_root = Path(parser["runtime"].get("data_root", "data")).expanduser()

    if configured_root.is_absolute():
        return configured_root

    return (repo_root or config_path.parent) / configured_root


def default_config_text() -> str:
    return "\n".join(
        [
            "[search]",
            "app_name = local_search",
            "provider = local_search",
            "",
            "# Supported integration providers:",
            "# - local_search",
            "# - duckduckgo",
            "",
            "default_limit = 10",
            "chunk_size = 1200",
            "chunk_overlap = 200",
            "",
            "[ai]",
            "ollama_base_url = http://127.0.0.1:11434",
            "request_timeout_seconds = 120",
            "",
            "small_model = phi3:mini",
            "lightweight_model = phi3:mini",
            "large_model = qwen2.5:3b",
            "",
            "chat_model = large_model",
            "summary_model = lightweight_model",
            "evidence_temperature = 0.2",
            "",
            "[integration]",
            "default_mode = integrated",
            "evidence_limit = 5",
            "evidence_max_chars = 4000",
            "evidence_cache_max_age_seconds = 86400",
            "[filesystem]",
            "enabled = true",
            "max_files = 100",
            "max_chars_per_file = 4000",
            "supported_extensions = .md,.txt,.py,.toml,.json,.yaml,.yml",
            "ignored_directories = .git,.venv,__pycache__,node_modules,dist,build",
            "ignored_filenames = .DS_Store",
            "ignored_extensions = .pyc,.so,.dll,.exe,.png,.jpg,.jpeg,.gif,.webp,.svg,.pdf,.zip,.tar,.gz",
            "",
            "[api]",
            "# 127.0.0.1 serves this machine only. The API has no login, so",
            "# use 0.0.0.0 only on a trusted network.",
            "host = 127.0.0.1",
            "port = 8765",
            "",
        ]
    )


def _parser_load(path: Path) -> configparser.ConfigParser:
    parser = configparser.ConfigParser()
    read_paths = parser.read(path)

    if not read_paths:
        raise ConfigError(f"config file not found: {path}")

    return parser


def _csv_set_get(
    parser: configparser.ConfigParser,
    section: str,
    option: str,
) -> frozenset[str]:
    value = parser.get(section, option, fallback="")
    return frozenset(
        item.strip()
        for item in value.split(",")
        if item.strip()
    )


def load_config(path: Path | None = None) -> AppConfig:
    config_path = path or default_config_path()
    parser = _parser_load(config_path)

    try:
        config = AppConfig(
            search=SearchConfig(
                provider=parser.get("search", "provider"),
                default_limit=parser.getint("search", "default_limit"),
            ),
            integration=IntegrationConfig(
                default_mode=parser.get("integration", "default_mode"),
                evidence_limit=parser.getint("integration", "evidence_limit"),
                evidence_max_chars=parser.getint("integration", "evidence_max_chars"),
                evidence_cache_max_age_seconds=parser.getint(
                    "integration",
                    "evidence_cache_max_age_seconds",
                ),
                spelling_fix=parser.getboolean(
                    "integration", "spelling_fix", fallback=True
                ),
                sub_questions=parser.getboolean(
                    "integration", "sub_questions", fallback=True
                ),
                sub_question_min_sources=parser.getint(
                    "integration", "sub_question_min_sources", fallback=3
                ),
                sub_question_max_sources=parser.getint(
                    "integration", "sub_question_max_sources", fallback=6
                ),
            ),
            filesystem=FilesystemConfig(
                enabled=parser.getboolean("filesystem", "enabled"),
                max_files=parser.getint("filesystem", "max_files"),
                max_chars_per_file=parser.getint("filesystem", "max_chars_per_file"),
                supported_extensions=_csv_set_get(
                    parser,
                    "filesystem",
                    "supported_extensions",
                ),
                ignored_directories=_csv_set_get(
                    parser,
                    "filesystem",
                    "ignored_directories",
                ),
                ignored_filenames=_csv_set_get(
                    parser,
                    "filesystem",
                    "ignored_filenames",
                ),
                ignored_extensions=_csv_set_get(
                    parser,
                    "filesystem",
                    "ignored_extensions",
                ),
            ),
            api=ApiConfig(
                host=parser.get("api", "host", fallback="127.0.0.1").strip(),
                port=parser.getint("api", "port", fallback=8765),
            ),
        )
    except (configparser.Error, ValueError) as exc:
        raise ConfigError(str(exc)) from exc

    return validate_config(config)


def validate_config(config: AppConfig) -> AppConfig:
    if config.search.provider not in SUPPORTED_SEARCH_PROVIDERS:
        supported = ", ".join(SUPPORTED_SEARCH_PROVIDERS)
        raise ConfigError(
            f"unsupported search provider: {config.search.provider} "
            f"(supported: {supported})"
        )

    if not config.api.host:
        raise ConfigError("[api] host cannot be empty")

    if not 1 <= config.api.port <= 65535:
        raise ConfigError("[api] port must be between 1 and 65535")

    if config.integration.evidence_cache_max_age_seconds <= 0:
        raise ConfigError(
            "evidence_cache_max_age_seconds must be greater than zero"
        )

    return config


_CONFIG = load_config()

DEFAULT_SEARCH_PROVIDER = _CONFIG.search.provider
EVIDENCE_LIMIT = _CONFIG.integration.evidence_limit
EVIDENCE_MAX_CHARS = _CONFIG.integration.evidence_max_chars
SPELLING_FIX = _CONFIG.integration.spelling_fix
SUB_QUESTIONS = _CONFIG.integration.sub_questions
SUB_QUESTION_MIN_SOURCES = _CONFIG.integration.sub_question_min_sources
SUB_QUESTION_MAX_SOURCES = _CONFIG.integration.sub_question_max_sources
EVIDENCE_CACHE_MAX_AGE_SECONDS = (
    _CONFIG.integration.evidence_cache_max_age_seconds
)
FILESYSTEM_MAX_FILES = _CONFIG.filesystem.max_files
FILESYSTEM_MAX_CHARS_PER_FILE = _CONFIG.filesystem.max_chars_per_file