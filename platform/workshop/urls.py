"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("declaration.urls")),
    path("", include("amendments.urls")),
    path("", include("debate.urls")),
    path("", include("committee.urls")),
    path("", include("accounts.transcript_urls")),
    path("", include("moderation.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
    path("accounts/", include("accounts.urls")),
    path("admin/", admin.site.urls),
]
