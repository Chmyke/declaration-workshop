import pytest
from core.immutable import ImmutableError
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
