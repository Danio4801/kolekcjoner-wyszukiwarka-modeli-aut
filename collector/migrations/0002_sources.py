from django.db import migrations


def add_sources(apps, schema_editor):
    Manufacturer = apps.get_model("collector", "Manufacturer")
    Store = apps.get_model("collector", "Store")
    Source = apps.get_model("collector", "Source")
    hw, _ = Manufacturer.objects.get_or_create(slug="hot-wheels", defaults={"name": "Hot Wheels"})
    bb, _ = Manufacturer.objects.get_or_create(slug="bburago", defaults={"name": "Bburago"})
    smyk, _ = Store.objects.get_or_create(slug="smyk", defaults={"name": "Smyk", "url": "https://www.smyk.com"})
    Source.objects.get_or_create(
        store=smyk, manufacturer=hw,
        defaults={
            "url": "https://www.smyk.com/pl/pl/marka/hot-wheels/wszystkie-produkty.html",
        },
    )
    Source.objects.get_or_create(
        store=smyk, manufacturer=bb,
        defaults={
            "url": "https://www.smyk.com/pl/pl/marka/bburago.html",
        },
    )



class Migration(migrations.Migration):
    dependencies = [("collector", "0001_initial")]
    operations = [migrations.RunPython(add_sources, migrations.RunPython.noop)]
