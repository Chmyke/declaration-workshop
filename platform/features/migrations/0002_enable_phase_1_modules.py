from django.db import migrations

PHASE_1_MODULES = ["declaration", "amendments", "debate", "committee", "archive"]


def enable_phase_1_modules(apps, schema_editor):
    ModuleSwitch = apps.get_model("features", "ModuleSwitch")
    for name in PHASE_1_MODULES:
        ModuleSwitch.objects.update_or_create(name=name, defaults={"enabled": True})


class Migration(migrations.Migration):
    dependencies = [
        ("features", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(enable_phase_1_modules, migrations.RunPython.noop),
    ]
