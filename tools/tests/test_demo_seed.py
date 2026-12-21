import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import demo_seed  # noqa: E402

pytestmark = pytest.mark.django_db


def test_demo_seed_fills_a_fresh_database_with_every_kind_of_content(client):
    from accounts.models import User
    from amendments.models import Amendment
    from declaration.models import ArticleTranslation
    from journal.models import JournalEntry
    from moderation.models import Masking

    seeded = demo_seed.seed()

    states = set(Amendment.objects.values_list("state", flat=True))
    assert {"adopted", "rejected", "open"} <= states
    stances = set(User.objects.exclude(stance=None).values_list("stance", flat=True))
    assert stances == {-2, -1, 0, 1, 2}
    assert User.objects.filter(kind="ai", responsible__isnull=False).exists()
    assert Masking.objects.count() == 1
    assert ArticleTranslation.objects.filter(language="fr").count() == 4
    assert JournalEntry.objects.count() > 10
    page = client.get(f"/amendments/{seeded['open']}/").content.decode()
    assert "position-map" in page and "accepted" in page and "diff-ins" in page


def test_demo_seed_refuses_a_database_with_accounts():
    demo_seed.seed()
    with pytest.raises(SystemExit):
        demo_seed.seed()
