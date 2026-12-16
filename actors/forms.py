from django import forms

from actors.models import Actor
from main.validators import check_image_size
from django.utils.translation import gettext_lazy as _


class ActorSearchForm(forms.Form):
    """The search on All Actors (sent with GET)."""

    q = forms.CharField(required=False, max_length=120, label=_("Name"),
                        widget=forms.TextInput(attrs={"placeholder": _("Search by name, e.g. tom")}))


class ActorForm(forms.ModelForm):
    class Meta:
        model = Actor
        fields = ["name", "bio", "avatar"]
        labels = {"name": "Name", "bio": "Bio", "avatar": "Avatar"}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": _("e.g. Tom Hanks")}),
            "bio": forms.Textarea(attrs={"rows": 5, "placeholder": _("A short biography")}),
            # FileInput (not ClearableFileInput): on Edit, no new file keeps the old avatar
            "avatar": forms.FileInput(attrs={"accept": "image/*"}),
        }

    def clean_name(self) -> str:
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 2:
            raise forms.ValidationError(_("The name must be at least 2 characters."))
        if any(char.isdigit() for char in name):
            raise forms.ValidationError(_("The name can't have numbers."))
        same = Actor.objects.filter(name__iexact=name)
        if self.instance.pk:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise forms.ValidationError(_("An actor with this name is already on the site."))
        return name

    def clean_bio(self) -> str:
        bio = self.cleaned_data["bio"].strip()
        if len(bio.split()) < 5:
            raise forms.ValidationError(_("Write at least 5 words about the actor."))
        return bio

    def clean_avatar(self):
        return check_image_size(self.cleaned_data.get("avatar"))
