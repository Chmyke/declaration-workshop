from accounts.services import add_transcript
from amendments import services
from amendments.models import Amendment


def make_amendment(
    author,
    target_version=None,
    kind="modify",
    title="T",
    body="B",
    position=None,
    rationale="R",
) -> Amendment:
    """Create an amendment through the service (journal entry included) for tests."""
    transcript = add_transcript(author.responsible, author, "t") if author.kind == "ai" else None
    return services.propose(
        author, kind, target_version, title, body, position, rationale, transcript
    )
