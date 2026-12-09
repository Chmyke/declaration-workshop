import pytest
from accounts.models import User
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
def board(db):
    """Five committee members, none of them an amendment author in these tests."""
    return [make_human(f"c{i}", committee=True) for i in range(1, 6)]
