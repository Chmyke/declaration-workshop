import hashlib
import json
from datetime import UTC, datetime

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import JournalEntry, JournalHead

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


HEAD_PK = 1


def _locked_head() -> JournalHead:
    """Lock and return the journal head (the "journal lock"). A missing head row (e.g. after
    a test flush) is rebuilt from the last entry; a concurrent rebuild is tolerated."""
    head = JournalHead.objects.select_for_update().filter(pk=HEAD_PK).first()
    if head is not None:
        return head
    last = JournalEntry.objects.order_by("-seq").first()
    try:
        with transaction.atomic():
            JournalHead.objects.create(
                pk=HEAD_PK,
                last_seq=last.seq if last else 0,
                last_hash=last.hash if last else GENESIS_HASH,
            )
    except IntegrityError:
        pass  # created by a concurrent transaction: lock that row instead
    return JournalHead.objects.select_for_update().get(pk=HEAD_PK)


def record(event: str, actor, payload: dict) -> JournalEntry:
    """Append an entry. The payload must never contain an email address.

    The payload is normalized through JSON before hashing so the hash covers exactly what is
    stored; floats are refused because databases may not round-trip them identically.
    """
    _refuse_floats(payload)
    payload = json.loads(json.dumps(payload, allow_nan=False, sort_keys=True))
    with transaction.atomic():
        # The head row serializes writers: a waiter reads the head as updated by the winner.
        head = _locked_head()
        entry = JournalEntry(
            seq=head.last_seq + 1,
            created_at=timezone.now(),
            event=event,
            actor_handle=actor.public_handle if actor else "",
            payload=payload,
            prev_hash=head.last_hash,
        )
        entry.hash = compute_hash(entry)
        entry.save()
        head.last_seq, head.last_hash = entry.seq, entry.hash
        head.save(update_fields=["last_seq", "last_hash"])
    return entry


def verify_chain() -> list[int]:
    """Seq numbers of invalid entries: a wrong hash, or a link that does not match the
    recomputed hash of the previous entry (so tampering also invalidates its successor).

    The head must name the last entry; otherwise the greater of the two seqs (head or last
    entry) is reported, so a truncated tail is detected too."""
    invalid = []
    expected_prev = GENESIS_HASH
    last_seq = 0
    for entry in JournalEntry.objects.order_by("seq").iterator():
        recomputed = compute_hash(entry)
        if entry.hash != recomputed or entry.prev_hash != expected_prev:
            invalid.append(entry.seq)
        last_seq = entry.seq
        expected_prev = recomputed
    head = JournalHead.objects.filter(pk=HEAD_PK).first()
    head_state = (head.last_seq, head.last_hash) if head else (0, GENESIS_HASH)
    if head_state != (last_seq, expected_prev):
        end = max(head_state[0], last_seq)
        if end not in invalid:
            invalid.append(end)
    return invalid
