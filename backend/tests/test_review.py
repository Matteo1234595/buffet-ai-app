"""Review, correction and confirmation of extracted documents (M3.4, M3_PROPOSAL §6).

The extraction stays immutable; corrections are separate, audited records with a reason.
The engine validates the effective statement after every correction; confirmation is
possible only without blocking errors and creates the snapshot with the lineage of each
value. No snapshot, hence no analysis, exists for a document that is not confirmed.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from forge.finance.engine.chart import NODES
from forge.ingestion import documents as documents_module
from forge.ingestion import review
from forge.ingestion.storage import LocalDocumentStore
from forge.platform.db import tenant_transaction
from tests.conftest import Actor, add_member
from tests.test_documents import _document, _drain, _owner, _process, _statement, _workbook

FIXTURES = Path(__file__).parent / "fixtures" / "xbrl"


def _blocking_statement() -> dict[str, Any]:
    """GD-03 with one current-asset leaf off by 1000: totals no longer add up (V-02)."""
    statement: dict[str, Any] = json.loads(json.dumps(_statement("GD-03")))
    leaf = next(code for code in sorted(statement["values"]) if code.startswith("SP.C."))
    statement["values"][leaf] = str(Decimal(statement["values"][leaf]) + 1000)
    statement["_leaf"] = leaf
    return statement


def _correct(actor: Actor, doc_id: str, **body: Any) -> Any:
    return actor.request("POST", f"/api/v1/documents/{doc_id}/corrections", json=body)


def _token(actor: Actor, doc_id: str) -> str:
    """The review token the user sees on the document page (or a dummy if invisible)."""
    resp = actor.request("GET", f"/api/v1/documents/{doc_id}")
    current = resp.json().get("review") if resp.status_code == 200 else None
    return str(current["token"]) if current else "0" * 64


def _confirm(actor: Actor, doc_id: str, token: str | None = None) -> Any:
    body = {"review_token": token if token is not None else _token(actor, doc_id)}
    return actor.request("POST", f"/api/v1/documents/{doc_id}/confirm", json=body)


def _lines(doc: dict[str, Any], column: str = "current") -> dict[str, dict[str, Any]]:
    return {ln["code"]: ln for ln in doc["review"]["lines"] if ln["column"] == column}


def test_confirm_creates_the_snapshot_with_lineage(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    statement = _statement("GD-03")
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(statement), worker_engine, document_store)
    assert doc["status"] == "needs_confirmation"
    assert doc["review"]["blocking"] is False
    assert doc["snapshot_id"] is None
    # No snapshot yet: nothing an analysis could use (M3_PROPOSAL §9.2).
    assert owner.request("GET", f"/api/v1/entities/{entity}/snapshots").json() == []
    resp = owner.request(
        "POST", f"/api/v1/entities/{entity}/analyses", json={"current_snapshot_id": doc["id"]}
    )
    assert resp.status_code == 404

    resp = _confirm(owner, doc["id"])
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["document"]["status"] == "confirmed"
    snapshot = owner.request("GET", f"/api/v1/snapshots/{body['snapshot']['id']}").json()
    assert snapshot["source_kind"] == "excel"
    assert {k: Decimal(v) for k, v in snapshot["values"].items()} == {
        k: Decimal(v) for k, v in statement["values"].items()
    }
    source = next(iter(snapshot["sources"].values()))
    assert source["document_id"] == doc["id"]
    assert source["sheet"] == "Bilancio" and source["cell"].startswith("C")
    assert _document(owner, doc["id"])["snapshot_id"] == body["snapshot"]["id"]

    resp = owner.request(
        "POST",
        f"/api/v1/entities/{entity}/analyses",
        json={"current_snapshot_id": body["snapshot"]["id"]},
    )
    assert resp.status_code == 201, resp.text

    again = _confirm(owner, doc["id"])
    assert (again.status_code, again.json()["code"]) == (409, "not_under_review")
    assert (
        _correct(
            owner, doc["id"], column="current", code="SP.C.IV", value="1", reason="x" * 5
        ).status_code
        == 409
    )
    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    actions = [e["action"] for e in events]
    assert {"document.confirm", "snapshot.create"} <= set(actions)
    created = next(e for e in events if e["action"] == "snapshot.create")
    assert created["payload"]["source_document_id"] == doc["id"]
    confirmed = next(e for e in events if e["action"] == "document.confirm")
    assert len(confirmed["payload"]["review_token"]) == 64  # review M3 closing F-06 (c)


def test_corrections_clear_blocking_errors_then_confirm(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    statement = _blocking_statement()
    leaf = statement["_leaf"]
    good = _statement("GD-03")["values"][leaf]
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(statement), worker_engine, document_store)
    assert doc["status"] == "needs_review"
    assert doc["review"]["blocking"] is True
    refused = _confirm(owner, doc["id"])
    assert (refused.status_code, refused.json()["code"]) == (409, "not_confirmable")

    resp = _correct(
        owner, doc["id"], column="current", code=leaf, value=good, reason="FORGE-TEST refuso"
    )
    assert resp.status_code == 201, resp.text
    fixed = resp.json()
    assert fixed["status"] == "needs_confirmation"
    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    corrected = next(e for e in events if e["action"] == "document.correct")
    assert corrected["payload"]["status"] == "needs_confirmation"  # F-06 (b)
    assert fixed["review"]["blocking"] is False
    line = _lines(fixed)[leaf]
    assert line["corrected"] is True
    assert line["total"] is False
    totals = {ln["code"] for ln in fixed["review"]["lines"] if ln["total"]}
    assert totals and all(not NODES[code].is_leaf for code in totals)
    assert Decimal(line["value"]) == Decimal(good)
    assert Decimal(line["extracted_value"]) == Decimal(statement["values"][leaf])
    assert line["source_ref"]["sheet"] == "Bilancio"
    # The extraction itself is untouched.
    extracted = {i["code"]: i for i in fixed["extraction"]["items"] if i["column"] == "current"}
    assert Decimal(extracted[leaf]["value"]) == Decimal(statement["values"][leaf])
    [correction] = fixed["review"]["corrections"]
    assert correction["reason"] == "FORGE-TEST refuso"

    same = _correct(owner, doc["id"], column="current", code=leaf, value=good, reason="ancora")
    assert (same.status_code, same.json()["code"]) == (409, "no_change")

    confirmed = _confirm(owner, doc["id"])
    assert confirmed.status_code == 201, confirmed.text
    snapshot = owner.request(
        "GET", f"/api/v1/snapshots/{confirmed.json()['snapshot']['id']}"
    ).json()
    assert Decimal(snapshot["values"][leaf]) == Decimal(good)
    assert snapshot["sources"][f"current:{leaf}"]["correction_id"] == correction["id"]

    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    correct = next(e for e in events if e["action"] == "document.correct")
    assert correct["payload"]["code"] == leaf
    assert Decimal(correct["payload"]["previous_value"]) == Decimal(statement["values"][leaf])
    assert Decimal(correct["payload"]["new_value"]) == Decimal(good)
    assert correct["payload"]["correction_id"] == correction["id"]


def test_xbrl_deferred_tax_split_is_entered_in_review(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """TD-07 C-05: the taxonomy has no maturity split for C.II.5-ter; the reviewer
    enters it, and the statement becomes confirmable."""
    owner, entity = _owner(new_actor)
    data = (FIXTURES / "ordinario-full.xbrl").read_bytes()
    headers = {
        **owner.headers(),
        "Content-Type": "application/xml",
        "X-Forge-Filename": "FORGE-TEST.xbrl",
    }
    resp = owner.client.post(f"/api/v1/entities/{entity}/documents", content=data, headers=headers)
    assert resp.status_code == 202, resp.text
    _drain(worker_engine, document_store)
    doc = _document(owner, resp.json()["id"])
    assert doc["status"] == "needs_review"
    total = _lines(doc)["SP.C.II.5ter"]["value"]
    for code, value in (("SP.C.II.5ter.E", total), ("SP.C.II.5ter.O", "0")):
        resp = _correct(
            owner, doc["id"], column="current", code=code, value=value, reason="Nota integrativa"
        )
        assert resp.status_code == 201, resp.text
    reviewed = resp.json()
    assert reviewed["status"] == "needs_confirmation", reviewed["review"]["validation"]
    added = _lines(reviewed)["SP.C.II.5ter.E"]
    assert added["extracted_value"] is None and added["source_ref"] is None
    confirmed = _confirm(owner, doc["id"])
    assert confirmed.status_code == 201, confirmed.text
    snapshot = owner.request(
        "GET", f"/api/v1/snapshots/{confirmed.json()['snapshot']['id']}"
    ).json()
    assert snapshot["source_kind"] == "xbrl"
    sources = snapshot["sources"]
    assert sources["current:SP.C.II.5ter"]["concept"].startswith("itcc-ci:")
    assert "correction_id" in sources["current:SP.C.II.5ter.E"]


def test_removing_a_line_and_rejecting(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    code = next(iter(_lines(doc)))
    resp = _correct(owner, doc["id"], column="current", code=code, value=None, reason="Riga errata")
    assert resp.status_code == 201, resp.text
    after = resp.json()
    assert code not in _lines(after)
    assert f"current:{code}" in after["review"]["removed"]
    assert after["review"]["corrections"][0]["value"] is None

    short = owner.request(
        "POST", f"/api/v1/documents/{doc['id']}/reject", json={"reason": "\u200b\u200bx"}
    )
    assert (short.status_code, short.json()["code"]) == (422, "reason_missing")
    resp = owner.request(
        "POST", f"/api/v1/documents/{doc['id']}/reject", json={"reason": "Bilancio sbagliato"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "rejected"
    for again in (
        _confirm(owner, doc["id"]),
        owner.request("POST", f"/api/v1/documents/{doc['id']}/reject", json={"reason": "ancora"}),
        _correct(owner, doc["id"], column="current", code=code, value="1", reason="dopo"),
    ):
        assert again.status_code == 409
    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    reject = next(e for e in events if e["action"] == "document.reject")
    assert reject["payload"]["reason"] == "Bilancio sbagliato"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            {"column": "current", "code": "SP.NOPE", "value": "1", "reason": "abc"},
            (422, "code_unknown"),
        ),
        ({"column": "current", "code": "SP.C.IV", "value": "1.001", "reason": "abc"}, (422, None)),
        ({"column": "current", "code": "SP.C.IV", "value": "1e3", "reason": "abc"}, (422, None)),
        ({"column": "current", "code": "SP.C.IV", "value": "1", "reason": "ab"}, (422, None)),
        ({"column": "current", "code": "SP.C.IV", "value": "1", "reason": "a\nb c"}, (422, None)),
        (
            {"column": "current", "code": "SP.C.IV", "value": "1", "reason": "\u202e\u202e\u202e"},
            (422, "reason_missing"),
        ),
        ({"column": "other", "code": "SP.C.IV", "value": "1", "reason": "abc"}, (422, None)),
        ({"column": "current", "code": "SP.C.IV", "reason": "abc"}, (422, None)),
        (
            {"column": "current", "code": "SP.C.IV", "value": "1", "reason": "abc", "x": 1},
            (422, None),
        ),
    ],
)
def test_correction_input_is_validated(
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
    body: dict[str, Any],
    expected: tuple[int, str | None],
) -> None:
    status, code = expected
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    resp = _correct(owner, doc["id"], **body)
    assert resp.status_code == status, resp.text
    if code is not None:
        assert resp.json()["code"] == code
    assert _document(owner, doc["id"])["review"]["corrections"] == []


def test_review_access_follows_the_entity(
    admin: psycopg.Connection[Any],
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
) -> None:
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    viewer = new_actor(amr=["pwd"])
    add_member(admin, str(owner.tenant_id), viewer.user_id(), "viewer")
    viewer.tenant_id = owner.tenant_id
    body = {"column": "current", "code": "SP.C.IV", "value": "1", "reason": "FORGE-TEST"}
    # Not assigned: invisible.
    assert _correct(viewer, doc["id"], **body).status_code == 404
    owner.request(
        "PUT", f"/api/v1/entities/{entity}/access/{viewer.user_id()}", json={"access_level": "read"}
    )
    assert viewer.request("GET", f"/api/v1/documents/{doc['id']}").json()["review"] is not None
    assert _correct(viewer, doc["id"], **body).status_code == 403
    assert _confirm(viewer, doc["id"]).status_code == 403
    reject = viewer.request("POST", f"/api/v1/documents/{doc['id']}/reject", json={"reason": "abc"})
    assert reject.status_code == 403
    other = new_actor()
    other.create_tenant()
    assert _confirm(other, doc["id"]).status_code == 404
    assert _document(owner, doc["id"])["status"] == "needs_confirmation"


def test_period_conflict_on_confirmation(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    owner, entity = _owner(new_actor)
    first = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    shifted = json.loads(json.dumps(_statement("GD-03")))
    shifted["period_start"] = shifted["period_start"].replace("-01-01", "-02-01")
    second = _process(owner, entity, _workbook(shifted), worker_engine, document_store)
    assert _confirm(owner, first["id"]).status_code == 201
    resp = _confirm(owner, second["id"])
    assert (resp.status_code, resp.json()["code"]) == (422, "period_conflict")
    assert _document(owner, second["id"])["status"] == "needs_confirmation"


def test_database_guards(
    new_actor: Any, engine: Engine, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """Defence in depth: corrections only under review, append-only; a document is
    confirmed only together with its snapshot."""
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    tenant, user = UUID(str(owner.tenant_id)), UUID(owner.user_id())
    with (
        pytest.raises(DBAPIError, match="confirmed without a snapshot"),
        tenant_transaction(engine, tenant, user) as conn,
    ):
        conn.execute(
            text("UPDATE source_document SET status = 'confirmed' WHERE id = :d"), {"d": doc["id"]}
        )
    resp = _correct(owner, doc["id"], column="current", code="SP.C.IV", value="1", reason="abc")
    assert resp.status_code == 201
    for statement in (
        "UPDATE document_correction SET value = 2",
        "DELETE FROM document_correction",
    ):
        with pytest.raises(DBAPIError), tenant_transaction(engine, tenant, user) as conn:
            conn.execute(text(statement))
    owner.request("POST", f"/api/v1/documents/{doc['id']}/reject", json={"reason": "abc"})
    with (
        pytest.raises(DBAPIError, match="not under review"),
        tenant_transaction(engine, tenant, user) as conn,
    ):
        conn.execute(
            text(
                "INSERT INTO document_correction (id, tenant_id, entity_id, document_id, "
                "column_kind, canonical_code, value, reason, created_by) VALUES "
                "(gen_random_uuid(), :t, :e, :d, 'current', 'SP.C.IV', 1, 'abc', :u)"
            ),
            {"t": tenant, "e": entity, "d": doc["id"], "u": user},
        )


def test_correction_limit(
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(review, "MAX_CORRECTIONS", 1)
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    body = {"column": "current", "code": "SP.C.IV", "reason": "abc"}
    assert _correct(owner, doc["id"], value="1", **body).status_code == 201
    resp = _correct(owner, doc["id"], value="2", **body)
    assert (resp.status_code, resp.json()["code"]) == (409, "too_many_corrections")


def test_excel_template_download(new_actor: Any) -> None:
    owner, _ = _owner(new_actor)
    resp = owner.request("GET", "/api/v1/documents/excel-template")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == documents_module.XLSX_MEDIA_TYPE
    assert "forge-bilancio-v1.xlsx" in resp.headers["content-disposition"]
    documents_module.check_upload(resp.content, documents_module.EXCEL)
    anonymous = owner.client.get("/api/v1/documents/excel-template")
    assert anonymous.status_code == 401


def test_confirmation_is_bound_to_the_review(
    new_actor: Any, engine: Engine, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """Review M3.4 F-01/F-02: a confirmation presents the token of the review the user
    saw; corrections made since then refuse it. Corrections are ordered by sequence."""
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    seen = _token(owner, doc["id"])
    lines = _lines(_document(owner, doc["id"]))
    code = next(c for c in sorted(lines) if c.startswith("SP.C."))
    original = lines[code]["value"]
    # Someone else with write access changes the line and puts it back: same values,
    # different review.
    for value in (str(Decimal(original) + 7), original):
        resp = _correct(
            owner,
            doc["id"],
            column="current",
            code=code,
            value=value,
            reason="FORGE-TEST intervento",
        )
        assert resp.status_code == 201, resp.text
    assert _document(owner, doc["id"])["status"] == "needs_confirmation"
    stale = _confirm(owner, doc["id"], seen)
    assert (stale.status_code, stale.json()["code"]) == (409, "review_changed")
    assert _document(owner, doc["id"])["status"] == "needs_confirmation"
    malformed = _confirm(owner, doc["id"], "x")
    assert malformed.status_code == 422
    assert _confirm(owner, doc["id"]).status_code == 201

    tenant, user = UUID(str(owner.tenant_id)), UUID(owner.user_id())
    with tenant_transaction(engine, tenant, user) as conn:
        seqs = (
            conn.execute(
                text("SELECT seq FROM document_correction WHERE document_id = :d ORDER BY seq"),
                {"d": doc["id"]},
            )
            .scalars()
            .all()
        )
    assert seqs == [1, 2]
    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    corrections = _document(owner, doc["id"])["review"]["corrections"]
    audited = {e["payload"]["correction_id"] for e in events if e["action"] == "document.correct"}
    assert audited == {c["id"] for c in corrections}


def test_reason_length_is_counted_after_normalisation(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """Review M3.4 F-03: a reason that NFC lengthens past 500 characters is a 422, not a
    database error."""
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    long_reason = "\ufb2c" * 500  # one character that NFC turns into three
    resp = _correct(
        owner, doc["id"], column="current", code="SP.C.IV", value="1", reason=long_reason
    )
    assert (resp.status_code, resp.json()["code"]) == (422, "reason_too_long")
    resp = owner.request(
        "POST", f"/api/v1/documents/{doc['id']}/reject", json={"reason": long_reason}
    )
    assert (resp.status_code, resp.json()["code"]) == (422, "reason_too_long")
    assert _document(owner, doc["id"])["status"] == "needs_confirmation"


def test_confirmation_blocked_by_a_changed_validation(
    monkeypatch: pytest.MonkeyPatch,
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
) -> None:
    """Review M3.4 F-04: if the engine finds blocking errors at confirmation (e.g. after a
    change of the validation), the answer is 409 and the document returns to review."""
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    token = _token(owner, doc["id"])
    original = documents_module.validation_report
    monkeypatch.setattr(
        documents_module, "validation_report", lambda statement: (original(statement)[0], True)
    )
    resp = _confirm(owner, doc["id"], token)
    assert (resp.status_code, resp.json()["code"]) == (409, "not_confirmable")
    monkeypatch.undo()
    after = _document(owner, doc["id"])
    assert after["status"] == "needs_review"
    assert after["snapshot_id"] is None
    assert owner.request("GET", f"/api/v1/entities/{entity}/snapshots").json() == []
    # Review M3 closing F-06 (a): the state change has its own audit event.
    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    reopen = [e for e in events if e["action"] == "document.reopen"]
    assert len(reopen) == 1 and reopen[0]["payload"]["status"] == "needs_review"


def test_database_guards_without_a_tenant_session(
    admin: psycopg.Connection[Any],
    new_actor: Any,
    engine: Engine,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
) -> None:
    """Review M3.4 F-05: the review rules hold for sessions without a tenant (owner,
    superuser), for the author of a correction and for snapshots of documents."""
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    tenant, user = UUID(str(owner.tenant_id)), UUID(owner.user_id())
    other = new_actor()
    other.create_tenant()
    insert = text(
        "INSERT INTO document_correction (id, tenant_id, entity_id, document_id, seq, "
        "column_kind, canonical_code, value, reason, created_by) VALUES "
        "(gen_random_uuid(), :t, :e, :d, :seq, 'current', 'SP.C.IV', 1, 'abc', :u)"
    )
    params = {"t": tenant, "e": entity, "d": doc["id"], "u": user}
    with (
        pytest.raises(DBAPIError, match="not the session user"),
        tenant_transaction(engine, tenant, user) as conn,
    ):
        conn.execute(insert, {**params, "seq": 1, "u": UUID(other.user_id())})
    owner.request("POST", f"/api/v1/documents/{doc['id']}/reject", json={"reason": "abc"})
    with (
        pytest.raises(psycopg.errors.CheckViolation, match="not under review"),
        admin.transaction(),
    ):
        admin.execute(
            "INSERT INTO document_correction (id, tenant_id, entity_id, document_id, seq, "
            "column_kind, canonical_code, value, reason, created_by) VALUES "
            "(gen_random_uuid(), %s, %s, %s, 1, 'current', 'SP.C.IV', 1, 'abc', %s)",
            (tenant, entity, doc["id"], user),
        )
    # A snapshot can reference only a document awaiting confirmation, once.
    second = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    assert _confirm(owner, second["id"]).status_code == 201
    with (
        pytest.raises(psycopg.errors.CheckViolation, match="not awaiting confirmation"),
        admin.transaction(),
    ):
        admin.execute(
            "INSERT INTO statement_snapshot (id, tenant_id, entity_id, fiscal_period_id, "
            "version, schema, complete, source_kind, source_document_id, content_hash, "
            "confirmed_by) SELECT gen_random_uuid(), tenant_id, entity_id, "
            "fiscal_period_id, version + 1, schema, complete, source_kind, "
            "source_document_id, content_hash, confirmed_by FROM statement_snapshot "
            "WHERE source_document_id = %s",
            (second["id"],),
        )
