"""Provisional project-level views."""

from django.shortcuts import render


def home(request):
    """Public landing page, replaced by the declaration app later."""
    return render(request, "home.html")
