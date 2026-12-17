"""A small client for Moyasar's REST API (https://docs.moyasar.com).

Only the server talks to the API, with the SECRET key (HTTP basic auth: the key is the username, the password is
empty). The browser only ever gets the PUBLISHABLE key, which can create a payment but can't read or refund one.
"""

import logging
import re

import requests
from django.conf import settings
from django.utils import translation

logger = logging.getLogger("bookings.payments")

PAYMENT_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")      # Moyasar ids are UUIDs


class MoyasarError(Exception):
    """The API could not be reached, or answered with an error."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def is_configured() -> bool:
    return bool(settings.MOYASAR_PUBLISHABLE_KEY and settings.MOYASAR_SECRET_KEY)


def is_live() -> bool:
    return settings.MOYASAR_PUBLISHABLE_KEY.startswith("pk_live_")


def valid_payment_id(payment_id: str) -> bool:
    return bool(payment_id) and bool(PAYMENT_ID.match(payment_id))


def _request(method: str, path: str, **kwargs) -> dict:
    if not settings.MOYASAR_SECRET_KEY:
        raise MoyasarError("MOYASAR_SECRET_KEY is not set")
    if not settings.MOYASAR_SECRET_KEY.isascii():
        raise MoyasarError("MOYASAR_SECRET_KEY has hidden characters (e.g. •): it was copied while masked")
    url = f"{settings.MOYASAR_API_URL}{path}"
    try:
        response = requests.request(method, url, auth=(settings.MOYASAR_SECRET_KEY, ""),
                                    timeout=settings.MOYASAR_TIMEOUT, **kwargs)
    except requests.RequestException as error:
        raise MoyasarError(f"Moyasar could not be reached: {error.__class__.__name__}") from error
    if response.status_code >= 400:
        try:
            body = response.json()
            detail = body.get("message") or body.get("type") or response.text[:200]
        except ValueError:
            detail = response.text[:200]
        raise MoyasarError(f"Moyasar answered {response.status_code}: {detail}", response.status_code)
    try:
        return response.json()
    except ValueError as error:
        raise MoyasarError("Moyasar answered with something that is not JSON") from error


def fetch_payment(payment_id: str) -> dict:
    """The payment as Moyasar has it. This is the only source of truth for the status and the amount."""
    if not valid_payment_id(payment_id):
        raise MoyasarError("Not a Moyasar payment id")
    return _request("GET", f"/payments/{payment_id}")


def refund_payment(payment_id: str, amount: int | None = None) -> dict:
    """Give the money back (all of it, or `amount` halalas)."""
    if not valid_payment_id(payment_id):
        raise MoyasarError("Not a Moyasar payment id")
    data = {"amount": amount} if amount else None
    return _request("POST", f"/payments/{payment_id}/refund", json=data)


def form_config(booking, callback_url: str) -> dict:
    """What payment.js passes to Moyasar.init(). Only public values: never the secret key."""
    config = {
        "amount": booking.amount_halalas,
        "currency": settings.CURRENCY,
        "description": f"ClassicCinema booking {booking.code}",
        "publishable_api_key": settings.MOYASAR_PUBLISHABLE_KEY,
        "callback_url": callback_url,
        "methods": settings.MOYASAR_METHODS,
        "supported_networks": settings.MOYASAR_SUPPORTED_NETWORKS,
        # Searchable in the Moyasar dashboard, and checked when the payment comes back
        "metadata": {"booking_code": booking.code},
        "fixed_width": False,
        "language": "ar" if translation.get_language() == "ar" else "en",   # Moyasar's form in the site's language
    }
    if "applepay" in settings.MOYASAR_METHODS:
        config["apple_pay"] = {"country": "SA", "label": "ClassicCinema",
                               "validate_merchant_url": "https://api.moyasar.com/v1/applepay/initiate"}
    return config
