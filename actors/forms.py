from django import forms

from django.utils.translation import gettext_lazy as _


class ActorSearchForm(forms.Form):
    """The search on All Actors (sent with GET)."""

    q = forms.CharField(required=False, max_length=120, label=_("Name"),
                        widget=forms.TextInput(attrs={"placeholder": _("Search by name, e.g. tom")}))
