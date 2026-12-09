from core.immutable import ImmutableModel
from django.db import models


class JournalEntry(ImmutableModel):
    """One link of the hash chain. `payload` never contains an email address."""

    seq = models.PositiveBigIntegerField(unique=True)
    created_at = models.DateTimeField()
    event = models.CharField(max_length=100)
    actor_handle = models.CharField(max_length=150, blank=True)
    payload = models.JSONField(default=dict)
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64)

    class Meta(ImmutableModel.Meta):
        ordering = ["seq"]


class JournalHead(models.Model):
    """The single row (pk 1) naming the last entry of the chain.

    `journal.services.record` locks this row to allocate the next seq: a stable lock target,
    unlike the last entry, which a waiter would re-read unchanged under READ COMMITTED. It is
    the "journal lock" of the lock-before-journal discipline."""

    last_seq = models.PositiveBigIntegerField(default=0)
    last_hash = models.CharField(max_length=64)

    def __str__(self) -> str:
        return f"journal head at seq {self.last_seq}"
