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
    require_mfa_for_admin: bool = True
    mfa_amr_values: tuple[str, ...] = ("mfa", "otp", "hwk", "swk")
    cors_allowed_origins: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.oidc_jwks_url and not self.oidc_static_public_key_file:
            raise ConfigError("Configure FORGE_OIDC_JWKS_URL (or a static key in development/test)")
        static_allowed = {Environment.DEVELOPMENT, Environment.TEST}
        if self.oidc_static_public_key_file and self.environment not in static_allowed:
            raise ConfigError("Static OIDC public keys are allowed only in development and test")
        if self.environment is Environment.PRODUCTION and not self.require_mfa_for_admin:
            raise ConfigError("MFA for owner/admin cannot be disabled in production")

    @classmethod
    def from_env(cls) -> Settings:
        try:
            environment = Environment(os.environ.get("FORGE_ENV", "development"))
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
            require_mfa_for_admin=_bool("FORGE_REQUIRE_MFA_FOR_ADMIN", True),
            mfa_amr_values=_csv("FORGE_MFA_AMR_VALUES", "mfa,otp,hwk,swk"),
            cors_allowed_origins=_csv("FORGE_CORS_ALLOWED_ORIGINS", ""),
        )
