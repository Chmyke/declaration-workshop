import pytest
from accounts.models import User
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
def other(db):
    return make_human("other")


@pytest.fixture
def third(db):
    return make_human("third")


@pytest.fixture
def chair(db):
    return make_human("chair", committee=True)


@pytest.fixture
def ai_user(chair, member):
    return create_ai_account(chair, "Claude", "5", member, "claude-5")
