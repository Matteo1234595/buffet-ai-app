"""Core platform schema: tenants, users, memberships, entities, audit log, jobs.

Every table carrying tenant data has Row-Level Security ENABLED and FORCED in this
same migration (CLAUDE.md rule; verified by tests/test_isolation_sql.py).

Roles (created by forge.devtools.db_bootstrap, never by migrations):
  forge_owner   owns tables, runs migrations, NOBYPASSRLS
  forge_app     runtime role, DML only, NOBYPASSRLS
  forge_definer NOLOGIN BYPASSRLS, owns the few SECURITY DEFINER functions

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TENANT = "current_setting('app.tenant_id')::uuid"

UPGRADE_SQL = f"""
CREATE TABLE tenant (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
    plan text NOT NULL DEFAULT 'starter'
        CHECK (plan IN ('starter', 'professional', 'advisor', 'advisor_plus', 'enterprise')),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended', 'closing')),
    data_region text NOT NULL DEFAULT 'eu' CHECK (data_region IN ('eu')),
    ai_monthly_budget_eur numeric(12,2) NOT NULL DEFAULT 0 CHECK (ai_monthly_budget_eur >= 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app_user (
    id uuid PRIMARY KEY,
    idp_subject text NOT NULL UNIQUE CHECK (length(idp_subject) BETWEEN 1 AND 255),
    email text,
    display_name text,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app_user_membership (
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE RESTRICT,
    user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE RESTRICT,
    role text NOT NULL CHECK (role IN ('owner', 'admin', 'analyst', 'viewer', 'external_auditor')),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    invited_by uuid REFERENCES app_user(id),
    expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id)
);
CREATE INDEX app_user_membership_user_idx ON app_user_membership (user_id);

CREATE TABLE entity (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE RESTRICT,
    legal_name text NOT NULL CHECK (length(legal_name) BETWEEN 1 AND 300),
    tax_code text CHECK (tax_code IS NULL OR length(tax_code) BETWEEN 1 AND 32),
    legal_form text CHECK (legal_form IS NULL OR length(legal_form) BETWEEN 1 AND 50),
    ateco_code text CHECK (ateco_code IS NULL OR ateco_code ~ '^[0-9]{{2}}(\\.[0-9]{{1,2}}){{0,3}}$'),
    fiscal_year_end text NOT NULL DEFAULT '12-31'
        CHECK (fiscal_year_end ~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'),
    created_by uuid NOT NULL REFERENCES app_user(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);
CREATE INDEX entity_tenant_idx ON entity (tenant_id, legal_name);

CREATE TABLE entity_membership (
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    user_id uuid NOT NULL,
    access_level text NOT NULL CHECK (access_level IN ('read', 'write')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, entity_id, user_id),
    FOREIGN KEY (tenant_id, entity_id) REFERENCES entity (tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, user_id)
        REFERENCES app_user_membership (tenant_id, user_id) ON DELETE CASCADE
);
CREATE INDEX entity_membership_user_idx ON entity_membership (tenant_id, user_id);

CREATE TABLE audit_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE RESTRICT,
    seq bigint NOT NULL CHECK (seq >= 1),
    occurred_at timestamptz NOT NULL,
    actor_type text NOT NULL CHECK (actor_type IN ('user', 'system', 'ai_agent')),
    actor_id text NOT NULL,
    action text NOT NULL CHECK (action ~ '^[a-z_]+(\\.[a-z_]+)+$'),
    target_type text,
    target_id text,
    request_id text,
    payload jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    prev_hash bytea NOT NULL CHECK (length(prev_hash) = 32),
    hash bytea NOT NULL CHECK (length(hash) = 32),
    UNIQUE (tenant_id, seq)
);

CREATE FUNCTION forge_reject_audit_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_event is append-only' USING ERRCODE = 'insufficient_privilege';
END;
$$;
CREATE TRIGGER audit_event_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_event
    FOR EACH ROW EXECUTE FUNCTION forge_reject_audit_mutation();
CREATE TRIGGER audit_event_no_truncate
    BEFORE TRUNCATE ON audit_event
    FOR EACH STATEMENT EXECUTE FUNCTION forge_reject_audit_mutation();

CREATE TABLE job (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE RESTRICT,
    kind text NOT NULL CHECK (kind ~ '^[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_]*)*$'),
    payload jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts integer NOT NULL DEFAULT 5 CHECK (max_attempts BETWEEN 1 AND 50),
    run_after timestamptz NOT NULL DEFAULT now(),
    locked_by text,
    locked_at timestamptz,
    idempotency_key text,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX job_ready_idx ON job (run_after) WHERE status = 'queued';

-- Row-Level Security ---------------------------------------------------------
ALTER TABLE tenant ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant
    USING (id = {TENANT}) WITH CHECK (id = {TENANT});

ALTER TABLE app_user_membership ENABLE ROW LEVEL SECURITY;
ALTER TABLE app_user_membership FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON app_user_membership
    USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT});

ALTER TABLE entity ENABLE ROW LEVEL SECURITY;
ALTER TABLE entity FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON entity
    USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT});

ALTER TABLE entity_membership ENABLE ROW LEVEL SECURITY;
ALTER TABLE entity_membership FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON entity_membership
    USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT});

ALTER TABLE audit_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_event FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON audit_event
    USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT});

ALTER TABLE job ENABLE ROW LEVEL SECURITY;
ALTER TABLE job FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON job
    USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT});

-- app_user is global: a user sees themself and the members of the current tenant.
ALTER TABLE app_user ENABLE ROW LEVEL SECURITY;
ALTER TABLE app_user FORCE ROW LEVEL SECURITY;
CREATE POLICY self_or_same_tenant ON app_user FOR SELECT USING (
    id = nullif(current_setting('app.user_id', true), '')::uuid
    OR EXISTS (
        SELECT 1 FROM app_user_membership m
        WHERE m.user_id = app_user.id
          AND m.tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
    )
);

-- Grants: runtime role gets DML only, never ownership ----------------------------
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO forge_app;
GRANT SELECT, INSERT, UPDATE ON tenant TO forge_app;
GRANT SELECT ON app_user TO forge_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON app_user_membership TO forge_app;
GRANT SELECT, INSERT, UPDATE ON entity TO forge_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON entity_membership TO forge_app;
GRANT SELECT, INSERT ON audit_event TO forge_app;
GRANT SELECT, INSERT, UPDATE ON job TO forge_app;

-- SECURITY DEFINER functions (owner: forge_definer, BYPASSRLS) -----------------
GRANT USAGE ON SCHEMA public TO forge_definer;
GRANT SELECT, INSERT, UPDATE ON app_user TO forge_definer;
GRANT SELECT ON app_user_membership, tenant TO forge_definer;
GRANT SELECT, UPDATE ON job TO forge_definer;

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

CREATE FUNCTION forge_claim_job(p_worker text, p_kinds text[])
RETURNS TABLE (id uuid, tenant_id uuid, kind text, payload jsonb, attempts integer)
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    UPDATE job j
       SET status = 'running', attempts = j.attempts + 1, locked_by = p_worker,
           locked_at = now(), updated_at = now()
     WHERE j.id = (
        SELECT c.id FROM job c
         WHERE c.status = 'queued' AND c.run_after <= now() AND c.kind = ANY (p_kinds)
         ORDER BY c.run_after, c.id
         LIMIT 1
         FOR UPDATE SKIP LOCKED
     )
    RETURNING j.id, j.tenant_id, j.kind, j.payload, j.attempts;
$$;

-- ALTER OWNER requires CREATE on the schema for the new owner: granted only for the transfer.
GRANT CREATE ON SCHEMA public TO forge_definer;
ALTER FUNCTION forge_upsert_user(uuid, text, text, text) OWNER TO forge_definer;
ALTER FUNCTION forge_user_memberships(uuid) OWNER TO forge_definer;
ALTER FUNCTION forge_claim_job(text, text[]) OWNER TO forge_definer;
REVOKE CREATE ON SCHEMA public FROM forge_definer;
REVOKE ALL ON FUNCTION forge_upsert_user(uuid, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION forge_user_memberships(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION forge_claim_job(text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION forge_upsert_user(uuid, text, text, text) TO forge_app;
GRANT EXECUTE ON FUNCTION forge_user_memberships(uuid) TO forge_app;
GRANT EXECUTE ON FUNCTION forge_claim_job(text, text[]) TO forge_app;
"""

DOWNGRADE_SQL = """
DROP POLICY IF EXISTS self_or_same_tenant ON app_user;
DROP FUNCTION IF EXISTS forge_claim_job(text, text[]);
DROP FUNCTION IF EXISTS forge_user_memberships(uuid);
DROP FUNCTION IF EXISTS forge_upsert_user(uuid, text, text, text);
DROP TABLE IF EXISTS job;
DROP TABLE IF EXISTS audit_event;
DROP FUNCTION IF EXISTS forge_reject_audit_mutation();
DROP TABLE IF EXISTS entity_membership;
DROP TABLE IF EXISTS entity;
DROP TABLE IF EXISTS app_user_membership;
DROP TABLE IF EXISTS app_user;
DROP TABLE IF EXISTS tenant;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
