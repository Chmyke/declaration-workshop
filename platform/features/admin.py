from django.contrib import admin

from .models import ModuleSwitch


@admin.register(ModuleSwitch)
class ModuleSwitchAdmin(admin.ModelAdmin):
    list_display = ("name", "enabled")
    list_editable = ("enabled",)
