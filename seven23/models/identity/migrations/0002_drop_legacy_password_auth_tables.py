"""Drop tables left by the v1 password and token login stack.

django-allauth, dj-rest-auth and DRF authtoken are no longer installed.
Existing databases may still have their tables. Fresh databases do not.
"""

from django.db import migrations


_LEGACY_TABLES = (
    'socialaccount_socialtoken',
    'socialaccount_socialapp_sites',
    'account_emailconfirmation',
    'account_emailaddress',
    'socialaccount_socialaccount',
    'socialaccount_socialapp',
    'authtoken_token',
)


def drop_legacy_auth_tables(apps, schema_editor):
    """Drop v1 auth tables when they are still present."""
    connection = schema_editor.connection
    existing = set(connection.introspection.table_names())
    with connection.cursor() as cursor:
        for name in _LEGACY_TABLES:
            if name in existing:
                cursor.execute(f'DROP TABLE {schema_editor.quote_name(name)}')


class Migration(migrations.Migration):

    dependencies = [
        ('identity', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(drop_legacy_auth_tables, migrations.RunPython.noop),
    ]
