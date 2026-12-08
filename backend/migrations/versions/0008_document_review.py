"""Review and confirmation of extracted documents (M3.4, docs/M3_PROPOSAL.md §5-§6).

- ``document_correction``: a manual correction of one line of an extracted document
  (column, canonical code, new value or removal, mandatory reason, who and when).
  Append-only: the effective value of a line is the latest correction, else the
  extracted value. Accepted only while the document is under review
  (``needs_review``/``needs_confirmation``); no UPDATE, DELETE or TRUNCATE.
- ``line_item_value.source_ref``: lineage of a confirmed value, back to the extracted
  item (sheet and cell, or concept and context) or to the correction that set it.
- A document reaches ``confirmed`` only if a snapshot referencing it exists, in the
  same transaction: confirmation and snapshot cannot diverge.

Revision ID: 0008
Revises: 0007
"""

from __future__ import annotations

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

TENANT = "current_setting('app.tenant_id', false)::uuid"

UPGRADE_SQL = f"""
CREATE TABLE document_correction (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    document_id uuid NOT NULL,
    -- Order of the corrections of a document, assigned under the document lock: the
    -- latest one wins, independently of the clock (review M3.4 F-02).
    seq integer NOT NULL CHECK (seq BETWEEN 1 AND 100000),
    column_kind text NOT NULL CHECK (column_kind IN ('current', 'comparative')),
    canonical_code text NOT NULL CHECK (canonical_code ~ '^(SP|CE)\\.[A-Za-z0-9_.]{{1,60}}$'),
    -- NULL removes the line from the statement under review.
    value numeric(20,2),
    reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 3 AND 500),
    created_by uuid NOT NULL REFERENCES app_user (id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (tenant_id, entity_id, document_id)
        REFERENCES source_document (tenant_id, entity_id, id) ON DELETE RESTRICT,
    UNIQUE (tenant_id, document_id, seq)
);
CREATE INDEX document_correction_document_idx
    ON document_correction (tenant_id, document_id, created_at);

ALTER TABLE document_correction ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_correction FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON document_correction
    USING (tenant_id = {TENANT}) WITH CHECK (tenant_id = {TENANT});
REVOKE ALL ON document_correction FROM PUBLIC;
GRANT SELECT ON document_correction TO forge_app;
GRANT INSERT (id, tenant_id, entity_id, document_id, seq, column_kind, canonical_code,
    value, reason, created_by) ON document_correction TO forge_app;

CREATE TRIGGER document_correction_no_update_delete BEFORE UPDATE OR DELETE
    ON document_correction FOR EACH ROW EXECUTE FUNCTION forge_reject_record_mutation();
CREATE TRIGGER document_correction_no_truncate BEFORE TRUNCATE ON document_correction
    FOR EACH STATEMENT EXECUTE FUNCTION forge_reject_record_mutation();

-- Corrections only while the document is under review, by the user of the session
-- (defence in depth: the API checks both on the locked document row; review M3.4 F-05).
CREATE FUNCTION forge_check_correction_insert() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    session_tenant uuid := nullif(current_setting('app.tenant_id', true), '')::uuid;
    session_user_id uuid := nullif(current_setting('app.user_id', true), '')::uuid;
BEGIN
    -- In an application session, a row of another tenant is left to the RLS WITH CHECK,
    -- which refuses it. Sessions without a tenant (owner, superuser) are still checked.
    IF session_tenant IS NOT NULL AND NEW.tenant_id IS DISTINCT FROM session_tenant THEN
        RETURN NEW;
    END IF;
    IF session_user_id IS NOT NULL AND NEW.created_by IS DISTINCT FROM session_user_id THEN
        RAISE EXCEPTION 'document_correction: created_by is not the session user'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    PERFORM 1 FROM public.source_document d
     WHERE d.id = NEW.document_id AND d.tenant_id = NEW.tenant_id
       AND d.status IN ('needs_review', 'needs_confirmation')
       FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'document_correction: document not under review'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION forge_check_correction_insert() FROM PUBLIC;
CREATE TRIGGER document_correction_check_insert BEFORE INSERT ON document_correction
    FOR EACH ROW EXECUTE FUNCTION forge_check_correction_insert();

ALTER TABLE line_item_value ADD COLUMN source_ref jsonb;

-- One snapshot per document, created only while the document awaits confirmation
-- (review M3.4 F-05).
CREATE UNIQUE INDEX statement_snapshot_source_document_key
    ON statement_snapshot (tenant_id, source_document_id)
    WHERE source_document_id IS NOT NULL;
CREATE FUNCTION forge_check_snapshot_document() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF NEW.source_document_id IS NULL THEN
        RETURN NEW;
    END IF;
    PERFORM 1 FROM public.source_document d
     WHERE d.id = NEW.source_document_id AND d.tenant_id = NEW.tenant_id
       AND d.entity_id = NEW.entity_id AND d.status = 'needs_confirmation'
       FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'statement_snapshot: document not awaiting confirmation'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION forge_check_snapshot_document() FROM PUBLIC;
CREATE TRIGGER statement_snapshot_check_document BEFORE INSERT ON statement_snapshot
    FOR EACH ROW EXECUTE FUNCTION forge_check_snapshot_document();

-- Same rules as 0007, plus: confirmed only with a snapshot of this document.
CREATE OR REPLACE FUNCTION forge_check_document_update() RETURNS trigger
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
    IF NEW.status = 'confirmed' AND NOT EXISTS (
        SELECT 1 FROM public.statement_snapshot s
         WHERE s.source_document_id = NEW.id AND s.tenant_id = NEW.tenant_id
    ) THEN
        RAISE EXCEPTION 'source_document: confirmed without a snapshot'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
"""

DOWNGRADE_SQL = """
DROP TRIGGER IF EXISTS statement_snapshot_check_document ON statement_snapshot;
DROP FUNCTION IF EXISTS forge_check_snapshot_document();
DROP INDEX IF EXISTS statement_snapshot_source_document_key;
DROP TABLE IF EXISTS document_correction;
DROP FUNCTION IF EXISTS forge_check_correction_insert();
ALTER TABLE line_item_value DROP COLUMN IF EXISTS source_ref;
CREATE OR REPLACE FUNCTION forge_check_document_update() RETURNS trigger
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
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
