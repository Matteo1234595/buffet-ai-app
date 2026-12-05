"""OIDC access-token verification. Forge never stores passwords."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import jwt
from jwt import PyJWKClient


class InvalidTokenError(Exception):
    """The bearer token is missing, malformed, expired or not issued for Forge."""


@dataclass(frozen=True)
class VerifiedClaims:
    subject: str
    email: str | None
    name: str | None
    amr: tuple[str, ...]


class TokenVerifier(Protocol):
    def verify(self, token: str) -> VerifiedClaims: ...


def _claims_from(payload: dict[str, Any]) -> VerifiedClaims:
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject or len(subject) > 255:
        raise InvalidTokenError("Invalid subject")
    email = payload.get("email")
    name = payload.get("name")
    amr_raw = payload.get("amr", [])
    amr = tuple(str(v) for v in amr_raw) if isinstance(amr_raw, list) else ()
    return VerifiedClaims(
        subject=subject,
        email=email if isinstance(email, str) else None,
        name=name if isinstance(name, str) else None,
        amr=amr,
    )


DEFAULT_MAX_TOKEN_LIFETIME_SECONDS = 3600


class _BaseVerifier:
    def __init__(
        self,
        issuer: str,
        audience: str,
        algorithms: tuple[str, ...],
        *,
        max_lifetime_seconds: int = DEFAULT_MAX_TOKEN_LIFETIME_SECONDS,
    ) -> None:
        if any(alg.upper().startswith("HS") or alg.lower() == "none" for alg in algorithms):
            raise ValueError("Only asymmetric signature algorithms are accepted")
        if max_lifetime_seconds <= 0:
            raise ValueError("The maximum token lifetime must be positive")
        self._issuer = issuer
        self._audience = audience
        self._algorithms = list(algorithms)
        self._max_lifetime = max_lifetime_seconds

    def _decode(self, token: str, key: Any) -> VerifiedClaims:
        try:
            payload = jwt.decode(
                token,
                key=key,
                algorithms=self._algorithms,
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
                leeway=30,
            )
        except jwt.PyJWTError as exc:
            raise InvalidTokenError(type(exc).__name__) from exc
        # F-17: refuse long-lived access tokens even if the IdP is misconfigured.
        if int(payload["exp"]) - int(payload["iat"]) > self._max_lifetime:
            raise InvalidTokenError("TokenLifetimeExceeded")
        return _claims_from(payload)


class JwksTokenVerifier(_BaseVerifier):
    """Production verifier: signing keys fetched (and cached) from the IdP JWKS endpoint."""

    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        audience: str,
        algorithms: tuple[str, ...],
        *,
        max_lifetime_seconds: int = DEFAULT_MAX_TOKEN_LIFETIME_SECONDS,
    ) -> None:
        super().__init__(issuer, audience, algorithms, max_lifetime_seconds=max_lifetime_seconds)
        if not jwks_url.startswith("https://"):
            raise ValueError("The JWKS URL must use HTTPS")
        self._client = PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)

    def verify(self, token: str) -> VerifiedClaims:
        try:
            signing_key = self._client.get_signing_key_from_jwt(token)
        except jwt.PyJWTError as exc:
            raise InvalidTokenError(type(exc).__name__) from exc
        return self._decode(token, signing_key.key)


class StaticKeyTokenVerifier(_BaseVerifier):
    """Development/test verifier with a fixed public key (refused in staging/production)."""

    def __init__(
        self,
        public_key_pem: str,
        issuer: str,
        audience: str,
        algorithms: tuple[str, ...],
        *,
        max_lifetime_seconds: int = DEFAULT_MAX_TOKEN_LIFETIME_SECONDS,
    ) -> None:
        super().__init__(issuer, audience, algorithms, max_lifetime_seconds=max_lifetime_seconds)
        self._key = public_key_pem

    @classmethod
    def from_file(
        cls,
        path: str,
        issuer: str,
        audience: str,
        algorithms: tuple[str, ...],
        *,
        max_lifetime_seconds: int = DEFAULT_MAX_TOKEN_LIFETIME_SECONDS,
    ) -> StaticKeyTokenVerifier:
        return cls(
            Path(path).read_text(encoding="utf-8"),
            issuer,
            audience,
            algorithms,
            max_lifetime_seconds=max_lifetime_seconds,
        )

    def verify(self, token: str) -> VerifiedClaims:
        return self._decode(token, self._key)
