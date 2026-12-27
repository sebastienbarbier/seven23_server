"""Move PostgreSQL id sequences past the ids that are already used.

A database that was once copied row by row keeps its old sequences. New rows
then take low ids and fail as soon as one is in use. The upgrade itself stopped
there: Django adds content types and permissions right after the migrations.

Sequences only move forward, so an id is never handed out twice.
"""

from django.db import migrations


_OWNED_SEQUENCES = """
    SELECT sequence.relname, owner.relname, attribute.attname
    FROM pg_class sequence
    JOIN pg_depend dependency
        ON dependency.objid = sequence.oid
        AND dependency.classid = 'pg_class'::regclass
        AND dependency.refclassid = 'pg_class'::regclass
        AND dependency.deptype IN ('a', 'i')
    JOIN pg_class owner ON owner.oid = dependency.refobjid
    JOIN pg_attribute attribute
        ON attribute.attrelid = owner.oid
        AND attribute.attnum = dependency.refobjsubid
    WHERE sequence.relkind = 'S'
        AND sequence.relnamespace = current_schema()::regnamespace
"""


def repair_id_sequences(apps, schema_editor):
    """Raise every sequence that is behind its column."""
    connection = schema_editor.connection
    if connection.vendor != 'postgresql':
        return
    quote = schema_editor.quote_name
    with connection.cursor() as cursor:
        cursor.execute(_OWNED_SEQUENCES)
        for sequence, table, column in cursor.fetchall():
            cursor.execute(f'SELECT MAX({quote(column)}) FROM {quote(table)}')
            highest = cursor.fetchone()[0]
            cursor.execute(f'SELECT last_value, is_called FROM {quote(sequence)}')
            last_value, is_called = cursor.fetchone()
            last_used = last_value if is_called else last_value - 1
            if highest is not None and highest > last_used:
                cursor.execute('SELECT setval(%s::regclass, %s)', [quote(sequence), highest])


class Migration(migrations.Migration):

    dependencies = [
        ('identity', '0002_release_legacy_auth_tables'),
    ]

    operations = [
        migrations.RunPython(repair_id_sequences, migrations.RunPython.noop),
    ]
