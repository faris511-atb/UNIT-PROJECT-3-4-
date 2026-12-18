from django.core.management.base import BaseCommand

from accounts.roles import setup_roles


class Command(BaseCommand):
    help = "Make the Editors, Moderators and Ticket checkers groups with their permissions (also runs after every migrate)."

    def handle(self, *args, **options):
        setup_roles(self.stdout)
        self.stdout.write(self.style.SUCCESS("Groups are ready. Add users to them from the Admin panel."))
