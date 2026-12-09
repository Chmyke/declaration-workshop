"""Module switches: is a workshop module on, and gating of views on it."""

from functools import wraps

from django.http import Http404

from .models import ModuleSwitch


def is_enabled(name: str) -> bool:
    """Return True only if the module has a row and is switched on."""
    return ModuleSwitch.objects.filter(name=name, enabled=True).exists()


def require_module(name: str):
    """View decorator: answer 404 while the module `name` is switched off."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not is_enabled(name):
                raise Http404
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
