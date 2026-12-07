"""Configuration guards: unsafe settings are refused at startup."""

from __future__ import annotations

import os

import pytest

from forge.api.app import build_claim_mapping
from forge.config import ConfigError, Environment, Settings


@pytest.fixture(autouse=True)
def _clean_forge_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests start from an empty FORGE_* environment, whatever the developer's shell
    or ``.env`` exports (the Makefile exports every variable of ``.env``)."""
    for name in list(os.environ):
        if name.startswith("FORGE_"):
            monkeypatch.delenv(name)


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "environment": Environment.PRODUCTION,
        "database_url": "postgresql+psycopg://u@h/db",
        "oidc_issuer": "https://idp.example/",
        "oidc_audience": "forge",
        "oidc_jwks_url": "https://idp.example/jwks",
        "oidc_static_public_key_file": None,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_production_defaults_are_valid() -> None:
    assert _settings().require_mfa_for_admin is True


def test_static_key_refused_outside_dev_and_test() -> None:
    for env in (Environment.STAGING, Environment.PRODUCTION):
        with pytest.raises(ConfigError, match="Static"):
            _settings(environment=env, oidc_static_public_key_file="/k.pem")


def test_mfa_cannot_be_disabled_in_production() -> None:
    with pytest.raises(ConfigError, match="MFA"):
        _settings(require_mfa_for_admin=False)


def test_key_source_required() -> None:
    with pytest.raises(ConfigError):
        _settings(oidc_jwks_url=None)


def test_from_env_requires_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("FORGE_ENV", "FORGE_DATABASE_URL", "FORGE_OIDC_ISSUER", "FORGE_OIDC_AUDIENCE"):
        monkeypatch.delenv(name, raising=False)
    # Review F-05: a missing FORGE_ENV must not fall back to development.
    with pytest.raises(ConfigError, match="FORGE_ENV"):
        Settings.from_env()
    monkeypatch.setenv("FORGE_ENV", "production")
    with pytest.raises(ConfigError, match="FORGE_DATABASE_URL"):
        Settings.from_env()


def test_mfa_default_accepts_only_mfa_and_wildcard_cors_refused() -> None:
    # Review F-09 and F-15.
    assert _settings().mfa_amr_values == ("mfa",)
    with pytest.raises(ConfigError, match="CORS"):
        _settings(cors_allowed_origins=("*",))
    with pytest.raises(ConfigError, match="AMR"):
        _settings(mfa_amr_values=())


def test_from_env_parses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORGE_ENV", "staging")
    monkeypatch.setenv("FORGE_DATABASE_URL", "postgresql+psycopg://u@h/db")
    monkeypatch.setenv("FORGE_OIDC_ISSUER", "https://idp.example/")
    monkeypatch.setenv("FORGE_OIDC_AUDIENCE", "forge")
    monkeypatch.setenv("FORGE_OIDC_JWKS_URL", "https://idp.example/jwks")
    monkeypatch.setenv("FORGE_MFA_AMR_VALUES", "mfa, hwk")
    monkeypatch.setenv("FORGE_REQUIRE_MFA_FOR_ADMIN", "yes")
    s = Settings.from_env()
    assert s.environment is Environment.STAGING
    assert s.mfa_amr_values == ("mfa", "hwk")
    assert s.oidc_max_token_lifetime_seconds == 3600
    monkeypatch.setenv("FORGE_OIDC_MAX_TOKEN_LIFETIME", "900")
    assert Settings.from_env().oidc_max_token_lifetime_seconds == 900
    for bad in ("0", "abc"):
        monkeypatch.setenv("FORGE_OIDC_MAX_TOKEN_LIFETIME", bad)
        with pytest.raises(ConfigError):
            Settings.from_env()
    monkeypatch.delenv("FORGE_OIDC_MAX_TOKEN_LIFETIME")
    monkeypatch.setenv("FORGE_ENV", "prod")
    with pytest.raises(ConfigError):
        Settings.from_env()


def test_claim_mapping_defaults_match_previous_behaviour() -> None:
    mapping = build_claim_mapping(_settings())
    assert (mapping.mfa_claim, mapping.mfa_values, mapping.acr_values) == ("amr", ("mfa",), ())
    assert (mapping.email_claim, mapping.name_claim) == ("email", "name")


def test_claim_mapping_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORGE_ENV", "production")
    monkeypatch.setenv("FORGE_DATABASE_URL", "postgresql+psycopg://u@h/db")
    monkeypatch.setenv("FORGE_OIDC_ISSUER", "https://idp.example/")
    monkeypatch.setenv("FORGE_OIDC_AUDIENCE", "forge")
    monkeypatch.setenv("FORGE_OIDC_JWKS_URL", "https://idp.example/jwks")
    monkeypatch.setenv("FORGE_OIDC_MFA_CLAIM", "https://forge.example/mfa")
    monkeypatch.setenv("FORGE_MFA_AMR_VALUES", "otp,hwk")
    monkeypatch.setenv("FORGE_OIDC_ACR_VALUES", "gold, platinum")
    monkeypatch.setenv("FORGE_OIDC_EMAIL_CLAIM", "upn")
    monkeypatch.setenv("FORGE_OIDC_NAME_CLAIM", "preferred_username")
    mapping = build_claim_mapping(Settings.from_env())
    assert mapping.mfa_claim == "https://forge.example/mfa"
    assert mapping.mfa_values == ("otp", "hwk")
    assert mapping.acr_values == ("gold", "platinum")
    assert (mapping.email_claim, mapping.name_claim) == ("upn", "preferred_username")


@pytest.mark.parametrize(
    "overrides",
    [
        {"oidc_mfa_claim": "sub"},
        {"oidc_email_claim": "iss"},
        {"oidc_name_claim": "acr"},
        {"oidc_mfa_claim": " amr"},
        {"oidc_mfa_claim": "x" * 256},
        {"oidc_acr_values": ("",)},
    ],
)
def test_unsafe_claim_mapping_refused(overrides: dict[str, object]) -> None:
    with pytest.raises(ConfigError, match="claim mapping"):
        build_claim_mapping(_settings(**overrides))
