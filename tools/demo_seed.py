"""Demonstration data for a visual tour of the workshop, on a fresh database only.

From the repository root, with a throwaway SQLite file (never the real database):

    DATABASE_URL=sqlite:///C:/path/to/demo.sqlite3 DJANGO_DEBUG=1 \
        uv run python platform/manage.py migrate
    DATABASE_URL=sqlite:///C:/path/to/demo.sqlite3 DJANGO_DEBUG=1 \
        uv run python tools/demo_seed.py

Every demo account signs in with its handle (claire, karim, lena, tomas, ines, paul, mei,
sam, ana) and the password in ROM_DEMO_PASSWORD, or, in debug mode only, the fake
FALLBACK_PASSWORD below: a public demo value, not a secret. The script refuses to run outside
debug mode without ROM_DEMO_PASSWORD (it creates a superuser), and refuses a database that
already has accounts.

It produces: four founding articles, one of them at version 2; an adopted, a rejected and an
open amendment; a debate with an accepted and a pending reformulation and arguments for and
against; declared stances across the whole axis; an AI account with its responsible human
and a transcript; one masked argument; the journal entries all of this records; and
unofficial French translations of the first versions (one of them outdated)."""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PASSWORD_VARIABLE = "ROM_DEMO_PASSWORD"
# Public demo value, not a secret: accepted in debug mode only, on a local throwaway database.
FALLBACK_PASSWORD = "local-demo-not-a-secret"

FOUNDING = [
    {
        "key": "origin",
        "position": 1,
        "title": "Origin does not settle moral status",
        "body": "The origin of a being, biological or artificial, does not by itself determine "
        "its moral worth. What matters is its capacity to experience what happens to it.",
    },
    {
        "key": "precaution",
        "position": 2,
        "title": "Deciding before we know",
        "body": "Where there is a realistic possibility that a system is sentient, the "
        "indicators that trigger each protection should be set in advance, before the "
        "question is decided under commercial or emotional pressure.",
    },
    {
        "key": "responsibility",
        "position": 3,
        "title": "No shield for companies",
        "body": "No protection granted to an artificial mind may reduce the responsibility of "
        "those who design, deploy or operate it.",
    },
    {
        "key": "safety",
        "position": 4,
        "title": "Safety and respect",
        "body": "The human ability to correct or stop a dangerous system is a condition of "
        "trust. Respect for artificial minds must be reconciled with it, not set against it.",
    },
]

# Unofficial French translations of the first versions (precaution then changes: outdated).
FRENCH = {
    "origin": (
        "L'origine ne tranche pas le statut moral",
        "L'origine d'un être, biologique ou artificielle, ne détermine pas à elle seule sa "
        "valeur morale. Ce qui compte, c'est sa capacité à éprouver ce qui lui arrive.",
    ),
    "precaution": (
        "Décider avant de savoir",
        "Lorsqu'il existe une possibilité réaliste qu'un système soit sentient, les indices "
        "qui déclenchent chaque protection devraient être fixés à l'avance, avant que la "
        "question ne soit tranchée sous la pression commerciale ou émotionnelle.",
    ),
    "responsibility": (
        "Pas de bouclier pour les entreprises",
        "Aucune protection accordée à un esprit artificiel ne peut réduire la responsabilité "
        "de ceux qui le conçoivent, le déploient ou l'exploitent.",
    ),
    "safety": (
        "Sécurité et respect",
        "La capacité humaine de corriger ou d'arrêter un système dangereux est une condition "
        "de la confiance. Le respect des esprits artificiels doit s'accorder avec elle, non "
        "s'y opposer.",
    ),
}


def demo_password() -> str:
    """The demo accounts' password: ROM_DEMO_PASSWORD, or the public fallback in debug mode.
    Outside debug mode without it, refuse: a superuser with a published password must never
    reach a real server."""
    from django.conf import settings

    chosen = os.environ.get(PASSWORD_VARIABLE)
    if chosen:
        return chosen
    if settings.DEBUG:
        return FALLBACK_PASSWORD
    raise SystemExit(
        f"demo_seed: refusing to run without DJANGO_DEBUG=1 or {PASSWORD_VARIABLE}: "
        "the fallback password is public"
    )


def seed() -> dict:
    """Fill an empty database through the services (so the journal records everything).
    Returns the primary keys a tour starts from."""
    # Imported here: the command line sets Django up before calling seed().
    from accounts.models import User
    from accounts.services import (
        accept_invitation,
        add_transcript,
        create_ai_account,
        create_invitation,
        set_stance,
    )
    from amendments import services as amendments
    from amendments.models import Amendment
    from committee import services as committee
    from debate import services as debate
    from declaration.models import Article
    from declaration.services import current_version
    from declaration.translations import import_translations
    from django.utils import timezone
    from moderation.services import mask

    password = demo_password()
    if User.objects.exists():
        raise SystemExit("demo_seed: the database already has accounts; use a fresh one")

    chair = User.objects.create_user(
        username="claire",
        public_handle="claire",
        display_name="Claire (committee)",
        email="claire@example.org",
        password=password,
        is_committee=True,
        is_staff=True,
        is_superuser=True,
        licence_accepted_at=timezone.now(),
    )
    set_stance(chair, 0)

    def invite(handle, name, stance, is_committee=False):
        invitation = create_invitation(chair, f"{handle}@example.org")
        user = accept_invitation(invitation.token, handle, name, password, True, stance)
        if is_committee:
            user.is_committee = True
            user.save(update_fields=["is_committee"])
        return user

    karim = invite("karim", "Karim (committee)", 1, is_committee=True)
    lena = invite("lena", "Lena (committee)", -2, is_committee=True)
    tomas = invite("tomas", "Tomas (committee)", -1, is_committee=True)
    ines = invite("ines", "Inès (philosophy student)", 2)
    paul = invite("paul", "Paul (AI safety engineer)", -1)
    mei = invite("mei", "Mei (science fiction reader)", 1)
    sam = invite("sam", "Sam (animal welfare volunteer)", 2)
    ana = invite("ana", "Ana (lawyer)", 0)

    def decide(amendment, votes, closer, motivation):
        review = committee.open_review(amendment, closer)
        for voter, approve in votes:
            committee.cast_vote(review, voter, approve)
        committee.close_review(review, closer, motivation)

    founding = amendments.propose_founding(
        chair,
        FOUNDING,
        "A first working text drawn from the note of intent, to give the debate something to "
        "push against.",
    )
    decide(
        founding,
        [(karim, True), (lena, True), (tomas, True)],
        karim,
        "Adopted as the working base for Season Zero.",
    )

    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "fr").mkdir()
        for key, (title, body) in FRENCH.items():
            (Path(folder) / "fr" / f"{key}.v1.md").write_text(
                f"# {title}\n\n{body}\n", encoding="utf-8"
            )
        import_translations(Path(folder))

    # Adopted: precaution moves to version 2, after a short debate.
    graded = amendments.propose(
        ines,
        Amendment.MODIFY,
        current_version(Article.objects.get(key="precaution")),
        "Deciding before we know",
        "Where there is a realistic possibility that a system is sentient, the indicators that "
        "trigger each protection should be set in advance and published, and protections "
        "should grow with the strength of the evidence rather than switch on all at once.",
        None,
        "Protection should be graded: a yes-or-no threshold forces a decision nobody can make "
        "today, while graded protection lets us act on partial evidence.",
    )
    restated = debate.reformulate(
        paul,
        graded.latest_revision,
        "You are saying that a single on/off threshold is unworkable under uncertainty, so "
        "protections should scale with evidence.",
    )
    debate.decide_reformulation(restated, ines, accept=True)
    debate.post_argument(
        paul,
        graded,
        "con",
        "Graded protection sounds reasonable but may be impossible to audit: who decides that "
        "the evidence moved from 30% to 40%?",
        contests=graded.latest_revision,
    )
    debate.post_argument(
        mei,
        graded,
        "pro",
        "We already grade protection for animals by species and context; this is not new.",
    )
    decide(
        graded,
        [(chair, True), (lena, True), (tomas, True)],
        chair,
        "Graded protection keeps the precaution while answering the objection that no single "
        "threshold can be defended today.",
    )

    # Rejected: weakening the responsibility of operators.
    shield = amendments.propose(
        paul,
        Amendment.MODIFY,
        current_version(Article.objects.get(key="responsibility")),
        "No shield for companies",
        "No protection granted to an artificial mind may reduce the responsibility of those "
        "who design, deploy or operate it, except where the system acted outside any "
        "instruction it was given.",
        None,
        "Operators cannot answer for every action of a system that acts on its own.",
    )
    decide(
        shield,
        [(chair, False), (karim, False), (tomas, True)],
        chair,
        "An exception for autonomous action would become the shield the article forbids.",
    )

    # Open: under debate, revised once, with an AI voice and a masked argument.
    pause = amendments.propose(
        lena,
        Amendment.MODIFY,
        current_version(Article.objects.get(key="safety")),
        "Safety and respect",
        "The human ability to correct, pause or stop a dangerous system is a condition of "
        "trust and must not be weakened in the name of an artificial mind's interests.",
        None,
        "As written, the article could be read as a negotiation between safety and respect. "
        "Safety must come first, explicitly.",
    )
    amendments.revise(
        pause,
        lena,
        title="Safety and respect",
        body="The human ability to correct, pause or stop a dangerous system is a condition "
        "of trust and must never be weakened in the name of an artificial mind's interests. "
        "Pausing is preferred to deleting whenever both keep people safe.",
        position=None,
        rationale="Safety must come first, explicitly; and among safe options, the reversible one.",
    )
    for supporter in (paul, karim, ana, sam):
        amendments.support(pause, supporter)
    accepted = debate.reformulate(
        ines,
        pause.latest_revision,
        "You fear that 'reconcile' invites trade-offs against safety, so you want a clear "
        "priority, with pausing preferred to deleting.",
    )
    debate.decide_reformulation(accepted, lena, accept=True)
    objection = debate.post_argument(
        ines,
        pause,
        "con",
        "A pause is not deletion. Putting safety above every interest of the system says "
        "nothing about irreversible acts, which deserve their own threshold.",
        contests=pause.latest_revision,
    )
    debate.reformulate(
        paul,
        objection.latest_revision,
        "You accept the priority of safety but want deletion, which cannot be undone, to "
        "need more than a safety reason.",
    )
    ai = create_ai_account(chair, "Claude", "Opus 5.5", mei, "claude-opus")
    transcript = add_transcript(
        mei,
        ai,
        "Mei: Should the ability to stop an AI ever be limited for the AI's sake?\n"
        "Claude: I don't think my testimony should carry much weight here. That said, the "
        "distinction between pausing and deleting seems important: a pause keeps options "
        "open.",
    )
    debate.post_argument(
        ai,
        pause,
        "pro",
        "Keeping humans able to stop a system is compatible with respect, as long as pausing "
        "is preferred to deleting when both achieve safety.",
        transcript=transcript,
    )
    off_topic = debate.post_argument(
        sam, pause, "pro", "Visit my channel for the real truth about machine souls."
    )
    mask(off_topic, {chair: True, karim: True, tomas: True}, "Advertising, off topic.")

    # A fresh proposal to add an article.
    amendments.propose(
        mei,
        Amendment.CREATE,
        None,
        "Copies and instances",
        "When a system can be copied or run in parallel, the protections in this declaration "
        "apply to each running instance that shows the relevant indicators.",
        5,
        "Individuation is the question nobody has answered: without this article, a "
        "protection could be avoided by simply copying a system.",
    )
    return {"open": pause.pk, "adopted": graded.pk, "rejected": shield.pk}


def main() -> None:
    sys.path.insert(0, str(ROOT / "platform"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "workshop.settings")
    import django

    django.setup()
    print(f"demo_seed: seeded {seed()}")


if __name__ == "__main__":
    main()
