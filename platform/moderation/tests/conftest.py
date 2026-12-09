import pytest
from accounts.models import User
from accounts.services import create_ai_account
from django.utils import timezone


def make_human(handle, committee=False):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        email=f"{handle}@example.org",
        password="pw-123456!",
        is_committee=committee,
        licence_accepted_at=timezone.now(),
    )


@pytest.fixture
def author(db):
    return make_human("alice")


@pytest.fixture
def other(db):
    return make_human("bob")


@pytest.fixture
def chair(db):
    return make_human("chair", committee=True)


@pytest.fixture
def board(db):
    """Five human committee members, none of them an author in these tests."""
    return [make_human(f"c{i}", committee=True) for i in range(1, 6)]


@pytest.fixture
def ai_user(chair, author):
    return create_ai_account(chair, "Claude", "5", author, "claude-5")


@pytest.fixture
def yes(board):
    """Three votes in favour."""
    return {member: True for member in board[:3]}
