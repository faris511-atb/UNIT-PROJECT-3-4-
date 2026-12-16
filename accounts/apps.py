from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "Accounts and profiles"

    def ready(self):
        from accounts import signals  # noqa: F401  (create a Profile for every new User)
