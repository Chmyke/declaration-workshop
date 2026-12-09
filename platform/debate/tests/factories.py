from accounts.services import add_transcript
from debate import services
from debate.models import Argument


def make_argument(author, amendment, side="pro", body="A", contests=None) -> Argument:
    """Create an argument through the service (journal entry included) for tests.

    An AI author gets a transcript from its responsible human, as the service requires."""
    transcript = add_transcript(author.responsible, author, "t") if author.kind == "ai" else None
    return services.post_argument(author, amendment, side, body, contests, transcript)
