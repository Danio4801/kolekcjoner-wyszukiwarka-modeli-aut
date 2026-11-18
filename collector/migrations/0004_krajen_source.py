from django.db import migrations


def add_krajen(apps, schema_editor):
    db = schema_editor.connection.alias
    Manufacturer = apps.get_model("collector", "Manufacturer")
    Store = apps.get_model("collector", "Store")
    Source = apps.get_model("collector", "Source")

    sklep, _ = Store.objects.using(db).get_or_create(
        slug="krajen", defaults={"name": "Krajen", "url": "https://krajen.pl"},
    )
    producent = Manufacturer.objects.using(db).get(slug="hot-wheels")
    Source.objects.using(db).get_or_create(
        store=sklep,
        manufacturer=producent,
        defaults={"url": "https://krajen.pl/kategoria-produktu/hot-wheels/"},
    )


class Migration(migrations.Migration):
    dependencies = [("collector", "0003_unique_user_email_and_login")]
    operations = [migrations.RunPython(add_krajen, migrations.RunPython.noop)]
