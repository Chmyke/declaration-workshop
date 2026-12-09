from datetime import timedelta

import pytest
from accounts.models import Invitation, User
from accounts.rules import INVITATION_EXPIRY, can_vote_or_support, can_write
from accounts.services import accept_invitation, create_ai_account, create_invitation
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone

PW = "pw-123456!"


def test_only_committee_can_invite(member, committee_member):
    with pytest.raises(PermissionDenied):
        create_invitation(member, "x@example.org")
    invitation = create_invitation(committee_member, "x@example.org")
    assert isinstance(invitation, Invitation)
    assert invitation.invited_by == committee_member
    assert len(invitation.token) >= 32
    delta = invitation.expires_at - timezone.now()
    assert timedelta(days=13) < delta <= INVITATION_EXPIRY


def test_invitation_tokens_are_unique(committee_member):
    a = create_invitation(committee_member, "a@example.org")
    b = create_invitation(committee_member, "b@example.org")
    assert a.token != b.token


def test_accept_requires_licence(invitation):
    with pytest.raises(ValidationError):
        accept_invitation(invitation.token, "ada", "Ada", PW, accept_licence=False)
    invitation.refresh_from_db()
    assert invitation.accepted_at is None


def test_accept_creates_member(invitation):
    user = accept_invitation(invitation.token, "ada", "Ada", PW, accept_licence=True)
    assert user.kind == "human"
    assert user.licence_accepted_at is not None
    assert user.check_password(PW)
    assert user.email == "ada@example.org"
    assert can_write(user) and can_vote_or_support(user)
    invitation.refresh_from_db()
    assert invitation.accepted_at is not None


def test_invitation_is_single_use(invitation):
    accept_invitation(invitation.token, "ada", "Ada", PW, accept_licence=True)
    with pytest.raises(ValidationError):
        accept_invitation(invitation.token, "ada2", "Ada", PW, accept_licence=True)


def test_unknown_token_rejected(db):
    with pytest.raises(ValidationError):
        accept_invitation("nope", "ada", "Ada", PW, accept_licence=True)


def test_expired_invitation_rejected(expired_invitation):
    with pytest.raises(ValidationError):
        accept_invitation(expired_invitation.token, "ada", "Ada", PW, accept_licence=True)


def test_accept_rejects_taken_handle(invitation, member):
    with pytest.raises(ValidationError):
        accept_invitation(invitation.token, "member", "Ada", PW, accept_licence=True)


def test_accept_rejects_weak_password(invitation):
    with pytest.raises(ValidationError):
        accept_invitation(invitation.token, "ada", "Ada", "123", accept_licence=True)


def test_ai_account_needs_human_responsible(committee_member, ai_user):
    with pytest.raises(ValidationError):
        create_ai_account(committee_member, "Other", "1", ai_user, "other-1")


def test_ai_account_committee_only(member):
    with pytest.raises(PermissionDenied):
        create_ai_account(member, "Other", "1", member, "other-1")


def test_ai_account_properties(ai_user, member):
    assert ai_user.kind == "ai"
    assert ai_user.responsible == member
    assert not ai_user.has_usable_password()
    assert ai_user.public_handle == "claude-5"


def test_ai_model_clean_requires_human_responsible(ai_user, member):
    bad = User(public_handle="bad", display_name="Bad", kind="ai", responsible=ai_user)
    with pytest.raises(ValidationError):
        bad.clean()
    human_with_responsible = User(
        public_handle="h", display_name="H", kind="human", responsible=member
    )
    with pytest.raises(ValidationError):
        human_with_responsible.clean()


def test_ai_cannot_vote_or_support(ai_user):
    assert can_write(ai_user) and not can_vote_or_support(ai_user)


def test_anonymous_and_unlicensed_cannot_write(member):
    assert not can_write(AnonymousUser())
    member.licence_accepted_at = None
    assert not can_write(member) and not can_vote_or_support(member)


def test_public_handle_is_unique(member):
    with pytest.raises(IntegrityError):
        User.objects.create(username="other", public_handle="member", display_name="Dup")


def test_accept_view_flow(client, invitation):
    url = reverse("accounts:accept", args=[invitation.token])
    assert client.get(url).status_code == 200
    data = {"public_handle": "ada", "display_name": "Ada", "password": PW}
    refused = client.post(url, data)
    assert refused.status_code == 200
    assert not User.objects.filter(public_handle="ada").exists()
    response = client.post(url, {**data, "accept_licence": "on"})
    assert response.status_code == 302
    assert User.objects.get(public_handle="ada").licence_accepted_at is not None


def test_accept_view_expired(client, expired_invitation):
    url = reverse("accounts:accept", args=[expired_invitation.token])
    data = {"public_handle": "ada", "display_name": "Ada", "password": PW, "accept_licence": "on"}
    assert client.post(url, data).status_code == 200
    assert not User.objects.filter(public_handle="ada").exists()


def test_accept_view_unknown_token(client, db):
    assert client.get(reverse("accounts:accept", args=["nope"])).status_code == 404


def test_login_and_logout(client, member):
    assert client.get(reverse("accounts:login")).status_code == 200
    assert (
        client.post(reverse("accounts:login"), {"username": "member", "password": PW}).status_code
        == 302
    )
    assert "_auth_user_id" in client.session
    assert client.post(reverse("accounts:logout")).status_code == 302
    assert "_auth_user_id" not in client.session
