"""Uploaded documents and their extraction (M3.2, docs/M3_PROPOSAL.md §5).

- ``source_document``: an uploaded file (kind, display name, server-generated storage
  key, SHA-256, size, status). Only ``status`` and ``updated_at`` can change, along the
  allowed transitions; ``confirmed`` and ``rejected`` are final (no UPDATE at all).
  No DELETE. The API inserts it without ``status`` (column grants: always ``uploaded``).
- ``extraction_run``: one parsing of a document, with outcome, issues (codes and cell
  positions, never values), the declared period and the engine validation report.
  Immutable; written only by ``forge_worker``.
- ``extracted_item``: one value read from the document with its ``source_ref``
  (sheet and cell). Immutable, written only by ``forge_worker``: manual corrections (M3.4) will be separate records.
- ``statement_snapshot.source_document_id`` gets its foreign key.

Every table has ``tenant_id``, forced RLS and the tenant policy; composite foreign keys
pin each row to the tenant, entity and document of its parent.

Revision ID: 0007
Revises: 0006
"""

from __future__ import annotations

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TENANT = "current_setting('app.tenant_id', false)::uuid"
TABLES = ("source_document", "extraction_run", "extracted_item")
IMMUTABLE = ("extraction_run", "extracted_item")

UPGRADE_SQL = """
CREATE TABLE source_document (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('excel_template', 'xbrl')),
    -- Display only: normalised, never used to build a path.
    original_name text NOT NULL CHECK (length(original_name) BETWEEN 1 AND 255),
    storage_key text NOT NULL UNIQUE CHECK (storage_key ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}$'),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    size_bytes bigint NOT NULL CHECK (size_bytes BETWEEN 1 AND 20971520),
    status text NOT NULL DEFAULT 'uploaded' CHECK (status IN (
        'uploaded', 'extracting', 'needs_review', 'needs_confirmation', 'confirmed', 'rejected'
    )),
    -- D-M3-3: no scanner in M3; mandatory before any real data or deployment.
    malware_scan_status text NOT NULL DEFAULT 'not_scanned'
        CHECK (malware_scan_status IN ('not_scanned')),
    uploaded_by uuid NOT NULL REFERENCES app_user (id),
    uploaded_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, entity_id, id),
    FOREIGN KEY (tenant_id, entity_id) REFERENCES entity (tenant_id, id) ON DELETE RESTRICT
);
CREATE INDEX source_document_entity_idx ON source_document (tenant_id, entity_id, uploaded_at);

CREATE TABLE extraction_run (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    document_id uuid NOT NULL,
    method text NOT NULL CHECK (method IN ('excel_template', 'xbrl')),
    parser_version text NOT NULL CHECK (parser_version ~ '^[a-z0-9.-]{1,40}$'),
    outcome text NOT NULL CHECK (outcome IN ('succeeded', 'failed')),
    error_code text CHECK (error_code ~ '^[a-z_]{1,40}$'),
    issues jsonb NOT NULL,
    validation jsonb NOT NULL,
    period_start date,
    period_end date,
    schema text CHECK (schema IN ('ordinario', 'abbreviato', 'micro')),
    complete boolean,
    started_at timestamptz NOT NULL,
    finished_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((outcome = 'failed') OR (period_start IS NOT NULL AND period_end IS NOT NULL
        AND schema IS NOT NULL AND complete IS NOT NULL AND error_code IS NULL)),
    UNIQUE (tenant_id, entity_id, id),
    UNIQUE (tenant_id, document_id, id),
    FOREIGN KEY (tenant_id, entity_id, document_id)
        REFERENCES source_document (tenant_id, entity_id, id) ON DELETE RESTRICT
);
CREATE INDEX extraction_run_document_idx ON extraction_run (tenant_id, document_id);

CREATE TABLE extracted_item (
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    document_id uuid NOT NULL,
    extraction_run_id uuid NOT NULL,
    column_kind text NOT NULL CHECK (column_kind IN ('current', 'comparative')),
    canonical_code text NOT NULL CHECK (canonical_code ~ '^(SP|CE)\\.[A-Za-z0-9_.]{1,60}$'),
    value numeric(20,2) NOT NULL,
    source_ref jsonb NOT NULL,
    raw_label text CHECK (length(raw_label) <= 200),
    PRIMARY KEY (extraction_run_id, column_kind, canonical_code),
    FOREIGN KEY (tenant_id, entity_id, extraction_run_id)
        REFERENCES extraction_run (tenant_id, entity_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, document_id, extraction_run_id)
        REFERENCES extraction_run (tenant_id, document_id, id) ON DELETE RESTRICT
);

-- Validating the new key reads every snapshot as the owner, which forced RLS would
-- refuse without a tenant context: FORCE is lifted only inside this transaction.
ALTER TABLE statement_snapshot NO FORCE ROW LEVEL SECURITY;
ALTER TABLE statement_snapshot ADD CONSTRAINT statement_snapshot_source_document_fk
    FOREIGN KEY (tenant_id, entity_id, source_document_id)
    REFERENCES source_document (tenant_id, entity_id, id) ON DELETE RESTRICT;
ALTER TABLE statement_snapshot FORCE ROW LEVEL SECURITY;

-- Only status and updated_at change, along the allowed transitions; final states stay.
CREATE FUNCTION forge_check_document_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF OLD.status IN ('confirmed', 'rejected') THEN
        RAISE EXCEPTION 'source_document: final state'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.id, NEW.tenant_id, NEW.entity_id, NEW.kind, NEW.original_name, NEW.storage_key,
        NEW.sha256, NEW.size_bytes, NEW.malware_scan_status, NEW.uploaded_by, NEW.uploaded_at)
       IS DISTINCT FROM
       (OLD.id, OLD.tenant_id, OLD.entity_id, OLD.kind, OLD.original_name, OLD.storage_key,
        OLD.sha256, OLD.size_bytes, OLD.malware_scan_status, OLD.uploaded_by, OLD.uploaded_at)
    THEN
        RAISE EXCEPTION 'source_document: only the status can change'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
        (OLD.status = 'uploaded' AND NEW.status IN
            ('extracting', 'needs_review', 'needs_confirmation', 'rejected'))
        OR (OLD.status = 'extracting' AND NEW.status IN
            ('needs_review', 'needs_confirmation', 'rejected'))
        OR (OLD.status = 'needs_review' AND NEW.status IN ('needs_confirmation', 'rejected'))
        OR (OLD.status = 'needs_confirmation' AND NEW.status IN
            ('needs_review', 'confirmed', 'rejected'))
    ) THEN
        RAISE EXCEPTION 'source_document: status transition not allowed'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION forge_check_document_update() FROM PUBLIC;

CREATE TRIGGER source_document_check_update BEFORE UPDATE ON source_document
    FOR EACH ROW EXECUTE FUNCTION forge_check_document_update();
CREATE TRIGGER source_document_no_delete BEFORE DELETE ON source_document
    FOR EACH ROW EXECUTE FUNCTION forge_reject_record_mutation();
CREATE TRIGGER source_document_no_truncate BEFORE TRUNCATE ON source_document
    FOR EACH STATEMENT EXECUTE FUNCTION forge_reject_record_mutation();
"""


def _per_table_sql() -> str:
    parts = []
    for table in TABLES:
        parts.append(
            f"""
ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON {table}
    USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT});
REVOKE ALL ON {table} FROM PUBLIC;
GRANT SELECT ON {table} TO forge_app;
"""
        )
    # The API registers documents (status and timestamps from their defaults); only the
    # worker writes extraction results (review M3.2 F-07). forge_worker inherits forge_app.
    parts.append(
        "GRANT INSERT (id, tenant_id, entity_id, kind, original_name, storage_key, sha256, "
        "size_bytes, uploaded_by) ON source_document TO forge_app;\n"
        "GRANT UPDATE (status, updated_at) ON source_document TO forge_app;\n"
        "GRANT INSERT ON extraction_run, extracted_item TO forge_worker;\n"
    )
    for table in IMMUTABLE:
        parts.append(
            f"""
CREATE TRIGGER {table}_no_update_delete BEFORE UPDATE OR DELETE ON {table}
    FOR EACH ROW EXECUTE FUNCTION forge_reject_record_mutation();
CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table}
    FOR EACH STATEMENT EXECUTE FUNCTION forge_reject_record_mutation();
"""
        )
    return "".join(parts)


def upgrade() -> None:
    op.execute(UPGRADE_SQL)
    op.execute(_per_table_sql())


def downgrade() -> None:
    op.execute(
        "ALTER TABLE statement_snapshot DROP CONSTRAINT IF EXISTS "
        "statement_snapshot_source_document_fk"
    )
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute("DROP FUNCTION IF EXISTS forge_check_document_update()")
