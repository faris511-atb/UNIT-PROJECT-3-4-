"""Demo accounts for trying the roles:  python manage.py create_demo_users

  admin      superuser: everything, the dashboard is the home page, the Permissions page, the Admin panel
  editor     employee in Editors: view / add / edit / delete movies and actors (nothing else)
  moderator  employee in Moderators: the Moderate reviews page, delete reviews (no editing)
  door       employee in Ticket checkers: the ticket scanner at the hall entrance, nothing else
  customer   a normal account: book, review, favorites, bookmarks
  branch-... one account per branch (e.g. branch-riyadh-park): sees only its branch's sales and bookings, adds halls
             (run seed_movies / seed_cinemas first so the branches exist)

The passwords come from .env, never from the code (they are secrets like the other keys):
  DEMO_USERS_PASSWORD   the password of every demo account
  DEMO_ADMIN_PASSWORD   optional: a different (stronger) password for admin
--password overrides DEMO_USERS_PASSWORD for one run.
"""

import os


from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import get_profile
from accounts.roles import setup_roles

DEMO = [
    # username, first, last, staff, superuser, group
    ("admin", "Fahad", "Admin", True, True, None),
    ("editor", "Nora", "Editor", True, False, "Editors"),
    ("moderator", "Khalid", "Moderator", True, False, "Moderators"),
    ("door", "Majed", "Door", False, False, "Ticket checkers"),
    ("customer", "Sara", "Customer", False, False, None),
]


class Command(BaseCommand):
    help = "Make the demo accounts: admin, editor, moderator, door and customer."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="", help="Instead of DEMO_USERS_PASSWORD from .env (this run only).")
        parser.add_argument("--email-domain", default="example.com",
                            help="The demo emails are <username>@<domain>. Use your own address later from the profile page.")

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"] or os.environ.get("DEMO_USERS_PASSWORD", "").strip()
        admin_password = os.environ.get("DEMO_ADMIN_PASSWORD", "").strip() or password
        if not password:
            raise CommandError("Set DEMO_USERS_PASSWORD in .env (and DEMO_ADMIN_PASSWORD for admin, optional), "
                               "or give --password.")
        for value in {password, admin_password}:
            try:
                validate_password(value)
            except ValidationError as error:
                raise CommandError("Demo password too weak: " + " ".join(error.messages)) from error
        setup_roles()
        User = get_user_model()
        for username, first, last, staff, superuser, group in DEMO:
            user, created = User.objects.get_or_create(username=username, defaults={
                "first_name": first, "last_name": last, "email": f"{username}@{options['email_domain']}"})
            user.is_staff, user.is_superuser = staff, superuser
            user.set_password(admin_password if username == "admin" else password)
            user.save()
            get_profile(user)
            if group:
                user.groups.add(Group.objects.get(name=group))
            self.stdout.write(f"{'Created' if created else 'Updated'} {username}")
        self.branch_accounts(User, password, options["email_domain"])
        self.stdout.write(self.style.SUCCESS("Done. The passwords are the ones in .env (DEMO_USERS_PASSWORD / "
                                             "DEMO_ADMIN_PASSWORD); they are never printed."))

    def branch_accounts(self, User, password, domain):
        """One login per branch: branch-<area>, e.g. branch-u-walk."""
        from django.utils.text import slugify
        from bookings.models import Cinema
        from branches.models import BranchStaff
        for cinema in Cinema.objects.all():
            username = f"branch-{slugify(cinema.area) or cinema.id}"
            user, created = User.objects.get_or_create(username=username, defaults={
                "first_name": cinema.area, "last_name": "Branch", "email": f"{username}@{domain}"})
            user.is_staff = user.is_superuser = False
            user.set_password(password)
            user.save()
            get_profile(user)
            BranchStaff.objects.update_or_create(user=user, defaults={"cinema": cinema})
            self.stdout.write(f"{'Created' if created else 'Updated'} {username} ({cinema.name})")
