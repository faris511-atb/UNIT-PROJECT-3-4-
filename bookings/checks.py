"""`python manage.py check` (and runserver) warns about payment settings that are unsafe or inconsistent."""

from django.conf import settings
from django.core.checks import Error, Tags, Warning, register


def _mode(key: str) -> str:
    if key.startswith(("pk_test_", "sk_test_")):
        return "test"
    if key.startswith(("pk_live_", "sk_live_")):
        return "live"
    return "unknown"


@register(Tags.security)
def payment_settings(app_configs, **kwargs):
    problems = []
    public, secret = settings.MOYASAR_PUBLISHABLE_KEY, settings.MOYASAR_SECRET_KEY
    if settings.EMAIL_LOG_TO_CONSOLE:
        problems.append(Warning("The emails (e-tickets) are printed in the terminal, not sent.",
                                hint="Put SMTP_USER (the Gmail address) and SMTP_PASSWORD (a Google App Password) in "
                                "the .env file, and OTP_LOG_TO_CONSOLE=False. On Railway (SMTP is blocked there): "
                                "MAILJET_API_KEY and MAILJET_SECRET_KEY.", id="bookings.W004"))
    if not (public and secret):
        problems.append(Warning("Moyasar keys are not set: online payment is turned off.",
                                hint="Put MOYASAR_PUBLISHABLE_KEY and MOYASAR_SECRET_KEY in .env.", id="bookings.W001"))
        return problems
    for name, key in (("MOYASAR_PUBLISHABLE_KEY", public), ("MOYASAR_SECRET_KEY", secret)):
        if not key.isascii() or " " in key:
            problems.append(Error(f"{name} has hidden or strange characters (e.g. •): it was copied while masked.",
                                  hint="In the Moyasar dashboard copy the whole key (or make a new one) and paste it again.",
                                  id="bookings.E004"))
    if public.startswith("sk_"):
        problems.append(Error("MOYASAR_PUBLISHABLE_KEY holds a SECRET key: it would be shown in the browser.",
                              hint="Use the pk_... key there and keep the sk_... key in MOYASAR_SECRET_KEY.",
                              id="bookings.E001"))
    if _mode(public) != _mode(secret):
        problems.append(Error(f"The Moyasar keys don't match: publishable is {_mode(public)}, secret is {_mode(secret)}.",
                              hint="Use both test keys (development) or both live keys (production).", id="bookings.E002"))
    if _mode(public) == "live" and settings.DEBUG:
        problems.append(Warning("Live Moyasar keys are used with DEBUG=True: real cards will be charged.",
                                hint="Use pk_test_/sk_test_ keys while developing.", id="bookings.W002"))
    if _mode(public) == "live" and not settings.SITE_URL.startswith("https://"):
        problems.append(Error("Live payments need SITE_URL to start with https://.", id="bookings.E003"))
    if not settings.MOYASAR_WEBHOOK_SECRET:
        problems.append(Warning("MOYASAR_WEBHOOK_SECRET is empty: Moyasar webhooks are refused.",
                                hint="Webhooks confirm a payment even if the customer closes the page during 3-D "
                                     "Secure. Set a long random secret here and in the Moyasar dashboard.",
                                id="bookings.W003"))
    return problems
