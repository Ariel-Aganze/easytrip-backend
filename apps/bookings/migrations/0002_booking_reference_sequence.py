from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("bookings", "0001_initial")]
    operations = [
        migrations.RunSQL(
            sql="CREATE SEQUENCE IF NOT EXISTS booking_ref_seq START 1000;",
            reverse_sql="DROP SEQUENCE IF EXISTS booking_ref_seq;",
        )
    ]
