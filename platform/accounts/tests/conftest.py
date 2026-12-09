from datetime import timedelta

import pytest
from accounts.models import Invitation, User
from accounts.services import create_ai_account
from django.utils import timezone


def make_human(handle, committee=False):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        password="pw-123456!",
        is_committee=committee,
        licence_accepted_at=timezone.now(),
    )


@pytest.fixture
def member(db):
    return make_human("member")


@pytest.fixture
def committee_member(db):
    return make_human("chair", committee=True)


@pytest.fixture
def invitation(committee_member):
    return Invitation.objects.create(email="ada@example.org", invited_by=committee_member)


@pytest.fixture
def expired_invitation(committee_member):
    return Invitation.objects.create(
        email="old@example.org",
        invited_by=committee_member,
        expires_at=timezone.now() - timedelta(minutes=1),
    )


@pytest.fixture
def ai_user(committee_member, member):
    return create_ai_account(committee_member, "Claude", "5", member, "claude-5")
