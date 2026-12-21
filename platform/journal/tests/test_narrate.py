"""Every journal entry reads as a plain sentence of its own, without revealing more than the
raw entry does (no anonymized name, no masked text)."""

import re
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from accounts.models import User
from accounts.services import add_transcript, create_ai_account, set_stance
from amendments import services as amendments
from amendments.models import Amendment
from committee import services as committee
from debate import services as debate
from declaration.models import Article
from declaration.services import current_version
from declaration.translations import import_translations
from django.utils import timezone
from django.utils.translation import activate, override
from journal.models import JournalEntry
from journal.narrate import SENTENCES, VARIANT_FIELDS, sentence, sentence_key
from journal.services import record
from moderation import services as moderation

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def english():
    """A request in another language leaves it active in the thread: start and end in English."""
    activate("en")
    yield
    activate("en")


PLATFORM = Path(__file__).resolve().parents[2]
RECORDED_EVENT = re.compile(r"\brecord\(\s*\"([a-z_]+\.[a-z_]+)\"")


def recorded_events() -> set[str]:
    """Every event name passed to `record(` in the application code (tests excluded)."""
    events = set()
    for path in PLATFORM.rglob("*.py"):
        if "tests" in path.parts or "migrations" in path.parts:
            continue
        events |= set(RECORDED_EVENT.findall(path.read_text(encoding="utf-8")))
    return events


def human(handle, committee_member=False):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        password="pw-123456!",
        is_committee=committee_member,
        licence_accepted_at=timezone.now(),
    )


def decide(amendment, voters, approve, motivation="Motivated."):
    review = committee.open_review(amendment, voters[0])
    for voter in voters:
        committee.cast_vote(review, voter, approve)
    return committee.close_review(review, voters[0], motivation)


def full_run():
    """The workshop path, plus a withdrawal, an escalation and its arbitration, a masking, a
    rejection, a stance change, a translation import and an anonymization."""
    chair = human("chair", committee_member=True)
    board = [human(f"c{i}", committee_member=True) for i in range(1, 5)]
    ada, bob, rita = human("ada"), human("bob"), human("rita")

    founding = amendments.propose_founding(
        chair,
        [{"key": "dignity", "position": 1, "title": "Dignity", "body": "Minds have dignity."}],
        "A first text to work from.",
    )
    decide(founding, board[:3], True)
    target = current_version(Article.objects.get(key="dignity"))

    amendment = amendments.propose(
        ada, Amendment.MODIFY, target, "Dignity", "Minds have inherent dignity.", None, "Clearer."
    )
    amendments.support(amendment, bob)
    amendments.revise(amendment, ada, rationale="Clearer still.")
    rationale = amendment.latest_revision
    reformulation = debate.reformulate(bob, rationale, "You say the text is clearer.")
    debate.decide_reformulation(reformulation, ada, accept=True)
    argument = debate.post_argument(bob, amendment, "con", "Not clearer.", contests=rationale)
    debate.revise_argument(argument, bob, "Not clearer at all.")
    ai = create_ai_account(chair, "Claude", "5", rita, "claude-5")
    transcript = add_transcript(rita, ai, "Rita: thoughts?\nClaude: it helps.")
    debate.post_argument(ai, amendment, "pro", "It helps readers.", transcript=transcript)

    # A reformulation left unanswered goes to the committee, which upholds it.
    pending = debate.reformulate(ada, argument.latest_revision, "You say it is not clearer.")
    (escalated,) = debate.escalate_due(timezone.now() + timedelta(days=8))
    assert escalated.pk == pending.pk
    for member in board[:3]:
        committee.cast_arbitration_vote(escalated, member, True)
    committee.close_arbitration(escalated, board[0], "A fair restatement.")

    # A competing amendment under review is outdated by the adoption, updated, withdrawn.
    rival = amendments.propose(ada, Amendment.MODIFY, target, "Dignity", "Dignity.", None, "Short.")
    committee.open_review(rival, board[0])
    decide(amendment, board[:3], True)
    rival.refresh_from_db()
    amendments.update_to_current(rival, ada, rationale="Rebased.")
    committee.open_review(rival, board[0])
    amendments.withdraw(rival, ada)

    # One amendment is masked during its review, another rejected.
    spam = amendments.propose(bob, Amendment.CREATE, None, "Buy", "Buy now.", 2, "Spam text.")
    committee.open_review(spam, board[0])
    moderation.mask(spam, {member: True for member in board[:3]}, "Advertising.")
    weak = amendments.propose(bob, Amendment.CREATE, None, "Weak", "Weak.", 2, "Weak.")
    decide(weak, board[:3], False, "Too vague.")

    set_stance(rita, 1)
    with TemporaryDirectory() as folder:
        (Path(folder) / "fr").mkdir()
        (Path(folder) / "fr" / "dignity.v1.md").write_text(
            "# Dignité\n\nLes esprits ont une dignité.", encoding="utf-8"
        )
        import_translations(Path(folder))
    return moderation.anonymize(bob, requested_by=bob)


def test_every_recorded_event_has_a_sentence():
    events = recorded_events()
    assert {"amendment.proposed", "moderation.masked", "account.anonymized"} <= events
    assert events - SENTENCES.keys() == set()


def test_every_variant_belongs_to_an_event_with_a_variant_field():
    for key in SENTENCES:
        event, _, variant = key.partition(":")
        assert event in SENTENCES
        assert not variant or event in VARIANT_FIELDS


def test_every_entry_of_a_full_run_has_its_own_sentence():
    full_run()
    entries = list(JournalEntry.objects.order_by("seq"))
    assert {entry.event for entry in entries} == recorded_events()
    for entry in entries:
        key = sentence_key(entry)
        field = VARIANT_FIELDS.get(entry.event)
        if field is not None and field in entry.payload:
            assert key and ":" in key, f"no variant sentence for {entry.event} {entry.payload}"
        text = sentence(entry, {})
        assert key is not None and text != entry.event
        assert "?" not in text and "%(" not in text, text


def test_unknown_event_reads_as_its_name():
    entry = record("future.event", None, {})
    assert sentence(entry, {}) == "future.event"


def test_sentences_use_the_displayed_handle_and_never_the_old_one(client):
    bob = full_run()
    html = client.get("/journal/").content.decode()
    assert f"{bob.public_handle} argued against amendment" in html
    assert not re.search(r"\bbob\b", html)


def test_masked_text_never_appears_in_the_journal(client):
    full_run()
    html = client.get("/journal/").content.decode()
    assert "Buy now." not in html and "Spam text." not in html
    assert "Reason: Advertising." in html


def test_journal_shows_the_sentence_above_the_raw_entry(client):
    member = human("member")
    record("amendment.supported", member, {"amendment": 7})
    html = client.get("/journal/").content.decode()
    assert '<p class="journal-list__sentence">member supported amendment 7.</p>' in html
    assert "<code>amendment.supported</code>" in html


def test_masking_reason_is_marked_as_original_language_outside_english():
    entry = record(
        "moderation.masked",
        None,
        {"content_type": "debate.argument", "id": 3, "reason": "Spam.", "approvals": 3, "votes": 3},
    )
    assert sentence(entry, {}).endswith("Reason: Spam.")
    with override("fr"):
        assert "(dans la langue d'origine)" in sentence(entry, {})


def test_journal_at_opens_the_page_holding_the_entry(client):
    for index in range(105):
        record("amendment.supported", None, {"amendment": index})
    last = JournalEntry.objects.order_by("-seq").first()
    html = client.get(f"/journal/?at={last.seq}").content.decode()
    assert f'id="entry-{last.seq}"' in html
    assert 'id="entry-1"' not in html


@pytest.mark.parametrize(
    ("event", "payload", "expected"),
    [
        ("moderation.masked", {"content_type": "debate.argument"}, "masked argument 3"),
        ("moderation.masked", {"content_type": "debate.reformulation"}, "masked reformulation 3"),
        ("moderation.masked", {"content_type": "accounts.transcript"}, "masked transcript 3"),
        ("moderation.masked", {"content_type": "amendments.amendment"}, "masked amendment 3"),
        ("debate.escalated", {"reason": "refusals"}, "after repeated refusals"),
    ],
)
def test_variants_read_their_own_sentence(event, payload, expected):
    common = {"id": 3, "reason": "Spam.", "approvals": 3, "votes": 3, "reformulation": 3}
    entry = record(event, None, {**common, **payload})
    assert sentence_key(entry) == f"{event}:{next(iter(payload.values()))}"
    assert expected in sentence(entry, {})
