from pathlib import Path

import pytest
import configparser

from local_ai_search.config import (
    AppConfig,
    ConfigError,
    DEFAULT_SEARCH_PROVIDER,
    SUPPORTED_SEARCH_PROVIDERS,
    SearchConfig,
    IntegrationConfig,
    default_config_text,
    load_config,
    validate_config,
    FilesystemConfig
)


def write_config(path: Path, *, provider: str = "local_search") -> None:
    path.write_text(
        f"""
[search]
app_name = local_search
provider = {provider}
default_limit = 10
chunk_size = 1200
chunk_overlap = 200

[ai]
ollama_base_url = http://127.0.0.1:11434
request_timeout_seconds = 120
small_model = phi3:mini
lightweight_model = phi3:mini
large_model = qwen2.5-coder:3b
chat_model = large_model
summary_model = lightweight_model

[integration]
default_mode = integrated
evidence_limit = 5
evidence_max_chars = 4000
evidence_cache_max_age_seconds = 86400

[filesystem]
enabled = true
max_files = 100
max_chars_per_file = 4000
supported_extensions = .md,.txt,.py,.toml,.json,.yaml,.yml
ignored_directories = .git,.venv,__pycache__,node_modules,dist,build
ignored_filenames = .DS_Store
ignored_extensions = .pyc,.so,.dll,.exe,.png,.jpg,.jpeg,.gif,.webp,.svg,.pdf,.zip,.tar,.gz
""".strip(),
        encoding="utf-8",
    )


def filesystem_config_get() -> FilesystemConfig:
    return FilesystemConfig(
        enabled=True,
        max_files=100,
        max_chars_per_file=4000,
        supported_extensions=frozenset({".md", ".txt", ".py"}),
        ignored_directories=frozenset({".git", ".venv"}),
        ignored_filenames=frozenset({".DS_Store"}),
        ignored_extensions=frozenset({".pyc", ".png"}),
    )


def test_default_config_uses_local_search():
    config = load_config()

    assert config.search_provider == DEFAULT_SEARCH_PROVIDER
    assert config.search.provider == "local_search"


def test_supported_providers_document_duckduckgo_as_non_default():
    assert SUPPORTED_SEARCH_PROVIDERS == ("local_search", "duckduckgo")
    assert DEFAULT_SEARCH_PROVIDER == "local_search"


def test_default_config_text_documents_supported_providers():
    text = default_config_text()

    assert "[search]" in text
    assert "provider = local_search" in text
    assert "# - local_search" in text
    assert "# - duckduckgo" in text


def test_load_config_from_file(tmp_path: Path):
    config_path = tmp_path / "config.ini"
    write_config(config_path, provider="duckduckgo")

    config = load_config(config_path)

    assert config.search_provider == "duckduckgo"
    assert config.search.provider == "duckduckgo"
    assert config.integration.evidence_limit == 5
    assert config.integration.evidence_max_chars == 4000
    assert config.integration.evidence_cache_max_age_seconds == 86400


def test_reject_unsupported_provider():
    config = AppConfig(
        search=SearchConfig(
            provider="surprise_engine",
            default_limit=10,
        ),
        integration=IntegrationConfig(
            default_mode="integrated",
            evidence_limit=5,
            evidence_max_chars=4000,
            evidence_cache_max_age_seconds=86400,
        ),
        filesystem=filesystem_config_get(),
    )

    with pytest.raises(ConfigError, match="unsupported search provider"):
        validate_config(config)


def test_reject_missing_config_file(tmp_path: Path):
    config_path = tmp_path / "missing.ini"

    with pytest.raises(ConfigError, match="config file not found"):
        load_config(config_path)


def test_reject_invalid_ini(tmp_path: Path):
    config_path = tmp_path / "config.ini"
    config_path.write_text("provider local_search\n", encoding="utf-8")

    with pytest.raises(configparser.MissingSectionHeaderError):
        load_config(config_path)


def test_reject_nonpositive_evidence_cache_age():
    config = AppConfig(
        search=SearchConfig(
            provider="local_search",
            default_limit=10,
        ),
        integration=IntegrationConfig(
            default_mode="integrated",
            evidence_limit=5,
            evidence_max_chars=4000,
            evidence_cache_max_age_seconds=0,
        ),
        filesystem=filesystem_config_get(),
    )

    with pytest.raises(
        ConfigError,
        match="evidence_cache_max_age_seconds must be greater than zero",
    ):
        validate_config(config)


def test_api_config_defaults_to_loopback_when_section_missing(tmp_path):
    path = tmp_path / "config.ini"
    write_config(path)

    config = load_config(path)

    assert config.api.host == "127.0.0.1"
    assert config.api.port == 8765


def test_api_config_reads_host_and_port(tmp_path):
    path = tmp_path / "config.ini"
    write_config(path)
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n\n[api]\nhost = 0.0.0.0\nport = 9000\n")

    config = load_config(path)

    assert config.api.host == "0.0.0.0"
    assert config.api.port == 9000


@pytest.mark.parametrize("port", ["0", "70000"])
def test_api_config_rejects_invalid_port(tmp_path, port):
    path = tmp_path / "config.ini"
    write_config(path)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"\n\n[api]\nhost = 127.0.0.1\nport = {port}\n")

    with pytest.raises(ConfigError):
        load_config(path)


def test_repository_config_serves_loopback_only():
    assert load_config().api.host == "127.0.0.1"


def test_default_config_text_includes_loopback_api():
    parser = configparser.ConfigParser()
    parser.read_string(default_config_text())

    assert parser.get("api", "host") == "127.0.0.1"

