"""What the member just did is shown happening once, on the page the form returns to: the
server marks it (data-arrive, data-flash, data-cascade) for that page only."""

import re
from datetime import timedelta

import pytest
from accounts.models import User
from amendments.tests.factories import make_amendment
from debate import services
from debate.models import Argument, Reformulation
from debate.tests.factories import make_argument
from declaration.tests.factories import make_version
from django.utils import timezone

pytestmark = pytest.mark.django_db


@pytest.fixture
def amendment(member):
    return make_amendment(member, make_version("a", 1, 1, "A", "The old words"))


def _marked(html: str, mark: str) -> list[str]:
    """Ids of the elements carrying `mark`."""
    return re.findall(rf'id="([^"]+)"[^>]*\b{mark}\b', html)


def test_a_posted_argument_arrives_once(client, member, amendment):
    page = f"/amendments/{amendment.pk}/"
    client.force_login(member)
    response = client.post(f"{page}arguments/new/", {"side": "pro", "body": "My point"})
    argument = Argument.objects.get()
    assert response.url == f"{page}#argument-{argument.pk}"
    assert _marked(client.get(page).content.decode(), "data-arrive") == [f"argument-{argument.pk}"]
    assert "data-arrive" not in client.get(page).content.decode()


def test_a_sent_reformulation_arrives_and_an_accepted_one_flashes(client, member, other, amendment):
    page = f"/amendments/{amendment.pk}/"
    revision = make_argument(member, amendment, "pro", "Pro text").latest_revision
    client.force_login(other)
    response = client.post(f"/argument-revisions/{revision.pk}/reformulate/", {"body": "You say"})
    reformulation = Reformulation.objects.get()
    anchor = f"reformulation-{reformulation.pk}"
    assert response.url == f"{page}#{anchor}"
    assert _marked(client.get(page).content.decode(), "data-arrive") == [anchor]

    client.force_login(member)
    client.post(f"/reformulations/{reformulation.pk}/decide/", {"decision": "accept"})
    html = client.get(page).content.decode()
    assert _marked(html, "data-flash") == [anchor]
    assert "data-arrive" not in html


def test_a_refused_reformulation_does_not_flash(client, member, other, amendment):
    revision = make_argument(member, amendment, "pro", "Pro text").latest_revision
    reformulation = services.reformulate(other, revision, "You say")
    client.force_login(member)
    client.post(f"/reformulations/{reformulation.pk}/decide/", {"decision": "refuse"})
    assert "data-flash" not in client.get(f"/amendments/{amendment.pk}/").content.decode()


def test_a_revision_cascades_its_insertions_once(client, member, amendment):
    page = f"/amendments/{amendment.pk}/"
    client.force_login(member)
    client.post(f"{page}revise/", {"title": "A", "body": "The new words", "rationale": "Clearer"})
    assert amendment.revisions.count() == 2
    first, again = client.get(page).content.decode(), client.get(page).content.decode()
    assert 'class="compare" data-cascade' in first
    assert "data-cascade" not in again


def test_a_version_replaced_since_the_last_visit_cascades_on_its_difference(client, member):
    make_version("a", 1, 1, "A", "The old words")
    User.objects.filter(pk=member.pk).update(last_seen_at=timezone.now() - timedelta(days=1))
    make_version("a", 2, 1, "A", "The new words")
    client.force_login(member)
    assert "data-cascade" in client.get("/articles/a/diff/1/2/").content.decode()


def test_a_first_visit_shows_the_difference_at_rest(client, member):
    make_version("a", 1, 1, "A", "The old words")
    make_version("a", 2, 1, "A", "The new words")
    client.force_login(member)
    assert "data-cascade" not in client.get("/articles/a/diff/1/2/").content.decode()
