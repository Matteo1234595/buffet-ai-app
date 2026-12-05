from __future__ import annotations

from forge.platform.ids import uuid7


def test_uuid7_version_variant_and_order() -> None:
    ids = [uuid7() for _ in range(200)]
    assert all(u.version == 7 and u.variant == "specified in RFC 4122" for u in ids)
    assert len(set(ids)) == 200
    timestamps = [u.int >> 80 for u in ids]
    assert timestamps == sorted(timestamps)
