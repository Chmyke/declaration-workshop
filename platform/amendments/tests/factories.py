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
    return services.propose(author, kind, target_version, title, body, position, rationale)
