"""Tests for the Supabase PostgreSQL drop-in adapter (query matching, updates, ObjectId & UTC datetime roundtrip)."""

from datetime import datetime, timezone
from bson import ObjectId

from app.db.postgres_adapter import _apply_update, _decode_value, _encode_value, _matches_filter


def test_postgres_adapter_encode_decode_roundtrip():
    oid = ObjectId()
    now = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)
    doc = {
        "_id": oid,
        "roll_number": "24211A66H3",
        "created_at": now,
        "nested": [{"ts": now, "ref": oid}],
    }
    encoded = _encode_value(doc)
    assert encoded["_id"] == {"$oid": str(oid)}
    assert isinstance(encoded["created_at"]["$date"], str)

    decoded = _decode_value(encoded)
    assert decoded["_id"] == oid
    assert decoded["created_at"] == now
    assert decoded["nested"][0]["ref"] == oid


def test_postgres_adapter_filter_and_update_operators():
    doc = {
        "_id": ObjectId(),
        "roll_number": "24211A66H3",
        "full_name": "SINGIREDDY JASHWANTH REDDY",
        "branch": "AIML",
        "section": "C",
        "attempts": 1,
    }

    assert _matches_filter(doc, {"roll_number": "24211A66H3"})
    assert _matches_filter(doc, {"section": {"$in": ["A", "C"]}})
    assert not _matches_filter(doc, {"section": {"$ne": "C"}})
    assert _matches_filter(doc, {"$or": [{"roll_number": {"$regex": "66h3", "$options": "i"}}]})
    assert not _matches_filter(doc, {"$or": [{"roll_number": {"$regex": "9999", "$options": "i"}}]})

    updated = _apply_update(dict(doc), {"$set": {"section": "B"}, "$inc": {"attempts": 2}})
    assert updated["section"] == "B"
    assert updated["attempts"] == 3
