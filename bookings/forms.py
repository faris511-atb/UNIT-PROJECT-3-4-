import re

from django import forms
from django.utils.translation import gettext_lazy as _


def clean_saudi_phone(value: str) -> str:
    """"05X XXX XXXX" / "+9665XXXXXXXX" -> "05XXXXXXXX" """
    phone = re.sub(r"[\s-]", "", value)
    if phone.startswith("+966"):
        phone = "0" + phone[4:]
    elif phone.startswith("966"):
        phone = "0" + phone[3:]
    elif phone.startswith("5"):
        phone = "0" + phone
    if not re.fullmatch(r"05\d{8}", phone):
        raise forms.ValidationError(_("Enter a Saudi mobile number, e.g. 05X XXX XXXX."))
    return phone


class CustomerForm(forms.Form):
    """Step 3: who is the booking for (the e-ticket is shown on the site and kept in My Bookings)."""

    full_name = forms.CharField(max_length=150, label=_("Full name"), widget=forms.TextInput(attrs={"placeholder": _("e.g. Mohammed Alhaj"), "autocomplete": "name"}))
    phone = forms.CharField(max_length=20, label=_("Mobile number"), widget=forms.TextInput(attrs={"placeholder": _("05X XXX XXXX"), "inputmode": "tel", "autocomplete": "tel"}))
    email = forms.EmailField(label=_("Email"), widget=forms.EmailInput(attrs={"placeholder": _("name@example.com"), "autocomplete": "email"}))

    def clean_full_name(self) -> str:
        name = " ".join(self.cleaned_data["full_name"].split())
        if len(name) < 3 or any(char.isdigit() for char in name):
            raise forms.ValidationError(_("Enter your full name (letters only)."))
        return name

    def clean_phone(self) -> str:
        return clean_saudi_phone(self.cleaned_data["phone"])


class FindBookingForm(forms.Form):
    """My Bookings: find a booking made on another device (booking code + the same mobile number)."""

    code = forms.CharField(max_length=12, label=_("Booking code"), widget=forms.TextInput(attrs={"placeholder": _("e.g. CC7F3A91C2")}))
    phone = forms.CharField(max_length=20, label=_("Mobile number"), widget=forms.TextInput(attrs={"placeholder": _("05X XXX XXXX"), "inputmode": "tel"}))

    def clean_code(self) -> str:
        return self.cleaned_data["code"].strip().upper()

    def clean_phone(self) -> str:
        return clean_saudi_phone(self.cleaned_data["phone"])


class TicketCheckForm(forms.Form):
    """Door staff: type the ticket code printed under the QR code, or paste the scanned link."""

    code = forms.CharField(max_length=300, label=_("Ticket code or scanned link"), widget=forms.TextInput(attrs={
        "placeholder": "e.g. TK7F3A91C2E4", "autocomplete": "off", "autofocus": True}))
