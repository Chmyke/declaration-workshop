import pytest
from accounts.models import User
from accounts.rules import STANCES
from accounts.services import accept_invitation, create_ai_account, set_stance
from django.core.exceptions import ValidationError
from django.urls import reverse
from journal.models import JournalEntry
from moderation.services import anonymize

pytestmark = pytest.mark.django_db


def stance_entries():
    return list(JournalEntry.objects.filter(event="account.stance_changed"))


@pytest.mark.parametrize("value", [v for v, _label in STANCES] + [None])
def test_accepted_values(member, value):
    assert set_stance(member, value).stance == value


@pytest.mark.parametrize("value", [3, -3, 99, True, "1"])
def test_refused_values(member, value):
    with pytest.raises(ValidationError):
        set_stance(member, value)
    member.refresh_from_db()
    assert member.stance is None
    assert stance_entries() == []


def test_ai_account_refused(member):
    ai = create_ai_account(member, "Model", "1", member, "bot") if member.is_committee else None
    if ai is None:
        member.is_committee = True
        member.save()
        ai = create_ai_account(member, "Model", "1", member, "bot")
    with pytest.raises(ValidationError):
        set_stance(ai, 1)


def test_journal_once_per_real_change(member):
    set_stance(member, 2)
    set_stance(member, 2)
    set_stance(member, -1)
    set_stance(member, None)
    set_stance(member, None)
    payloads = [e.payload for e in stance_entries()]
    assert payloads == [
        {"user": member.pk, "old": None, "new": 2},
        {"user": member.pk, "old": 2, "new": -1},
        {"user": member.pk, "old": -1, "new": None},
    ]


def test_anonymize_clears_stance(member):
    set_stance(member, 1)
    anonymize(member, requested_by=member)
    member.refresh_from_db()
    assert member.stance is None


def test_accept_invitation_applies_stance(invitation):
    user = accept_invitation(
        invitation.token, "ada", "Ada", "pw-123456!x", accept_licence=True, stance=-2
    )
    assert user.stance == -2
    assert len(stance_entries()) == 1


def test_accept_invitation_without_stance_journals_nothing(invitation):
    user = accept_invitation(invitation.token, "ada", "Ada", "pw-123456!x", accept_licence=True)
    assert user.stance is None
    assert stance_entries() == []


def test_accept_form_stance_optional_and_applied(client, invitation):
    data = {
        "public_handle": "ada",
        "display_name": "Ada",
        "password": "pw-123456!x",
        "accept_licence": "on",
        "stance": "1",
    }
    client.post(reverse("accounts:accept", args=[invitation.token]), data)
    assert User.objects.get(public_handle="ada").stance == 1


def test_profile_requires_login(client):
    response = client.get(reverse("profile"))
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_profile_set_and_withdraw(client, member):
    client.force_login(member)
    assert client.get(reverse("profile")).status_code == 200
    client.post(reverse("profile"), {"stance": "-1"})
    member.refresh_from_db()
    assert member.stance == -1
    client.post(reverse("profile"), {"stance": ""})
    member.refresh_from_db()
    assert member.stance is None
