from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Manufacturer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, unique=True, verbose_name="nazwa")),
                ("slug", models.SlugField(unique=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Store",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, unique=True, verbose_name="nazwa")),
                ("slug", models.SlugField(unique=True)),
                ("url", models.URLField()),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Source",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("url", models.URLField(max_length=500)),
                ("enabled", models.BooleanField(default=True)),
                ("note", models.CharField(blank=True, max_length=250)),
                ("last_success", models.DateTimeField(blank=True, null=True)),
                ("manufacturer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="collector.manufacturer")),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="collector.store")),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("store", "manufacturer"), name="one_source_per_store_manufacturer")]},
        ),
        migrations.CreateModel(
            name="Product",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("external_id", models.CharField(max_length=300)),
                ("name", models.CharField(max_length=500)),
                ("search_name", models.CharField(editable=False, max_length=500)),
                ("price", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ("url", models.URLField(max_length=1000)),
                ("image_url", models.URLField(blank=True, max_length=1000)),
                ("first_seen", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("last_seen", models.DateTimeField(default=django.utils.timezone.now)),
                ("in_catalog", models.BooleanField(default=True)),
                ("is_baseline", models.BooleanField(default=False)),
                ("source", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="products", to="collector.source")),
            ],
            options={
                "ordering": ["-first_seen", "name", "pk"],
                "constraints": [models.UniqueConstraint(fields=("source", "external_id"), name="unique_store_product")],
            },
        ),
        migrations.CreateModel(
            name="Preference",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("keywords", models.CharField(blank=True, max_length=500)),
                ("email_enabled", models.BooleanField(default=False)),
                ("last_visit", models.DateTimeField(blank=True, null=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
                ("manufacturers", models.ManyToManyField(blank=True, to="collector.manufacturer")),
                ("stores", models.ManyToManyField(blank=True, to="collector.store")),
            ],
        ),
        migrations.CreateModel(
            name="Scan",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("started_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("success", models.BooleanField(default=False)),
                ("product_count", models.PositiveIntegerField(default=0)),
                ("new_count", models.PositiveIntegerField(default=0)),
                ("error", models.TextField(blank=True)),
                ("source", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="collector.source")),
            ],
            options={"ordering": ["-started_at"]},
        ),
        migrations.CreateModel(
            name="Notification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("rendered_at", models.DateTimeField(blank=True, null=True)),
                ("subject", models.CharField(max_length=250)),
                ("body", models.TextField()),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="collector.product")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
                "constraints": [models.UniqueConstraint(fields=("user", "product"), name="one_notification_per_user_product")],
            },
        ),
    ]
