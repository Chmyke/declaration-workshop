"""Append-only models: rows can be created, never changed or removed through the ORM."""

from django.db import models


class ImmutableError(Exception):
    """Raised on any attempt to modify or delete a stored immutable row."""


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableError("Immutable rows cannot be updated.")

    def delete(self):
        raise ImmutableError("Immutable rows cannot be deleted.")


class ImmutableModel(models.Model):
    """Abstract base: `save()` only inserts; `delete()` and bulk edits are refused."""

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableError(f"{type(self).__name__} is immutable once saved.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableError(f"{type(self).__name__} cannot be deleted.")
