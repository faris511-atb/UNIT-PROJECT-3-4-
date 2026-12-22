"""Make the site's first admin on the server, from the server's variables (no terminal needed).

    DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_PASSWORD

It runs on every start (railway.json) and does nothing if the variables are empty or the user already exists,
so it never changes an existing password.
"""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the superuser from the DJANGO_SUPERUSER_* variables if it does not exist yet"

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
        if not (username and password):
            self.stdout.write("No DJANGO_SUPERUSER_USERNAME / DJANGO_SUPERUSER_PASSWORD: no admin made.")
            return
        User = get_user_model()
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"The admin {username} already exists.")
            return
        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"The admin {username} was created."))
