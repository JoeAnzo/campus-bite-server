import os
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Creates a superuser non-interactively if it does not already exist"

    def handle(self, *args, **options):
        User = get_user_model()
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME")

        if not email or not password:
            self.stdout.write("Superuser env vars not set; skipping.")
            return

        resolved_username = username or email.split("@")[0]
        lookup = {User.USERNAME_FIELD: email} if User.USERNAME_FIELD == "email" else {
            User.USERNAME_FIELD: resolved_username
        }

        if User.objects.filter(**lookup).exists():
            self.stdout.write(f"Superuser ({email}) already exists; skipping.")
            return

        fields = {"email": email, "password": password}
        if "username" in [f.name for f in User._meta.fields]:
            fields["username"] = resolved_username

        User.objects.create_superuser(**fields)
        self.stdout.write(self.style.SUCCESS(f"Superuser ({email}) created successfully."))
