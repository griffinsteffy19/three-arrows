from django.db import migrations


def add(apps, schema_editor):
    for key in ("trades", "companies"):
        apps.get_model("trades", "Monitor").objects.get_or_create(key=key)


class Migration(migrations.Migration):
    dependencies = [("trades", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
