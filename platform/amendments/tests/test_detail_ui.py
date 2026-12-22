"""Amendment pages in the institutional style: detail, support via htmx, lists."""

import re

import pytest
from accounts.services import add_transcript
from amendments import services, views
from amendments.tests.factories import make_amendment
from debate import services as debate
from debate.tests.factories import make_argument
from declaration.tests.factories import make_version

pytestmark = pytest.mark.django_db


def _aside(html: str) -> str:
    return re.search(r'<aside class="aside"[^>]*>(.*?)</aside>', html, re.S).group(1)


def _restated(contester, target, decider):
    """`contester` restates `target` and its author accepts: `contester` may now contest it."""
    reformulation = debate.reformulate(contester, target, "You say that...")
    debate.decide_reformulation(reformulation, decider, True)
    return reformulation


@pytest.fixture
def version(db):
    return make_version("safety", 1, 1, "Safety", "The ability to stop a system is a condition.")


@pytest.fixture
def debate_with_two_amendments(member, other, version):
    """Two amendments, so the second one's first rationale revision has a database id above 1;
    `other` contests that revision."""
    make_amendment(member, version, rationale="first")
    second = make_amendment(member, version, rationale="second")
    rev = second.latest_revision
    _restated(other, rev, member)
    debate.post_argument(other, second, "con", "Not convinced", contests=rev)
    return second, rev


def test_contested_rationale_shows_revision_number_not_pk(client, debate_with_two_amendments):
    second, rev = debate_with_two_amendments
    assert rev.number == 1 and rev.pk != 1
    page = client.get(f"/amendments/{second.pk}/").content.decode()
    assert "rationale revision 1" in page  # number of the revision
    assert f"rationale revision {rev.pk}" not in page  # never its database id
    assert 'href="#rationale-1"' in page and 'id="rationale-1"' in page


def test_contested_argument_shows_revision_number_not_pk(client, member, other, version):
    first = make_amendment(member, version)
    make_argument(other, first, body="bump the argument revision ids")
    second = make_amendment(other, version)
    argument = make_argument(member, second, body="For it")
    rev = argument.latest_revision
    assert rev.number == 1 and rev.pk != 1
    _restated(other, rev, member)
    debate.post_argument(other, second, "con", "Against it", contests=rev)
    page = client.get(f"/amendments/{second.pk}/").content.decode()
    assert "argument by member, revision 1" in page
    assert f"revision {rev.pk}" not in page
    assert f'href="#argument-{argument.pk}"' in page


def test_support_via_htmx_returns_fragment(client, member, other, version):
    amendment = make_amendment(other, version)
    client.force_login(member)
    response = client.post(f"/amendments/{amendment.pk}/support/", HTTP_HX_REQUEST="true")
    html = response.content.decode()
    assert response.status_code == 200 and 'data-count="1"' in html
    assert "<html" not in html  # a fragment, not a page
    assert 'data-roll-from="0"' in html  # the counter rolls from its previous value
    assert "disabled" in html  # the member now supports it


def test_support_without_htmx_still_redirects(client, member, other, version):
    amendment = make_amendment(other, version)
    client.force_login(member)
    response = client.post(f"/amendments/{amendment.pk}/support/")
    assert response.status_code == 302
    assert response["Location"] == f"/amendments/{amendment.pk}/"


def test_refused_support_via_htmx_returns_fragment_with_reason(client, member, other, version):
    amendment = make_amendment(other, version)
    services.support(amendment, member)
    client.force_login(member)
    response = client.post(f"/amendments/{amendment.pk}/support/", HTTP_HX_REQUEST="true")
    html = response.content.decode()
    assert response.status_code == 200
    assert 'role="alert"' in html and "You already support this amendment." in html
    assert 'data-count="1"' in html and "data-roll-from" not in html


@pytest.fixture
def amendment_with_ai_argument(member, other, ai_user, version):
    """An amendment by `other`, with a pro argument by the AI account `member` answers for."""
    amendment = make_amendment(
        other, version, title="Safety", body="The ability to pause or stop a system is a condition."
    )
    transcript = add_transcript(member, ai_user, "log")
    debate.post_argument(ai_user, amendment, "pro", "Pausing is reversible.", None, transcript)
    return amendment, transcript


def test_detail_has_diff_status_aside_and_ai_badge(client, amendment_with_ai_argument):
    amendment, transcript = amendment_with_ai_argument
    html = client.get(f"/amendments/{amendment.pk}/").content.decode()
    assert "page--detail" in html
    diff = re.search(r'<div class="compare">(.*?)</div>\s*</div>\s*</div>', html, re.S).group(1)
    assert '<ins class="diff-ins">pause or </ins>' in diff
    assert "Version 1" in diff
    aside = _aside(html)
    assert "Open for debate" in aside
    assert 'data-count="0"' in aside
    assert 'href="/articles/safety/"' in aside
    card = re.search(r'<article class="card card--pro"[^>]*>(.*?)</article>', html, re.S).group(1)
    assert "Argument for" in card and "Pausing is reversible." in card
    assert 'class="badge badge--ai">AI<' in card
    assert "member" in card  # the responsible human
    assert f'href="/transcripts/{transcript.pk}/"' in card


def test_accepted_reformulation_card_has_accepted_badge(client, member, other, version):
    amendment = make_amendment(member, version)
    _restated(other, amendment.latest_revision, member)
    html = client.get(f"/amendments/{amendment.pk}/").content.decode()
    card = re.search(r'<div class="card card--reformulation"[^>]*>(.*?)</div>', html, re.S).group(1)
    assert '<span class="badge badge--ok">accepted</span>' in card
    assert "You say that..." in card


def test_argument_form_preselects_no_side(client, member, version):
    amendment = make_amendment(member, version)
    client.force_login(member)
    html = client.get(f"/amendments/{amendment.pk}/").content.decode()
    select = re.search(r'<select name="side"[^>]*>(.*?)</select>', html, re.S)
    assert select and "required" in select.group(0)
    options = re.findall(r"<option[^>]*>", select.group(1))
    assert options[0] == '<option value="" disabled selected>'
    assert all("selected" not in option for option in options[1:])


def test_create_and_delete_amendments_render_their_proposal(client, member, version):
    created = make_amendment(
        member, None, kind="create", title="New", body="Fresh text", position=2
    )
    html = client.get(f"/amendments/{created.pk}/").content.decode()
    assert "Fresh text" in html and "<del" not in html
    deleted = make_amendment(member, version, kind="delete", title="", body="")
    html = client.get(f"/amendments/{deleted.pk}/").content.decode()
    assert '<del class="diff-del">' in html


def test_global_list_newest_first_with_state_badges_and_filter(client, member, other, version):
    older = make_amendment(member, version, title="Older")
    newer = make_amendment(other, version, title="Newer")
    services.withdraw(older, member)
    html = client.get("/amendments/").content.decode()
    assert html.index(f"/amendments/{newer.pk}/") < html.index(f"/amendments/{older.pk}/")
    assert 'data-state="withdrawn">Withdrawn</span>' in html
    assert 'data-state="open">Open for debate</span>' in html
    assert re.search(r'<a href="/amendments/"[^>]*aria-current="page"', html)
    filtered = client.get("/amendments/?state=withdrawn").content.decode()
    assert f"/amendments/{older.pk}/" in filtered
    assert f"/amendments/{newer.pk}/" not in filtered
    unknown = client.get("/amendments/?state=bogus").content.decode()
    assert f"/amendments/{newer.pk}/" in unknown and f"/amendments/{older.pk}/" in unknown


def test_global_list_is_paginated_and_keeps_the_filter(client, member, version, monkeypatch):
    monkeypatch.setattr(views, "LIST_PAGE_SIZE", 2)
    for _ in range(3):
        make_amendment(member, version)
    html = client.get("/amendments/?state=open").content.decode()
    assert "?state=open&amp;page=2" in html
    assert client.get("/amendments/?state=open&page=2").status_code == 200


def test_header_links_to_the_amendments(client):
    assert 'href="/amendments/"' in client.get("/").content.decode()
