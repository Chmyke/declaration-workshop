"""The previous visit of a signed-in member, reference of the "new" marks.

A visit starts with a session, or after `VISIT_GAP` without activity (sessions can live for
weeks). Then the member's `last_seen_at` is set aside in the session as the previous visit
(None on a first visit, so nothing reads as new); it stays the reference until the next visit
starts. `last_seen_at` itself follows the member's activity, written at most once per
`TOUCH_INTERVAL` so an ordinary request costs no database write.

What is new plays its arrival only on the first page of a visit (later pages keep the static
"new" mark): a visit start sets a one-shot flag in the session, consumed by the first full
HTML page served (a redirect, such as the one after signing in, or an htmx fragment leaves it
for the page that follows)."""

from datetime import datetime, timedelta

from django.utils import timezone

from .models import User

SESSION_KEY = "previous_visit"
ARRIVALS_KEY = "visit_arrivals_pending"
TOUCH_INTERVAL = timedelta(minutes=5)
VISIT_GAP = timedelta(minutes=30)


def previous_visit(request) -> datetime | None:
    """The reference of this session's "new" marks, or None (first visit, anonymous)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return None
    stored = request.session.get(SESSION_KEY)
    return datetime.fromisoformat(stored) if stored else None


def note_visit(request, user: User) -> None:
    """Set the previous visit aside when a visit starts, then record that `user` is here."""
    now = timezone.now()
    seen = user.last_seen_at
    starting = SESSION_KEY not in request.session or (seen is not None and now - seen > VISIT_GAP)
    if starting:
        request.session[SESSION_KEY] = seen.isoformat() if seen else None
        request.session[ARRIVALS_KEY] = True
    if starting or seen is None or now - seen >= TOUCH_INTERVAL:
        User.objects.filter(pk=user.pk).update(last_seen_at=now)
        user.last_seen_at = now


def first_page_of_visit(request) -> bool:
    """True while serving the page that opens the visit: its new items play their arrival."""
    return getattr(request, "first_page_of_visit", False)


def _is_full_page(request, response) -> bool:
    return (
        response.status_code == 200
        and response.get("Content-Type", "").startswith("text/html")
        and "HX-Request" not in request.headers
    )


class LastVisitMiddleware:
    """Notes the visit of signed-in members (humans and AI accounts alike). Must come after
    the authentication middleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return self.get_response(request)
        note_visit(request, user)
        request.first_page_of_visit = request.session.get(ARRIVALS_KEY, False)
        response = self.get_response(request)
        if request.first_page_of_visit and _is_full_page(request, response):
            request.session.pop(ARRIVALS_KEY, None)
        return response
