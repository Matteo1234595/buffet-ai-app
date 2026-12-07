"""Identify users by (issuer, subject) instead of subject alone (ADR-015 §6.3, TD-02).

- New table ``app_user_identity`` with primary key (issuer, subject). ``app_user.id``
  remains the only key used by memberships, audit and RLS, so a change of IdP never
  touches domain data.
- ``forge_upsert_user`` takes the issuer. A new (issuer, subject) always creates a new
  user: there is no automatic linking by email or by subject (ADR-015 §6.5).
- Existing users are backfilled with the issuer that issued their subjects. That issuer
  comes from the dedicated variable ``FORGE_MIGRATION_BACKFILL_ISSUER`` (or the Alembic
  attribute ``backfill_issuer``), never from the runtime ``FORGE_OIDC_ISSUER``: during a
  change of IdP the runtime value may already name the new IdP, and labelling old
  subjects with it would hand legacy accounts to new users with the same ``sub``
  (review I-01). It must be an exact ``https://`` URL, byte for byte equal to the
  ``iss`` of the tokens, and is required only if ``app_user`` has rows.
- ``app_user.idp_subject`` is deprecated: no longer written, no longer unique, nullable.
  It is kept for one release so that the downgrade can restore it, then removed.

Revision ID: 0005
Revises: 0004
"""

from __future__ import annotations

import logging
import os
import re

from alembic import context, op
from sqlalchemy import text

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

MAX_ISSUER_LENGTH = 2048

CREATE_TABLE = f"""
CREATE TABLE app_user_identity (
    issuer text NOT NULL CHECK (length(issuer) BETWEEN 1 AND {MAX_ISSUER_LENGTH}),
    subject text NOT NULL CHECK (length(subject) BETWEEN 1 AND 255),
    -- Deferred so that forge_upsert_user can claim the identity before creating the user,
    -- which makes concurrent first logins of the same identity race-free.
    user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE RESTRICT
        DEFERRABLE INITIALLY DEFERRED,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (issuer, subject)
);
CREATE INDEX app_user_identity_user_idx ON app_user_identity (user_id);
"""

# No policy and no grant to forge_app or forge_worker: the runtime never reads identities.
# Only forge_upsert_user (owner forge_definer, BYPASSRLS) touches the table.
SECURE_TABLE = """
ALTER TABLE app_user_identity ENABLE ROW LEVEL SECURITY;
ALTER TABLE app_user_identity FORCE ROW LEVEL SECURITY;
REVOKE ALL ON app_user_identity FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON app_user_identity TO forge_definer;
"""

NEW_UPSERT = """
CREATE FUNCTION forge_upsert_user(
    p_new_id uuid, p_issuer text, p_subject text, p_email text, p_name text
)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    v_user_id uuid;
BEGIN
    INSERT INTO app_user_identity (issuer, subject, user_id)
    VALUES (p_issuer, p_subject, p_new_id)
    ON CONFLICT (issuer, subject) DO NOTHING
    RETURNING user_id INTO v_user_id;
    IF v_user_id IS NOT NULL THEN
        -- First login of this identity. A p_new_id that already belongs to another user
        -- violates the primary key and aborts the transaction: no identity is attached
        -- to an existing user here.
        INSERT INTO app_user (id, email, display_name) VALUES (p_new_id, p_email, p_name);
        RETURN v_user_id;
    END IF;
    UPDATE app_user_identity SET last_seen_at = now()
     WHERE issuer = p_issuer AND subject = p_subject
    RETURNING user_id INTO STRICT v_user_id;
    UPDATE app_user
       SET email = p_email, display_name = p_name, last_seen_at = now()
     WHERE id = v_user_id;
    RETURN v_user_id;
END;
$$;
GRANT CREATE ON SCHEMA public TO forge_definer;
ALTER FUNCTION forge_upsert_user(uuid, text, text, text, text) OWNER TO forge_definer;
REVOKE CREATE ON SCHEMA public FROM forge_definer;
REVOKE ALL ON FUNCTION forge_upsert_user(uuid, text, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION forge_upsert_user(uuid, text, text, text, text) TO forge_app;
"""

OLD_UPSERT = """
CREATE FUNCTION forge_upsert_user(p_new_id uuid, p_subject text, p_email text, p_name text)
RETURNS uuid LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    INSERT INTO app_user (id, idp_subject, email, display_name)
    VALUES (p_new_id, p_subject, p_email, p_name)
    ON CONFLICT (idp_subject) DO UPDATE
        SET email = EXCLUDED.email,
            display_name = EXCLUDED.display_name,
            last_seen_at = now()
    RETURNING id;
$$;
GRANT CREATE ON SCHEMA public TO forge_definer;
ALTER FUNCTION forge_upsert_user(uuid, text, text, text) OWNER TO forge_definer;
REVOKE CREATE ON SCHEMA public FROM forge_definer;
REVOKE ALL ON FUNCTION forge_upsert_user(uuid, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION forge_upsert_user(uuid, text, text, text) TO forge_app;
"""


BACKFILL_VARIABLE = "FORGE_MIGRATION_BACKFILL_ISSUER"
_ISSUER = re.compile(r"^https://[!-~]+$")
log = logging.getLogger("alembic.runtime.migration")


def _backfill_issuer() -> str:
    value = context.config.attributes.get("backfill_issuer") or os.environ.get(
        BACKFILL_VARIABLE, ""
    )
    issuer = str(value)
    if not issuer:
        raise RuntimeError(
            f"app_user has rows: set {BACKFILL_VARIABLE} to the exact issuer (iss) of "
            "the tokens that created them before running migration 0005"
        )
    if len(issuer) > MAX_ISSUER_LENGTH or not _ISSUER.match(issuer):
        raise RuntimeError(
            f"{BACKFILL_VARIABLE} must be an https:// URL without spaces or control "
            f"characters, at most {MAX_ISSUER_LENGTH} characters"
        )
    return issuer


def upgrade() -> None:
    bind = op.get_bind()
    op.execute(CREATE_TABLE)
    # app_user has FORCE RLS and the migration role (forge_owner) is not BYPASSRLS: lift
    # the force for the owner only inside this transaction, which holds an exclusive lock.
    op.execute("ALTER TABLE app_user NO FORCE ROW LEVEL SECURITY")
    existing = bind.execute(
        text("SELECT count(*) FROM app_user WHERE idp_subject IS NOT NULL")
    ).scalar_one()
    if existing:
        issuer = _backfill_issuer()
        bind.execute(
            text(
                "INSERT INTO app_user_identity (issuer, subject, user_id, created_at, "
                "last_seen_at) SELECT :issuer, idp_subject, id, created_at, last_seen_at "
                "FROM app_user WHERE idp_subject IS NOT NULL"
            ),
            {"issuer": issuer},
        )
        # Check the deferred foreign key now: ALTER TABLE refuses pending trigger events.
        op.execute("SET CONSTRAINTS ALL IMMEDIATE")
        # Record which issuer was used: it must match the API's FORGE_OIDC_ISSUER exactly.
        log.warning("0005: backfilled %d users with issuer %s", existing, issuer)
    op.execute("ALTER TABLE app_user FORCE ROW LEVEL SECURITY")
    op.execute(SECURE_TABLE)
    op.execute("DROP FUNCTION forge_upsert_user(uuid, text, text, text)")
    op.execute(NEW_UPSERT)
    op.execute("ALTER TABLE app_user DROP CONSTRAINT app_user_idp_subject_key")
    op.execute("ALTER TABLE app_user ALTER COLUMN idp_subject DROP NOT NULL")
    op.execute(
        "COMMENT ON COLUMN app_user.idp_subject IS "
        "'Deprecated since 0005: identities live in app_user_identity'"
    )


def downgrade() -> None:
    bind = op.get_bind()
    op.execute("ALTER TABLE app_user NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app_user_identity NO FORCE ROW LEVEL SECURITY")
    # idp_subject carries no issuer: restoring subjects of several issuers into it would
    # let the configured issuer reach accounts created by another one (review I-02).
    issuers = bind.execute(
        text("SELECT count(DISTINCT issuer) FROM app_user_identity")
    ).scalar_one()
    if issuers > 1:
        raise RuntimeError(
            "Cannot downgrade 0005: identities from several issuers exist and the previous "
            "schema identifies users by subject alone"
        )
    # Users created after 0005 have no idp_subject: restore it from their only identity.
    ambiguous = bind.execute(
        text(
            "SELECT count(*) FROM app_user u WHERE u.idp_subject IS NULL AND "
            "(SELECT count(*) FROM app_user_identity i WHERE i.user_id = u.id) <> 1"
        )
    ).scalar_one()
    if ambiguous:
        raise RuntimeError(
            "Cannot downgrade 0005: some users have zero or several identities and no "
            "idp_subject; the previous schema cannot represent them"
        )
    bind.execute(
        text(
            "UPDATE app_user u SET idp_subject = i.subject FROM app_user_identity i "
            "WHERE i.user_id = u.id AND u.idp_subject IS NULL"
        )
    )
    duplicated = bind.execute(
        text(
            "SELECT count(*) FROM (SELECT idp_subject FROM app_user "
            "GROUP BY idp_subject HAVING count(*) > 1) d"
        )
    ).scalar_one()
    if duplicated:
        raise RuntimeError(
            "Cannot downgrade 0005: the same subject belongs to users of different "
            "issuers; the previous schema requires unique subjects"
        )
    op.execute("SET CONSTRAINTS ALL IMMEDIATE")
    op.execute("ALTER TABLE app_user FORCE ROW LEVEL SECURITY")
    op.execute("COMMENT ON COLUMN app_user.idp_subject IS NULL")
    op.execute("ALTER TABLE app_user ALTER COLUMN idp_subject SET NOT NULL")
    op.execute("ALTER TABLE app_user ADD CONSTRAINT app_user_idp_subject_key UNIQUE (idp_subject)")
    op.execute("DROP FUNCTION forge_upsert_user(uuid, text, text, text, text)")
    op.execute(OLD_UPSERT)
    op.execute("DROP TABLE app_user_identity")
