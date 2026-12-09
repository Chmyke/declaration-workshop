from django.db import models


class ModuleSwitch(models.Model):
    """On/off switch for a workshop module. A module absent from this table is off."""

    name = models.CharField(max_length=50, unique=True)
    enabled = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.name} ({'on' if self.enabled else 'off'})"
