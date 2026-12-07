"""OIDC access-token verification. Forge never stores passwords."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import jwt
from jwt import PyJWKClient


class InvalidTokenError(Exception):
    """The bearer token is missing, malformed, expired or not issued for Forge."""


# Claims whose meaning is fixed by RFC 7519 / OIDC Core and that a mapping may not reuse.
RESERVED_CLAIMS = frozenset({"iss", "sub", "aud", "exp", "iat", "nbf", "jti", "acr"})
# OIDC Core §5.1 profile claims: often editable by the user, so never an MFA signal (I-04).
PROFILE_CLAIMS = frozenset(
    {
        "name", "given_name", "family_name", "middle_name", "nickname", "preferred_username",
        "profile", "picture", "website", "email", "email_verified", "gender", "birthdate",
        "zoneinfo", "locale", "phone_number", "phone_number_verified", "address", "updated_at",
    }
)  # fmt: skip
# RFC 8176 methods that are a single factor by themselves (I-04).
SINGLE_FACTOR_METHODS = frozenset({"pwd", "pin", "kba"})
STANDARD_MFA_CLAIM = "amr"
MAX_CLAIM_NAME_LENGTH = 255
MAX_EMAIL_LENGTH = 320
MAX_NAME_LENGTH = 200


@dataclass(frozen=True)
class ClaimMapping:
    """How the claims of a given IdP map to Forge concepts (ADR-015 §6.2).

    Values per IdP belong to configuration and documentation, never to code. The defaults
    reproduce the behaviour before the mapping existed: MFA only through an ``amr`` array
    containing ``mfa`` (RFC 8176), standard ``email`` and ``name`` claims.
    """

    mfa_claim: str = "amr"
    mfa_values: tuple[str, ...] = ("mfa",)
    acr_values: tuple[str, ...] = ()
    email_claim: str = "email"
    name_claim: str = "name"

    def __post_init__(self) -> None:
        for claim in (self.mfa_claim, self.email_claim, self.name_claim):
            if not claim or len(claim) > MAX_CLAIM_NAME_LENGTH or claim != claim.strip():
                raise ValueError("Claim names must be non-empty and without surrounding spaces")
            if claim in RESERVED_CLAIMS:
                raise ValueError("A registered claim cannot be remapped")
        if self.mfa_claim in PROFILE_CLAIMS or self.mfa_claim in {
            self.email_claim,
            self.name_claim,
        }:
            raise ValueError("The MFA claim cannot be a profile claim")
        if SINGLE_FACTOR_METHODS & set(self.mfa_values):
            raise ValueError("Single-factor methods (pwd, pin, kba) cannot assert MFA")
        if not self.mfa_values:
            raise ValueError("At least one MFA value is required")
        if any(not v for v in (*self.mfa_values, *self.acr_values)):
            raise ValueError("MFA and ACR values cannot be empty strings")

    def mfa_asserted(self, payload: dict[str, Any]) -> bool:
        """True if the token asserts multi-factor authentication.

        ``amr`` must be an array of strings (RFC 8176, OIDC Core). A custom (namespaced)
        claim may also be a single string, as some IdPs emit it (review I-03). Any other
        shape asserts nothing. ``acr`` counts only when ``acr_values`` is configured.
        """
        raw = payload.get(self.mfa_claim)
        if isinstance(raw, str) and self.mfa_claim != STANDARD_MFA_CLAIM:
            methods = {raw}
        elif isinstance(raw, list):
            methods = {v for v in raw if isinstance(v, str)}
        else:
            methods = set()
        if methods & set(self.mfa_values):
            return True
        acr = payload.get("acr")
        return bool(self.acr_values) and isinstance(acr, str) and acr in self.acr_values


@dataclass(frozen=True)
class VerifiedClaims:
    issuer: str
    subject: str
    email: str | None
    name: str | None
    mfa: bool


class TokenVerifier(Protocol):
    def verify(self, token: str) -> VerifiedClaims: ...


def _bounded_str(value: object, limit: int) -> str | None:
    return value if isinstance(value, str) and 0 < len(value) <= limit else None


def _claims_from(issuer: str, payload: dict[str, Any], mapping: ClaimMapping) -> VerifiedClaims:
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject or len(subject) > 255:
        raise InvalidTokenError("Invalid subject")
    return VerifiedClaims(
        # The configured issuer, which jwt.decode has checked against "iss".
        issuer=issuer,
        subject=subject,
        email=_bounded_str(payload.get(mapping.email_claim), MAX_EMAIL_LENGTH),
        name=_bounded_str(payload.get(mapping.name_claim), MAX_NAME_LENGTH),
        mfa=mapping.mfa_asserted(payload),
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
        claim_mapping: ClaimMapping | None = None,
    ) -> None:
        if not issuer or len(issuer) > 2048:
            raise ValueError("The issuer must be between 1 and 2048 characters")
        if any(alg.upper().startswith("HS") or alg.lower() == "none" for alg in algorithms):
            raise ValueError("Only asymmetric signature algorithms are accepted")
        if max_lifetime_seconds <= 0:
            raise ValueError("The maximum token lifetime must be positive")
        self._issuer = issuer
        self._audience = audience
        self._algorithms = list(algorithms)
        self._max_lifetime = max_lifetime_seconds
        self._mapping = claim_mapping or ClaimMapping()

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
        return _claims_from(self._issuer, payload, self._mapping)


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
        claim_mapping: ClaimMapping | None = None,
    ) -> None:
        super().__init__(
            issuer,
            audience,
            algorithms,
            max_lifetime_seconds=max_lifetime_seconds,
            claim_mapping=claim_mapping,
        )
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
        claim_mapping: ClaimMapping | None = None,
    ) -> None:
        super().__init__(
            issuer,
            audience,
            algorithms,
            max_lifetime_seconds=max_lifetime_seconds,
            claim_mapping=claim_mapping,
        )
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
        claim_mapping: ClaimMapping | None = None,
    ) -> StaticKeyTokenVerifier:
        return cls(
            Path(path).read_text(encoding="utf-8"),
            issuer,
            audience,
            algorithms,
            max_lifetime_seconds=max_lifetime_seconds,
            claim_mapping=claim_mapping,
        )

    def verify(self, token: str) -> VerifiedClaims:
        return self._decode(token, self._key)
