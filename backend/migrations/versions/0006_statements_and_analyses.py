"""Persist confirmed statements and engine analyses (M3.1, docs/M3_PROPOSAL.md §5).

- ``fiscal_period``: one row per entity and period end.
- ``statement_snapshot`` and ``line_item_value``: a confirmed statement and its values.
  Immutable: UPDATE, DELETE and TRUNCATE are rejected by triggers, a correction is a
  new version.
- ``analysis_run``, ``metric_value``, ``validation_item``: one engine run with its
  parameters, formula set, results, lineage (``inputs``) and validation report.
  Immutable as well: a new run is a new row.

Every table has ``tenant_id``, forced RLS and the tenant policy. Composite foreign keys
pin each row to the tenant and to the entity of its parent, so a run can never mix
snapshots of different entities or tenants.

Revision ID: 0006
Revises: 0005
"""

from __future__ import annotations

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TENANT = "current_setting('app.tenant_id', false)::uuid"
TABLES = (
    "fiscal_period",
    "statement_snapshot",
    "line_item_value",
    "analysis_run",
    "metric_value",
    "validation_item",
)
IMMUTABLE = TABLES[1:]

UPGRADE_SQL = """
CREATE TABLE fiscal_period (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    -- An Italian first fiscal year may exceed 12 months; never more than 24.
    CHECK (end_date >= start_date AND end_date < start_date + interval '24 months'),
    UNIQUE (tenant_id, entity_id, end_date),
    UNIQUE (tenant_id, entity_id, id),
    FOREIGN KEY (tenant_id, entity_id) REFERENCES entity (tenant_id, id) ON DELETE RESTRICT
);

CREATE TABLE statement_snapshot (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    fiscal_period_id uuid NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    schema text NOT NULL CHECK (schema IN ('ordinario', 'abbreviato', 'micro')),
    complete boolean NOT NULL,
    source_kind text NOT NULL CHECK (source_kind IN ('manual', 'excel', 'xbrl', 'pdf')),
    -- Foreign key added with source_document (M3.2).
    source_document_id uuid,
    content_hash text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    confirmed_by uuid NOT NULL REFERENCES app_user (id),
    confirmed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, fiscal_period_id, version),
    UNIQUE (tenant_id, entity_id, id),
    FOREIGN KEY (tenant_id, entity_id, fiscal_period_id)
        REFERENCES fiscal_period (tenant_id, entity_id, id) ON DELETE RESTRICT
);
CREATE INDEX statement_snapshot_entity_idx ON statement_snapshot (tenant_id, entity_id);

CREATE TABLE line_item_value (
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    snapshot_id uuid NOT NULL,
    -- current: the year's column; comparative: the N-1 column as published in year N.
    column_kind text NOT NULL CHECK (column_kind IN ('current', 'comparative')),
    canonical_code text NOT NULL CHECK (canonical_code ~ '^(SP|CE)\\.[A-Za-z0-9_.]{1,60}$'),
    value numeric(20,2) NOT NULL,
    PRIMARY KEY (snapshot_id, column_kind, canonical_code),
    FOREIGN KEY (tenant_id, entity_id, snapshot_id)
        REFERENCES statement_snapshot (tenant_id, entity_id, id) ON DELETE RESTRICT
);

CREATE TABLE analysis_run (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    entity_id uuid NOT NULL,
    current_snapshot_id uuid NOT NULL,
    prior_snapshot_id uuid,
    parameters jsonb NOT NULL,
    parameters_hash text NOT NULL CHECK (parameters_hash ~ '^[0-9a-f]{64}$'),
    formula_set text NOT NULL CHECK (formula_set ~ '^fs-[0-9]+\\.[0-9]+\\.[0-9]+$'),
    formula_set_digest text NOT NULL CHECK (formula_set_digest ~ '^[0-9a-f]{64}$'),
    engine_sources_sha256 text NOT NULL CHECK (engine_sources_sha256 ~ '^[0-9a-f]{64}$'),
    blocked boolean NOT NULL,
    created_by uuid NOT NULL REFERENCES app_user (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (prior_snapshot_id IS DISTINCT FROM current_snapshot_id),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, entity_id, current_snapshot_id)
        REFERENCES statement_snapshot (tenant_id, entity_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, entity_id, prior_snapshot_id)
        REFERENCES statement_snapshot (tenant_id, entity_id, id) ON DELETE RESTRICT
);
CREATE INDEX analysis_run_entity_idx ON analysis_run (tenant_id, entity_id, created_at);

CREATE TABLE metric_value (
    tenant_id uuid NOT NULL,
    analysis_id uuid NOT NULL,
    metric_id text NOT NULL CHECK (metric_id ~ '^[A-Z][A-Z0-9_]{0,63}$'),
    status text NOT NULL CHECK (status IN ('ok', 'warning', 'not_computable')),
    -- Exact engine value (Decimal, never rounded) and its numeric(28,10) form for queries,
    -- NULL when the exact value does not fit numeric(28,10).
    value_exact text CHECK (value_exact IS NULL OR length(value_exact) <= 100),
    value numeric(28,10),
    unit text NOT NULL CHECK (unit IN ('eur', 'ratio', 'multiple', 'days', 'months')),
    variants jsonb NOT NULL,
    reasons jsonb NOT NULL,
    inputs jsonb NOT NULL,
    CHECK ((status = 'not_computable') = (value_exact IS NULL)),
    CHECK (value IS NULL OR value_exact IS NOT NULL),
    PRIMARY KEY (analysis_id, metric_id),
    FOREIGN KEY (tenant_id, analysis_id) REFERENCES analysis_run (tenant_id, id)
        ON DELETE RESTRICT
);

CREATE TABLE validation_item (
    tenant_id uuid NOT NULL,
    analysis_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    code text NOT NULL CHECK (code ~ '^V-[0-9]{2}$'),
    severity text NOT NULL CHECK (severity IN ('error', 'warning')),
    statement text NOT NULL CHECK (statement IN ('current', 'prior')),
    message text NOT NULL CHECK (length(message) <= 500),
    refs jsonb NOT NULL,
    PRIMARY KEY (analysis_id, ordinal),
    FOREIGN KEY (tenant_id, analysis_id) REFERENCES analysis_run (tenant_id, id)
        ON DELETE RESTRICT
);

CREATE FUNCTION forge_reject_record_mutation() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    RAISE EXCEPTION '% is immutable', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
END;
$$;
REVOKE ALL ON FUNCTION forge_reject_record_mutation() FROM PUBLIC;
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
GRANT SELECT, INSERT ON {table} TO forge_app;
"""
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
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute("DROP FUNCTION IF EXISTS forge_reject_record_mutation()")
