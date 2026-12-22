"""Position map: who took part in an amendment and where they declared themselves."""

import re

import pytest
from amendments import services as amendments
from amendments.tests.factories import make_amendment
from committee import services as committee
from debate import services
from debate.positions import Placed, build_map
from debate.templatetags.debate_tags import bridge_path
from debate.tests.conftest import make_human
from debate.tests.factories import make_argument
from declaration.tests.factories import make_version
from django.utils import timezone, translation
from moderation.services import anonymize, mask

pytestmark = pytest.mark.django_db


def declared(user, stance):
    user.stance = stance
    user.save(update_fields=["stance"])
    return user


@pytest.fixture
def amendment(member):
    return make_amendment(member, make_version("a", 1, 1, "A", "x"))


def handles(placed: list[Placed]) -> list[str]:
    return [p.handle for p in placed]


def test_participants_grouped_by_declared_stance(member, other, third, amendment):
    declared(member, -2)
    declared(other, 1)
    declared(third, 1)
    amendments.support(amendment, other)
    make_argument(third, amendment, "con", "No")
    result = build_map(amendment)
    assert sorted(result.columns) == [-2, -1, 0, 1, 2]
    assert result.columns[-2] == [Placed("member", "author")]
    assert result.columns[1] == [
        Placed("other", "supporter"),
        Placed("third", "contributor"),
    ]
    assert result.columns[-1] == result.columns[0] == result.columns[2] == []
    assert result.undeclared == [] and result.ai == []


def test_each_person_appears_once_with_strongest_role(member, other, amendment):
    declared(other, 0)
    amendments.support(amendment, other)
    make_argument(other, amendment, "pro", "Yes")
    make_argument(member, amendment, "pro", "Mine")
    result = build_map(amendment)
    assert result.columns[0] == [Placed("other", "supporter")]
    assert handles(result.undeclared) == ["member"]  # author, not also contributor
    assert result.undeclared[0].role == "author"


def test_reformulation_author_is_a_contributor(member, other, amendment):
    services.reformulate(other, amendment.latest_revision, "You say that...")
    assert build_map(amendment).undeclared[1] == Placed("other", "contributor")


def test_ai_accounts_stand_apart(member, ai_user, amendment):
    declared(member, 2)
    make_argument(ai_user, amendment, "pro", "From an AI")
    result = build_map(amendment)
    assert handles(result.ai) == ["claude-5"]
    assert all("claude-5" not in handles(column) for column in result.columns.values())
    assert "claude-5" not in handles(result.undeclared)


def test_undeclared_humans_stand_apart(member, other, amendment):
    amendments.support(amendment, other)
    result = build_map(amendment)
    assert handles(result.undeclared) == ["member", "other"]
    assert all(column == [] for column in result.columns.values())


def test_bridge_only_for_accepted_reformulation_between_declared_stances(
    member, other, third, amendment
):
    declared(member, -2)
    declared(other, 2)
    rationale = amendment.latest_revision
    refused = services.reformulate(other, rationale, "First try")
    services.decide_reformulation(refused, member, False)
    assert build_map(amendment).bridges == []
    accepted = services.reformulate(other, rationale, "Second try")
    services.decide_reformulation(accepted, member, True)
    assert build_map(amendment).bridges == [(2, -2)]
    # A contester without a declared stance draws no bridge.
    pending = services.reformulate(third, rationale, "Third")
    services.decide_reformulation(pending, member, True)
    assert build_map(amendment).bridges == [(2, -2)]


def test_bridge_to_an_argument_author(member, other, third, amendment):
    declared(other, -1)
    declared(third, 1)
    argument = make_argument(other, amendment, "pro", "Yes")
    reformulation = services.reformulate(third, argument.latest_revision, "You say...")
    services.decide_reformulation(reformulation, other, True)
    assert build_map(amendment).bridges == [(1, -1)]


def test_masked_reformulation_draws_no_bridge(member, other, third, amendment):
    declared(other, -1)
    declared(third, 1)
    argument = make_argument(other, amendment, "pro", "Yes")
    reformulation = services.reformulate(third, argument.latest_revision, "You say...")
    services.decide_reformulation(reformulation, other, True)
    assert build_map(amendment).bridges == [(1, -1)]
    board = [make_human(f"judge{i}", committee=True) for i in range(3)]
    mask(reformulation, dict.fromkeys(board, True), "Off topic")
    assert build_map(amendment).bridges == []


def test_no_bridge_when_the_author_is_an_ai(member, other, ai_user, amendment):
    declared(other, 1)
    argument = make_argument(ai_user, amendment, "pro", "From an AI")
    reformulation = services.reformulate(other, argument.latest_revision, "You say...")
    services.decide_reformulation(reformulation, member, True)
    assert build_map(amendment).bridges == []


def test_anonymized_account_leaves_the_axis(member, other, amendment):
    declared(other, 1)
    amendments.support(amendment, other)
    anonymous = anonymize(other, other)
    result = build_map(amendment)
    assert result.columns[1] == []
    assert anonymous.public_handle in handles(result.undeclared)
    assert "other" not in handles(result.undeclared)


def _page(client, amendment, language="en") -> str:
    return client.get(
        f"/amendments/{amendment.pk}/", HTTP_ACCEPT_LANGUAGE=language
    ).content.decode()


def _map_html(page: str) -> str:
    return re.search(r'<section class="position-map".*?</section>', page, re.S).group(0)


def test_beyond_max_names_a_counter_replaces_the_names(client, member, amendment):
    declared(member, 0)
    for i in range(5):
        supporter = declared(make_human(f"s{i}"), 0)
        amendments.support(amendment, supporter)
    html = _map_html(_page(client, amendment))
    shown = re.findall(r'class="position-map__name">([^<]+)<', html.split("position-map__all")[0])
    assert shown == ["member", "s0", "s1", "s2"]
    assert "+2 more" in html
    # The full list under the map names everyone.
    full = html.split("position-map__all")[1]
    for handle in ["member", "s0", "s1", "s2", "s3", "s4"]:
        assert f">{handle}<" in full


def test_map_is_accessible_svg_with_bridge(client, member, other, amendment):
    declared(member, -2)
    declared(other, 2)
    reformulation = services.reformulate(other, amendment.latest_revision, "You say...")
    services.decide_reformulation(reformulation, member, True)
    html = _map_html(_page(client, amendment))
    svg = re.search(r"<svg.*?</svg>", html, re.S).group(0)
    assert 'role="img"' in svg and "<title" in svg and "<desc" in svg
    assert svg.count('class="position-map__bridge"') == 1
    assert "#" not in re.sub(r'(href|aria-\w+|id)="[^"]*"', "", svg)  # colours come from CSS


def test_arabic_page_keeps_sceptical_at_the_start_of_the_line(client, member, amendment):
    page = _page(client, amendment, "ar")
    assert 'dir="rtl"' in page
    html = _map_html(page)
    labels = re.findall(r'class="position-map__stance caps">([^<]+)<', html)
    with translation.override("ar"):
        expected = translation.gettext("Sceptical")
        last = translation.gettext("Precautionary")
    assert expected != "Sceptical"
    assert labels[0] == expected and labels[-1] == last


def test_bridge_paths_follow_the_columns():
    assert bridge_path(2, -2) == bridge_path(-2, 2) == "M 100 64 C 100 0, 900 0, 900 64"
    # Two people of the same stance: a small loop over their column, never a flat line.
    assert bridge_path(0, 0).startswith("M 460 64") and bridge_path(0, 0).endswith("540 64")


def _escalated(contester, target, author):
    """Three refusals by `author`, then the real escalation sweep."""
    for attempt in range(3):
        refused = services.reformulate(contester, target, f"Try {attempt}")
        services.decide_reformulation(refused, author, False)
    (escalated,) = services.escalate_due(timezone.now())
    return escalated


@pytest.mark.parametrize(("upheld", "bridges"), [(True, [(1, -1)]), (False, [])])
def test_committee_ruling_on_an_escalated_reformulation(member, other, upheld, bridges, amendment):
    declared(member, -1)
    declared(other, 1)
    escalated = _escalated(other, amendment.latest_revision, member)
    assert build_map(amendment).bridges == []
    board = [make_human(f"c{i}", committee=True) for i in range(3)]
    committee.arbitrate(escalated, {m: upheld for m in board}, "Ruling.")
    assert build_map(amendment).bridges == bridges
