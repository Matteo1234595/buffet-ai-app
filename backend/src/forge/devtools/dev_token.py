"""Issue signed JWTs for LOCAL development only (no real IdP needed).

The RSA key pair lives in ``backend/.dev-keys/`` (git-ignored) and is created on first
use. The API must run with ``FORGE_ENV=development`` and
``FORGE_OIDC_STATIC_PUBLIC_KEY_FILE`` pointing at ``.dev-keys/public.pem``: the config
guard rejects static keys in any other environment.

Usage::

    python -m forge.devtools.dev_token --subject FORGE-TEST-alice --mfa
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEY_DIR = Path(__file__).resolve().parents[3] / ".dev-keys"
DEV_ISSUER = "https://idp.forge-dev.invalid/"
DEV_AUDIENCE = "forge-api-dev"


def ensure_keys(key_dir: Path = KEY_DIR) -> tuple[bytes, Path]:
    private_path, public_path = key_dir / "private.pem", key_dir / "public.pem"
    if not private_path.exists():
        key_dir.mkdir(mode=0o700, exist_ok=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private_path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        private_path.chmod(0o600)
        public_path.write_bytes(
            key.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )
    return private_path.read_bytes(), public_path


def issue(subject: str, *, email: str | None, mfa: bool, ttl_seconds: int) -> str:
    if not subject.startswith("FORGE-TEST-"):
        raise SystemExit("Development subjects must start with FORGE-TEST- (synthetic data only).")
    private_pem, _ = ensure_keys()
    now = int(time.time())
    claims: dict[str, object] = {
        "iss": DEV_ISSUER,
        "aud": DEV_AUDIENCE,
        "sub": subject,
        "iat": now,
        "exp": now + ttl_seconds,
        "amr": ["pwd", "mfa"] if mfa else ["pwd"],
    }
    if email:
        claims["email"] = email
    return jwt.encode(claims, private_pem, algorithm="RS256")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--email")
    parser.add_argument("--mfa", action="store_true", help="include mfa in amr (owner/admin)")
    parser.add_argument("--ttl", type=int, default=3600)
    args = parser.parse_args()
    print(issue(args.subject, email=args.email, mfa=args.mfa, ttl_seconds=args.ttl))


if __name__ == "__main__":
    main()
