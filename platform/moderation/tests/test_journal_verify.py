"""The public chain check is computed at most once a minute for a given journal head."""

import pytest
from django.core.cache import cache
from journal.services import record, verify_chain
from journal.tests.helpers import raw_update_payload

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()
    yield
    cache.clear()


def test_chain_check_result_is_kept_until_it_expires(client, monkeypatch):
    calls = []

    def counted():
        calls.append(1)
        return verify_chain()

    monkeypatch.setattr("moderation.views.verify_chain", counted)
    record("test.event", None, {"n": 1})
    record("test.event", None, {"n": 2})
    assert "The chain is intact" in client.get("/journal/verify/").content.decode()
    raw_update_payload(1, {"n": 9})
    assert "The chain is intact" in client.get("/journal/verify/").content.decode()
    assert len(calls) == 1
    cache.clear()  # what the expiry does after a minute
    assert "The chain is broken" in client.get("/journal/verify/").content.decode()
    assert len(calls) == 2


def test_a_new_entry_triggers_a_fresh_check(client):
    record("test.event", None, {"n": 1})
    assert "1 entry checked" in client.get("/journal/verify/").content.decode()
    record("test.event", None, {"n": 2})
    assert "2 entries checked" in client.get("/journal/verify/").content.decode()
