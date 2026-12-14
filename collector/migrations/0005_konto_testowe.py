from django.contrib.auth.hashers import make_password
from django.db import migrations


def dodaj_konto_testowe(apps, schema_editor):
    User = apps.get_model("auth", "User")
    Preference = apps.get_model("collector", "Preference")
    Manufacturer = apps.get_model("collector", "Manufacturer")
    Store = apps.get_model("collector", "Store")
    if User.objects.filter(username__iexact="admin").exists():
        return
    uzytkownik = User.objects.create(
        username="admin", email="admin@example.com", password=make_password("Admin123!")
    )
    ustawienia = Preference.objects.create(user=uzytkownik, keywords="porsche, ferrari")
    ustawienia.manufacturers.set(Manufacturer.objects.all())
    ustawienia.stores.set(Store.objects.all())


class Migration(migrations.Migration):
    dependencies = [("collector", "0004_krajen_source")]
    operations = [migrations.RunPython(dodaj_konto_testowe, migrations.RunPython.noop)]
