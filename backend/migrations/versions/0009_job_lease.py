"""Job lease: an interrupted job goes back to the queue (M3 closing review F-02).

A worker that dies in the middle of a job (SIGKILL, OOM, lost database connection)
leaves the job ``running`` with its ``locked_at``. ``forge_claim_job`` now also takes
``running`` jobs whose lease (5 minutes, far above the 10 s parser limit) has expired:
the attempt is counted, and a job that has used all its attempts is marked ``failed``
with ``last_error = 'LeaseExpired'`` instead of being run again.

Revision ID: 0009
Revises: 0008
"""

from __future__ import annotations

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

_GRANTS = """
GRANT CREATE ON SCHEMA public TO forge_definer;
ALTER FUNCTION forge_claim_job(text, text[]) OWNER TO forge_definer;
REVOKE CREATE ON SCHEMA public FROM forge_definer;
REVOKE ALL ON FUNCTION forge_claim_job(text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION forge_claim_job(text, text[]) TO forge_worker;
"""

UPGRADE_SQL = (
    """
CREATE INDEX job_lease_idx ON job (locked_at) WHERE status = 'running';

DROP FUNCTION forge_claim_job(text, text[]);
CREATE FUNCTION forge_claim_job(p_worker text, p_kinds text[])
RETURNS TABLE (id uuid, tenant_id uuid, kind text, payload jsonb, attempts integer)
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    -- Expired leases with no attempts left end the job: it is not run again.
    UPDATE job j
       SET status = 'failed', locked_by = NULL, locked_at = NULL,
           last_error = 'LeaseExpired', updated_at = now()
     WHERE j.status = 'running' AND j.locked_at < now() - interval '5 minutes'
       AND j.attempts >= j.max_attempts AND j.kind = ANY (p_kinds);

    UPDATE job j
       SET status = 'running', attempts = j.attempts + 1, locked_by = p_worker,
           locked_at = now(), updated_at = now()
     WHERE j.id = (
        SELECT c.id FROM job c
         WHERE c.kind = ANY (p_kinds)
           AND ((c.status = 'queued' AND c.run_after <= now())
                OR (c.status = 'running' AND c.locked_at < now() - interval '5 minutes'
                    AND c.attempts < c.max_attempts))
         ORDER BY c.run_after, c.id
         LIMIT 1
         FOR UPDATE SKIP LOCKED
     )
    RETURNING j.id, j.tenant_id, j.kind, j.payload, j.attempts;
$$;
"""
    + _GRANTS
)

DOWNGRADE_SQL = (
    """
DROP FUNCTION forge_claim_job(text, text[]);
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
"""
    + _GRANTS
    + """
DROP INDEX IF EXISTS job_lease_idx;
"""
)


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
