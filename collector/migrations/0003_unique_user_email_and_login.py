from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("collector", "0002_sources"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunSQL(
            "CREATE UNIQUE INDEX collector_user_email_ci "
            "ON auth_user (LOWER(email)) WHERE email <> '';",
            "DROP INDEX collector_user_email_ci;",
        ),
        migrations.RunSQL(
            "CREATE UNIQUE INDEX collector_user_username_ci ON auth_user (LOWER(username));",
            "DROP INDEX collector_user_username_ci;",
        ),
    ]
