"""Let go of the tables left by the v1 password and token login stack.

django-allauth, dj-rest-auth and DRF authtoken are no longer installed, so
Django does not know that their rows point at a user and cannot clean them up.

On PostgreSQL the tables stay, so the v1 image can still start on this database
if the upgrade has to be rolled back. Their foreign keys become ``ON DELETE
CASCADE``: without that, deleting a user would fail. A later release can drop
the tables. Other databases cannot change a foreign key in place, so there the
tables are dropped and a rollback needs a backup.
"""

from django.db import migrations


# Children first, so each table can be dropped without CASCADE.
_LEGACY_TABLES = (
    'socialaccount_socialtoken',
    'socialaccount_socialapp_sites',
    'account_emailconfirmation',
    'account_emailaddress',
    'socialaccount_socialaccount',
    'socialaccount_socialapp',
    'authtoken_token',
)


def _cascade_foreign_keys(schema_editor, tables):
    quote = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        for table in tables:
            cursor.execute(
                'SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint '
                "WHERE contype = 'f' AND confdeltype = 'a' AND conrelid = %s::regclass",
                [quote(table)],
            )
            for name, definition in cursor.fetchall():
                rule, deferrable, timing = definition.partition(' DEFERRABLE')
                cursor.execute(
                    f'ALTER TABLE {quote(table)} DROP CONSTRAINT {quote(name)}, '
                    f'ADD CONSTRAINT {quote(name)} {rule} ON DELETE CASCADE{deferrable}{timing}'
                )


def release_legacy_auth_tables(apps, schema_editor):
    """Keep the v1 auth tables on PostgreSQL, drop them elsewhere."""
    connection = schema_editor.connection
    existing = set(connection.introspection.table_names())
    tables = [name for name in _LEGACY_TABLES if name in existing]
    if connection.vendor == 'postgresql':
        _cascade_foreign_keys(schema_editor, tables)
        return
    with connection.cursor() as cursor:
        for name in tables:
            cursor.execute(f'DROP TABLE {schema_editor.quote_name(name)}')


class Migration(migrations.Migration):

    dependencies = [
        ('identity', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(release_legacy_auth_tables, migrations.RunPython.noop),
    ]
