from debate import services
from debate.models import Argument


def make_argument(author, amendment, side="pro", body="A", contests=None) -> Argument:
    """Create an argument through the service (journal entry included) for tests."""
    return services.post_argument(author, amendment, side, body, contests)
