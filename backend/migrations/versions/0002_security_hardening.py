"""Security hardening after the independent M1 review.

- F-03: the database itself enforces audit chain linkage (tenant, actor, seq, prev_hash).
- F-04: membership lookup bound to app.user_id; job claim reserved to forge_worker.
- F-16: new functions are not executable by PUBLIC by default.

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UPGRADE_SQL = r"""
-- F-16 ------------------------------------------------------------------------------
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
REVOKE ALL ON FUNCTION forge_reject_audit_mutation() FROM PUBLIC;

-- F-03: chain linkage enforced in the database --------------------------------------
-- Runs as the inserting role (forge_app), so RLS still applies to the lookup.
CREATE FUNCTION forge_check_audit_append() RETURNS trigger
LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
    last_seq bigint;
    last_hash bytea;
BEGIN
    IF NEW.tenant_id IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid THEN
        RAISE EXCEPTION 'audit_event tenant does not match the transaction tenant'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.actor_type = 'user'
       AND NEW.actor_id IS DISTINCT FROM nullif(current_setting('app.user_id', true), '') THEN
        RAISE EXCEPTION 'audit_event user actor does not match the authenticated user'
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT seq, hash INTO last_seq, last_hash
      FROM audit_event WHERE tenant_id = NEW.tenant_id ORDER BY seq DESC LIMIT 1;
    IF last_seq IS NULL THEN
        IF NEW.seq <> 1 OR NEW.prev_hash <> decode(repeat('00', 32), 'hex') THEN
            RAISE EXCEPTION 'audit_event must start the chain at seq 1 with the genesis hash'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.seq <> last_seq + 1 OR NEW.prev_hash <> last_hash THEN
        RAISE EXCEPTION 'audit_event does not extend the chain'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION forge_check_audit_append() FROM PUBLIC;
CREATE TRIGGER audit_event_check_append BEFORE INSERT ON audit_event
    FOR EACH ROW EXECUTE FUNCTION forge_check_audit_append();

-- F-04: memberships only for the authenticated user ----------------------------------
DROP FUNCTION forge_user_memberships(uuid);
CREATE FUNCTION forge_current_user_memberships()
RETURNS TABLE (tenant_id uuid, tenant_name text, role text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT m.tenant_id, t.name, m.role
    FROM app_user_membership m
    JOIN tenant t ON t.id = m.tenant_id
    WHERE m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
      AND m.status = 'active'
      AND t.status = 'active'
      AND (m.expires_at IS NULL OR m.expires_at > now())
    ORDER BY t.name;
$$;
GRANT CREATE ON SCHEMA public TO forge_definer;
ALTER FUNCTION forge_current_user_memberships() OWNER TO forge_definer;
REVOKE CREATE ON SCHEMA public FROM forge_definer;
REVOKE ALL ON FUNCTION forge_current_user_memberships() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION forge_current_user_memberships() TO forge_app;

-- F-04: only the worker role may claim jobs across tenants ---------------------------
REVOKE EXECUTE ON FUNCTION forge_claim_job(text, text[]) FROM forge_app;
GRANT EXECUTE ON FUNCTION forge_claim_job(text, text[]) TO forge_worker;
"""

DOWNGRADE_SQL = r"""
REVOKE EXECUTE ON FUNCTION forge_claim_job(text, text[]) FROM forge_worker;
GRANT EXECUTE ON FUNCTION forge_claim_job(text, text[]) TO forge_app;

DROP FUNCTION forge_current_user_memberships();
CREATE FUNCTION forge_user_memberships(p_user_id uuid)
RETURNS TABLE (tenant_id uuid, tenant_name text, role text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT m.tenant_id, t.name, m.role
    FROM app_user_membership m
    JOIN tenant t ON t.id = m.tenant_id
    WHERE m.user_id = p_user_id
      AND m.status = 'active'
      AND t.status = 'active'
      AND (m.expires_at IS NULL OR m.expires_at > now())
    ORDER BY t.name;
$$;
GRANT CREATE ON SCHEMA public TO forge_definer;
ALTER FUNCTION forge_user_memberships(uuid) OWNER TO forge_definer;
REVOKE CREATE ON SCHEMA public FROM forge_definer;
REVOKE ALL ON FUNCTION forge_user_memberships(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION forge_user_memberships(uuid) TO forge_app;

DROP TRIGGER audit_event_check_append ON audit_event;
DROP FUNCTION forge_check_audit_append();

ALTER DEFAULT PRIVILEGES GRANT EXECUTE ON FUNCTIONS TO PUBLIC;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
