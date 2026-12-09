"""Append-only models: rows can be created, never changed or removed through the ORM."""

from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.db.models.signals import class_prepared, pre_delete
from django.dispatch import receiver


class ImmutableError(Exception):
    """Raised on any attempt to modify or delete a stored immutable row."""


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableError("Immutable rows cannot be updated.")

    def delete(self):
        raise ImmutableError("Immutable rows cannot be deleted.")

    def bulk_create(
        self,
        objs,
        batch_size=None,
        *,
        ignore_conflicts=False,
        update_conflicts=False,
        update_fields=None,
        unique_fields=None,
    ):
        # Keyword-only: positional upsert arguments cannot slip past the guard.
        if ignore_conflicts or update_conflicts or update_fields or unique_fields:
            raise ImmutableError("Immutable rows cannot be created with conflict handling.")
        return super().bulk_create(objs, batch_size)


class ImmutableModel(models.Model):
    """Abstract base: `save()` only inserts; `delete()` and bulk edits are refused."""

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        abstract = True
        # Route internal ORM access through the guarded manager too.
        base_manager_name = "objects"

    def save(self, *args, force_update=False, update_fields=None, **kwargs):
        if not self._state.adding or force_update or update_fields is not None:
            raise ImmutableError(f"{type(self).__name__} is immutable once saved.")
        # Always insert: a colliding primary key raises IntegrityError, never overwrites.
        kwargs["force_insert"] = True
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableError(f"{type(self).__name__} cannot be deleted.")


@receiver(pre_delete)
def refuse_cascade_delete(sender, **kwargs):
    """Cascades bypass delete(); this also disables Django's fast-delete path."""
    if issubclass(sender, ImmutableModel):
        raise ImmutableError(f"{sender.__name__} cannot be deleted.")


@receiver(class_prepared)
def require_guarded_base_manager(sender, **kwargs):
    """A subclass Meta that forgets to inherit ImmutableModel.Meta would unguard _base_manager."""
    if (
        issubclass(sender, ImmutableModel)
        and not sender._meta.abstract
        and sender._meta.base_manager_name != "objects"
    ):
        raise ImproperlyConfigured(
            f"{sender.__name__}.Meta must inherit ImmutableModel.Meta (base_manager_name)."
        )
