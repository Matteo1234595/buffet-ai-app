"""Runtime configuration, read exclusively from environment variables.

No secret has a default value: a missing required variable stops the process at startup.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import StrEnum


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class ConfigError(RuntimeError):
    """Raised when the configuration is missing or inconsistent."""


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


def _optional(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def _positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be positive")
    return value


def _csv(name: str, default: str) -> tuple[str, ...]:
    raw = os.environ.get(name, default)
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    environment: Environment
    database_url: str
    oidc_issuer: str
    oidc_audience: str
    oidc_jwks_url: str | None
    oidc_static_public_key_file: str | None
    oidc_algorithms: tuple[str, ...] = ("RS256", "ES256")
    oidc_max_token_lifetime_seconds: int = 3600
    require_mfa_for_admin: bool = True
    mfa_amr_values: tuple[str, ...] = ("mfa",)
    # Claim mapping (ADR-015 §6.2): names of the claims as emitted by the configured IdP.
    oidc_mfa_claim: str = "amr"
    oidc_acr_values: tuple[str, ...] = ()
    oidc_email_claim: str = "email"
    oidc_name_claim: str = "name"
    cors_allowed_origins: tuple[str, ...] = field(default_factory=tuple)
    # Local document storage (M3): absolute directory outside the repository. Unset, the
    # upload endpoint answers 503 and the worker refuses to start.
    document_storage_dir: str | None = None

    def __post_init__(self) -> None:
        if not self.oidc_jwks_url and not self.oidc_static_public_key_file:
            raise ConfigError("Configure FORGE_OIDC_JWKS_URL (or a static key in development/test)")
        static_allowed = {Environment.DEVELOPMENT, Environment.TEST}
        if self.oidc_static_public_key_file and self.environment not in static_allowed:
            raise ConfigError("Static OIDC public keys are allowed only in development and test")
        if self.environment is Environment.PRODUCTION and not self.require_mfa_for_admin:
            raise ConfigError("MFA for owner/admin cannot be disabled in production")
        if "*" in self.cors_allowed_origins and self.environment not in static_allowed:
            raise ConfigError("Wildcard CORS origins are allowed only in development and test")
        if not self.mfa_amr_values:
            raise ConfigError("FORGE_MFA_AMR_VALUES cannot be empty")
        if self.document_storage_dir is not None and not self.document_storage_dir.startswith("/"):
            raise ConfigError("FORGE_DOCUMENT_STORAGE_DIR must be an absolute path")

    @classmethod
    def from_env(cls) -> Settings:
        try:
            # Mandatory: a missing variable must not fall back to a permissive mode (F-05).
            environment = Environment(_required("FORGE_ENV"))
        except ValueError as exc:
            raise ConfigError("FORGE_ENV must be development, test, staging or production") from exc
        return cls(
            environment=environment,
            database_url=_required("FORGE_DATABASE_URL"),
            oidc_issuer=_required("FORGE_OIDC_ISSUER"),
            oidc_audience=_required("FORGE_OIDC_AUDIENCE"),
            oidc_jwks_url=_optional("FORGE_OIDC_JWKS_URL"),
            oidc_static_public_key_file=_optional("FORGE_OIDC_STATIC_PUBLIC_KEY_FILE"),
            oidc_algorithms=_csv("FORGE_OIDC_ALGORITHMS", "RS256,ES256"),
            oidc_max_token_lifetime_seconds=_positive_int("FORGE_OIDC_MAX_TOKEN_LIFETIME", 3600),
            require_mfa_for_admin=_bool("FORGE_REQUIRE_MFA_FOR_ADMIN", True),
            # RFC 8176: only "mfa" asserts multiple factors; hwk/swk/otp can be single (F-09).
            mfa_amr_values=_csv("FORGE_MFA_AMR_VALUES", "mfa"),
            oidc_mfa_claim=_optional("FORGE_OIDC_MFA_CLAIM") or "amr",
            oidc_acr_values=_csv("FORGE_OIDC_ACR_VALUES", ""),
            oidc_email_claim=_optional("FORGE_OIDC_EMAIL_CLAIM") or "email",
            oidc_name_claim=_optional("FORGE_OIDC_NAME_CLAIM") or "name",
            cors_allowed_origins=_csv("FORGE_CORS_ALLOWED_ORIGINS", ""),
            document_storage_dir=_optional("FORGE_DOCUMENT_STORAGE_DIR"),
        )
