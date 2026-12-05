"""Unit and property-based tests of the hash-chain primitives (no database)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from forge.platform.audit.chain import (
    GENESIS_HASH,
    AuditRecord,
    InvalidPayloadError,
    chain_hash,
    validate_payload,
)

json_values = st.recursive(
    st.none() | st.booleans() | st.integers(-(2**53), 2**53) | st.text(max_size=20),
    lambda children: (
        st.lists(children, max_size=4) | st.dictionaries(st.text(max_size=8), children, max_size=4)
    ),
    max_leaves=12,
)


def _record(payload: dict[str, object], when: datetime) -> AuditRecord:
    return AuditRecord(
        tenant_id=uuid.UUID(int=1),
        seq=1,
        occurred_at=when,
        actor_type="system",
        actor_id="t",
        action="test.event",
        target_type=None,
        target_id=None,
        request_id=None,
        payload=payload,
    )


@given(st.dictionaries(st.text(max_size=8), json_values, max_size=5))
def test_valid_payloads_hash_deterministically(payload: dict[str, object]) -> None:
    validate_payload(payload)
    when = datetime(2026, 1, 1, tzinfo=UTC)
    reordered = dict(reversed(list(payload.items())))
    assert chain_hash(GENESIS_HASH, _record(payload, when)) == chain_hash(
        GENESIS_HASH, _record(reordered, when)
    )


def test_timezone_does_not_change_hash() -> None:
    when = datetime(2026, 1, 1, 12, tzinfo=UTC)
    rome = when.astimezone(timezone(timedelta(hours=1)))
    assert chain_hash(GENESIS_HASH, _record({}, when)) == chain_hash(
        GENESIS_HASH, _record({}, rome)
    )


def test_any_change_changes_hash() -> None:
    when = datetime(2026, 1, 1, tzinfo=UTC)
    base = chain_hash(GENESIS_HASH, _record({"a": 1}, when))
    assert base != chain_hash(GENESIS_HASH, _record({"a": 2}, when))
    assert base != chain_hash(b"\x01" * 32, _record({"a": 1}, when))


@pytest.mark.parametrize(
    "bad",
    [{"f": 1.5}, {"big": 2**60}, {1: "x"}, {"s": {1, 2}}, {"d": datetime.now(UTC)}],
)
def test_unsupported_payloads_rejected(bad: dict[object, object]) -> None:
    with pytest.raises(InvalidPayloadError):
        validate_payload(bad)


def test_deep_nesting_rejected() -> None:
    deep: dict[str, object] = {}
    node = deep
    for _ in range(12):
        child: dict[str, object] = {}
        node["n"] = child
        node = child
    with pytest.raises(InvalidPayloadError):
        validate_payload(deep)
