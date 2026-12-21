"""Small request helpers shared by the apps."""


def is_htmx(request) -> bool:
    """True when htmx sent the request (it sets the `HX-Request: true` header)."""
    return request.headers.get("HX-Request") == "true"
