"""What the member just did, carried across the redirect that follows a form, so the page
that comes back can show it happening once: an argument arriving, a reformulation accepted, a
revision replacing the previous one.

One moment at a time, read once: reloading the page shows it at rest. Keys in use:
`argument` and `reformulation` (pk of what arrived), `accepted` (pk of the reformulation
accepted), `revised` (True)."""

SESSION_KEY = "moment"


def remember(request, **moment) -> None:
    """Note what the member just did, for the next page only."""
    request.session[SESSION_KEY] = moment


def take(request) -> dict:
    """The moment noted by the previous request, forgotten as it is read; {} when none."""
    return request.session.pop(SESSION_KEY, {})
