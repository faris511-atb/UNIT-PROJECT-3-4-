from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "Accounts and profiles"

    def ready(self):
        from accounts import signals  # noqa: F401  (create a Profile for every new User)
        from accounts.roles import setup_roles_after_migrate
        # After "migrate", the groups Editors and Moderators are made (or updated) with their permissions
        post_migrate.connect(setup_roles_after_migrate, sender=self)
