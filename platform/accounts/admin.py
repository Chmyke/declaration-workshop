from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Invitation, User


@admin.register(User)
class WorkshopUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        (
            "Workshop",
            {
                "fields": (
                    "public_handle",
                    "display_name",
                    "kind",
                    "is_committee",
                    "licence_accepted_at",
                    "ai_system",
                    "ai_version",
                    "responsible",
                )
            },
        ),
    )
    list_display = ("public_handle", "display_name", "kind", "is_committee")


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ("invited_by", "expires_at", "accepted_at")
    readonly_fields = ("token",)
