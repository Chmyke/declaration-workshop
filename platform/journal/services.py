import hashlib
import json
from datetime import UTC, datetime

from django.db import transaction
from django.utils import timezone

from .models import JournalEntry

GENESIS_HASH = "0" * 64


def _timestamp(created_at: datetime) -> str:
    return created_at.astimezone(UTC).isoformat(timespec="microseconds")


def compute_hash(entry: JournalEntry) -> str:
    """SHA-256 of the canonical JSON of the entry's content and its predecessor's hash."""
    body = {
        "seq": entry.seq,
        "created_at": _timestamp(entry.created_at),
        "event": entry.event,
        "actor_handle": entry.actor_handle,
        "payload": entry.payload,
        "prev_hash": entry.prev_hash,
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _refuse_floats(value) -> None:
    if isinstance(value, float):
        raise ValueError("Journal payloads cannot contain floats.")
    if isinstance(value, dict):
        for item in value.values():
            _refuse_floats(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _refuse_floats(item)


def record(event: str, actor, payload: dict) -> JournalEntry:
    """Append an entry. The payload must never contain an email address.

    The payload is normalized through JSON before hashing so the hash covers exactly what is
    stored; floats are refused because databases may not round-trip them identically.
    """
    _refuse_floats(payload)
    payload = json.loads(json.dumps(payload, allow_nan=False, sort_keys=True))
    with transaction.atomic():
        last = JournalEntry.objects.select_for_update().order_by("-seq").first()
        entry = JournalEntry(
            seq=last.seq + 1 if last else 1,
            created_at=timezone.now(),
            event=event,
            actor_handle=actor.public_handle if actor else "",
            payload=payload,
            prev_hash=last.hash if last else GENESIS_HASH,
        )
        entry.hash = compute_hash(entry)
        entry.save()
    return entry


def verify_chain() -> list[int]:
    """Seq numbers of invalid entries: a wrong hash, or a link that does not match the
    recomputed hash of the previous entry (so tampering also invalidates its successor)."""
    invalid = []
    expected_prev = GENESIS_HASH
    for entry in JournalEntry.objects.order_by("seq").iterator():
        recomputed = compute_hash(entry)
        if entry.hash != recomputed or entry.prev_hash != expected_prev:
            invalid.append(entry.seq)
        expected_prev = recomputed
    return invalid
