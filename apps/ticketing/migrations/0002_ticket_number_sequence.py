from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("ticketing", "0001_initial")]
    operations = [
        migrations.RunSQL(
            sql="CREATE SEQUENCE IF NOT EXISTS ticket_number_seq START 100000;",
            reverse_sql="DROP SEQUENCE IF EXISTS ticket_number_seq;",
        )
    ]
