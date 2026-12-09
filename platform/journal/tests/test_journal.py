import pytest
from core.immutable import ImmutableError
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models.signals import pre_delete
from journal.models import JournalEntry
from journal.services import record, verify_chain
from journal.tests.helpers import raw_update_payload

pytestmark = pytest.mark.django_db


def test_chain_links():
    e1 = record("x", None, {})
    e2 = record("y", None, {})
    assert e1.seq == 1 and e2.seq == 2
    assert e1.prev_hash == "0" * 64
    assert e2.prev_hash == e1.hash
    assert verify_chain() == []


def test_entry_is_immutable():
    e = record("x", None, {})
    e.event = "z"
    with pytest.raises(ImmutableError):
        e.save()


def test_entry_delete_refused():
    e = record("x", None, {})
    with pytest.raises(ImmutableError):
        e.delete()


def test_queryset_delete_refused():
    record("x", None, {})
    with pytest.raises(ImmutableError):
        JournalEntry.objects.all().delete()


def test_queryset_update_refused():
    record("x", None, {})
    with pytest.raises(ImmutableError):
        JournalEntry.objects.all().update(event="z")


def test_actor_handle_recorded(django_user_model):
    user = django_user_model.objects.create_user(username="u", public_handle="ada")
    assert record("x", user, {}).actor_handle == "ada"
    assert record("y", None, {}).actor_handle == ""


def test_chain_survives_database_round_trip():
    record("a", None, {"text": "é", "n": [1, 2]})
    record("b", None, {})
    assert verify_chain() == []


def test_tampering_detected():
    record("a", None, {"n": 1})
    record("b", None, {"n": 2})
    raw_update_payload(1, {"n": 9})
    assert verify_chain() == [1, 2]


def test_new_instance_with_existing_pk_cannot_overwrite():
    e = record("x", None, {})
    forged = JournalEntry(pk=e.pk, seq=e.seq, created_at=e.created_at, event="forged", hash="h")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            forged.save()
    forged = JournalEntry(pk=e.pk, seq=e.seq, created_at=e.created_at, event="forged", hash="h")
    with pytest.raises(ImmutableError):
        forged.save(force_update=True)
    with pytest.raises(ImmutableError):
        e.save(update_fields=["event"])
    assert JournalEntry.objects.get(pk=e.pk).event == "x"


def test_base_manager_is_guarded():
    record("x", None, {})
    with pytest.raises(ImmutableError):
        JournalEntry._base_manager.all().update(event="z")
    with pytest.raises(ImmutableError):
        JournalEntry._base_manager.all().delete()


def test_bulk_create_conflict_handling_refused():
    e = record("x", None, {})
    dup = JournalEntry(seq=e.seq, created_at=e.created_at, event="forged", hash="h")
    with pytest.raises(ImmutableError):
        JournalEntry.objects.bulk_create(
            [dup], update_conflicts=True, unique_fields=["seq"], update_fields=["event"]
        )
    with pytest.raises(ImmutableError):
        JournalEntry.objects.bulk_create([dup], ignore_conflicts=True)
    assert JournalEntry.objects.get(pk=e.pk).event == "x"


def test_cascade_delete_receiver_refuses_immutable_rows():
    e = record("x", None, {})
    with pytest.raises(ImmutableError):
        pre_delete.send(sender=JournalEntry, instance=e, using="default", origin=e)
    # Other models are unaffected.
    pre_delete.send(sender=get_user_model(), instance=None, using="default", origin=None)


def test_collector_refuses_immutable_rows():
    from django.db.models.deletion import Collector

    e = record("x", None, {})
    collector = Collector(using="default")
    collector.collect([e])
    with pytest.raises(ImmutableError):
        collector.delete()


def test_float_payload_refused():
    with pytest.raises(ValueError):
        record("x", None, {"a": [1, {"b": 1.5}]})
    assert JournalEntry.objects.count() == 0


def test_payload_is_normalized_before_hashing():
    e = record("x", None, {2: (1, 2)})
    stored = JournalEntry.objects.get(pk=e.pk)
    assert stored.payload == {"2": [1, 2]}
    assert verify_chain() == []


def test_bulk_create_positional_upsert_refused():
    e = record("x", None, {})
    dup = JournalEntry(seq=e.seq, created_at=e.created_at, event="forged", hash="h")
    with pytest.raises(TypeError):
        JournalEntry.objects.bulk_create([dup], None, False, True, ["event"], ["seq"])
    assert JournalEntry.objects.get(pk=e.pk).event == "x"


def test_base_manager_name_inherited():
    assert JournalEntry._meta.base_manager_name == "objects"


def test_subclass_without_inherited_meta_refused():
    from core.immutable import ImmutableModel
    from django.core.exceptions import ImproperlyConfigured
    from django.db import models

    with pytest.raises(ImproperlyConfigured):

        class Bad(ImmutableModel):
            name = models.CharField(max_length=5)

            class Meta:
                app_label = "journal"


# Final review: the journal head is the lock target that serializes sequence allocation.
# Real concurrency (two transactions racing on PostgreSQL READ COMMITTED) is exercised by the
# PostgreSQL CI run of this suite; locally, SQLite serializes writers, so these tests pin the
# design: every record goes through the single head row, never through the last entry.


def _head():
    from journal.models import JournalHead

    return JournalHead.objects.get(pk=1)


def test_head_exists_and_starts_at_genesis():
    head = _head()
    assert (head.last_seq, head.last_hash) == (0, "0" * 64)


def test_head_advances_with_each_record():
    e1 = record("a", None, {})
    assert (_head().last_seq, _head().last_hash) == (e1.seq, e1.hash)
    e2 = record("b", None, {})
    assert (_head().last_seq, _head().last_hash) == (e2.seq, e2.hash)
    assert list(JournalEntry.objects.values_list("seq", flat=True)) == [1, 2]


def test_record_locks_the_head_not_the_last_entry(monkeypatch):
    from django.db.models.query import QuerySet

    locked = []
    real_sfu = QuerySet.select_for_update

    def spy_sfu(self, *args, **kwargs):
        locked.append(self.model.__name__)
        return real_sfu(self, *args, **kwargs)

    record("a", None, {})
    monkeypatch.setattr(QuerySet, "select_for_update", spy_sfu)
    record("b", None, {})
    assert locked == ["JournalHead"]


def test_stale_last_entry_cannot_produce_a_duplicate_seq(monkeypatch):
    """Under READ COMMITTED a waiter used to re-read the old last entry and reuse its seq.
    The seq now comes from the locked head, so even a stale view of the entries is harmless."""
    record("a", None, {})
    stale = JournalEntry.objects.order_by("-seq").first()
    record("b", None, {})
    queryset_class = type(JournalEntry.objects.all())
    real_first = queryset_class.first

    def stale_first(self):
        return stale if self.model is JournalEntry else real_first(self)

    monkeypatch.setattr(queryset_class, "first", stale_first)
    e3 = record("c", None, {})
    monkeypatch.undo()
    assert e3.seq == 3 and e3.prev_hash == JournalEntry.objects.get(seq=2).hash
    assert verify_chain() == []


def test_missing_head_is_recreated_from_the_last_entry():
    """A flushed head row (e.g. a transactional test flush) is rebuilt, never reset to zero."""
    from django.db import connection

    record("a", None, {})
    e2 = record("b", None, {})
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM journal_journalhead")
    e3 = record("c", None, {})
    assert e3.seq == 3 and e3.prev_hash == e2.hash
    assert verify_chain() == []


def test_verify_chain_checks_the_head():
    from django.db import connection

    record("a", None, {})
    record("b", None, {})
    with connection.cursor() as cursor:  # a truncated tail leaves the head ahead
        cursor.execute("UPDATE journal_journalhead SET last_seq = 5")
    assert verify_chain() == [5]
    with connection.cursor() as cursor:
        cursor.execute("UPDATE journal_journalhead SET last_seq = 2, last_hash = %s", ["f" * 64])
    assert verify_chain() == [2]
