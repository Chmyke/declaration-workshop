from django.db import migrations

GENESIS_HASH = "0" * 64


def create_head(apps, schema_editor):
    """Point the head at the current last entry (genesis on an empty journal)."""
    JournalEntry = apps.get_model("journal", "JournalEntry")
    JournalHead = apps.get_model("journal", "JournalHead")
    last = JournalEntry.objects.order_by("-seq").first()
    JournalHead.objects.get_or_create(
        pk=1,
        defaults={
            "last_seq": last.seq if last else 0,
            "last_hash": last.hash if last else GENESIS_HASH,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("journal", "0002_journalhead_alter_journalentry_options"),
    ]

    operations = [
        migrations.RunPython(create_head, migrations.RunPython.noop),
    ]
