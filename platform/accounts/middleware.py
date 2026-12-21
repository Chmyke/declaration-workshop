"""The previous visit of a signed-in member, reference of the "new" marks.

A visit starts with a session, or after `VISIT_GAP` without activity (sessions can live for
weeks). Then the member's `last_seen_at` is set aside in the session as the previous visit
(None on a first visit, so nothing reads as new); it stays the reference until the next visit
starts. `last_seen_at` itself follows the member's activity, written at most once per
`TOUCH_INTERVAL` so an ordinary request costs no database write."""

from datetime import datetime, timedelta

from django.utils import timezone

from .models import User

SESSION_KEY = "previous_visit"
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
    if starting or seen is None or now - seen >= TOUCH_INTERVAL:
        User.objects.filter(pk=user.pk).update(last_seen_at=now)
        user.last_seen_at = now


class LastVisitMiddleware:
    """Notes the visit of signed-in members (humans and AI accounts alike). Must come after
    the authentication middleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            note_visit(request, user)
        return self.get_response(request)
