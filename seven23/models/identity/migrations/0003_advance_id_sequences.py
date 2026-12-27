"""Move PostgreSQL id sequences past the ids that are already used.

A database that was once copied row by row keeps its old sequences. New rows
then take low ids and fail as soon as one is in use. The upgrade itself stopped
there: Django adds content types and permissions right after the migrations.

Sequences only move forward, so an id is never handed out twice.
"""

from django.db import migrations


# A column reaches its sequence through its default (``nextval``) or by being an
# identity column. Ownership is not used: a copied database may have lost it.
_COLUMN_SEQUENCES = """
    SELECT sequence.relname, owner.relname, attribute.attname
    FROM pg_attrdef column_default
    JOIN pg_depend dependency
        ON dependency.classid = 'pg_attrdef'::regclass
        AND dependency.objid = column_default.oid
        AND dependency.refclassid = 'pg_class'::regclass
    JOIN pg_class sequence
        ON sequence.oid = dependency.refobjid AND sequence.relkind = 'S'
    JOIN pg_class owner ON owner.oid = column_default.adrelid
    JOIN pg_attribute attribute
        ON attribute.attrelid = owner.oid AND attribute.attnum = column_default.adnum
    WHERE owner.relnamespace = current_schema()::regnamespace
    UNION
    SELECT sequence.relname, owner.relname, attribute.attname
    FROM pg_depend dependency
    JOIN pg_class sequence
        ON sequence.oid = dependency.objid AND sequence.relkind = 'S'
    JOIN pg_class owner ON owner.oid = dependency.refobjid
    JOIN pg_attribute attribute
        ON attribute.attrelid = owner.oid AND attribute.attnum = dependency.refobjsubid
    WHERE dependency.classid = 'pg_class'::regclass
        AND dependency.refclassid = 'pg_class'::regclass
        AND dependency.deptype = 'i'
        AND owner.relnamespace = current_schema()::regnamespace
"""


def advance_id_sequences(apps, schema_editor):
    """Raise every sequence that is behind its column."""
    connection = schema_editor.connection
    if connection.vendor != 'postgresql':
        return
    quote = schema_editor.quote_name
    with connection.cursor() as cursor:
        cursor.execute(_COLUMN_SEQUENCES)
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
        migrations.RunPython(advance_id_sequences, migrations.RunPython.noop),
    ]
