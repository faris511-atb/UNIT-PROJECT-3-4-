"""The two groups of the site and their permissions (Django makes view / add / change / delete for every model).

- Editors:    the movies (with their gallery) and the actors: view, add, change and delete. Nothing else.
- Moderators: delete reviews (and see them on the Moderate reviews page). They can't edit a review.
- Ticket checkers: the door staff. Only the ticket scanner and the Check tickets page (bookings.check_in_ticket).
- Superusers (python manage.py createsuperuser) have every permission and use the Admin panel.

Put a user in a group from the Admin panel: Users -> the user -> Groups.
"""

from django.contrib.auth.models import Group, Permission

ROLES = {
    "Editors": {
        "movies": {"movie": "vacd", "movieimage": "vacd"},        # the gallery images are part of the movie
        "actors": {"actor": "vacd"},
    },
    "Moderators": {
        "movies": {"review": "vd"},                               # view: the Moderate reviews page; no "c": no editing
    },
    "Ticket checkers": {
        "bookings": {"ticket": "k"},
    },
}
ACTIONS = {"v": "view", "a": "add", "c": "change", "d": "delete", "k": "check_in"}   # k: check_in_ticket


def setup_roles(stdout=None) -> dict:
    """Make the groups (get_or_create) and give them exactly their permissions. Safe to run many times."""
    result = {}
    for group_name, apps in ROLES.items():
        group, created = Group.objects.get_or_create(name=group_name)
        perms = []
        for app_label, models in apps.items():
            for model, letters in models.items():
                codenames = [f"{ACTIONS[letter]}_{model}" for letter in letters]
                perms += list(Permission.objects.filter(content_type__app_label=app_label, codename__in=codenames))
        group.permissions.set(perms)
        result[group_name] = (created, len(perms))
        if stdout:
            stdout.write(f"{'Created' if created else 'Updated'} {group_name}: {len(perms)} permissions")
    return result


def setup_roles_after_migrate(sender, **kwargs):
    setup_roles()


# ---------------------------------------------------------------- door staff: the scanner and nothing else
SCANNER_PERMISSIONS = {"bookings.check_in_ticket", "bookings.view_ticket"}


def is_scanner_only(user) -> bool:
    """True for door staff (Ticket checkers) who can check tickets and do nothing else. They only see the scanner:
    accounts/middleware.py sends every other page back to it, and the navigation shows only the scanner."""
    if not user.is_authenticated or user.is_superuser:
        return False
    permissions = user.get_all_permissions()             # cached on the user for this request
    return "bookings.check_in_ticket" in permissions and permissions <= SCANNER_PERMISSIONS
