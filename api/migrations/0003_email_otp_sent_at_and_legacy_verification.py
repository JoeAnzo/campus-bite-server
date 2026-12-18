from django.conf import settings
from django.db import migrations, models
import django.utils.timezone


def grandfather_existing_users(apps, schema_editor):
    EmailAddress = apps.get_model("account", "EmailAddress")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    database = schema_editor.connection.alias

    addresses = EmailAddress.objects.using(database)
    users = User.objects.using(database).filter(is_active=True).order_by("pk")
    for user in users.iterator():
        for address in addresses.filter(user_id=user.pk).order_by("pk").iterator():
            if address.verified:
                continue
            duplicate_verified_address = addresses.filter(
                email__iexact=address.email,
                verified=True,
            ).exclude(pk=address.pk).exists()
            if not duplicate_verified_address:
                address.verified = True
                address.save(update_fields=["verified"])

        if not user.email or addresses.filter(
            user_id=user.pk,
            email__iexact=user.email,
        ).exists():
            continue
        if addresses.filter(email__iexact=user.email, verified=True).exists():
            continue
        addresses.create(
            user_id=user.pk,
            email=user.email,
            primary=not addresses.filter(user_id=user.pk, primary=True).exists(),
            verified=True,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("account", "0009_emailaddress_unique_primary_email"),
        ("api", "0002_profile_email_otp"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="emailotp",
            name="sent_at",
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.RunPython(
            grandfather_existing_users,
            migrations.RunPython.noop,
        ),
    ]
