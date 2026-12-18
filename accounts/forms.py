"""Sign up, log in and the profile forms."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import Group, Permission

from accounts.models import Profile
from bookings.forms import clean_saudi_phone
from main.validators import check_image_size
from django.utils.translation import gettext_lazy as _

User = get_user_model()


class RegisterForm(UserCreationForm):
    """Django's sign up form (username + password twice, with the password checks) + name and email."""

    first_name = forms.CharField(max_length=150, label=_("First name"))
    last_name = forms.CharField(max_length=150, label=_("Last name"))
    email = forms.EmailField(label=_("Email"))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "first_name", "last_name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placeholders = {"username": "e.g. sara_99", "first_name": "e.g. Sara", "last_name": "e.g. Alharbi",
                        "email": "name@example.com"}
        for name, text in placeholders.items():
            self.fields[name].widget.attrs["placeholder"] = text

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("An account with this email already exists."))
        return email

    def clean_first_name(self) -> str:
        return clean_person_name(self.cleaned_data["first_name"])

    def clean_last_name(self) -> str:
        return clean_person_name(self.cleaned_data["last_name"])


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs["placeholder"] = "Your username"
        self.fields["password"].widget.attrs["placeholder"] = "Your password"


class UserUpdateForm(forms.ModelForm):
    """Update Profile, part 1: the User model (name and email)."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        labels = {"first_name": "First name", "last_name": "Last name", "email": "Email"}

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if not email:
            raise forms.ValidationError(_("Enter your email."))
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_("Another account uses this email."))
        return email

    def clean_first_name(self) -> str:
        return clean_person_name(self.cleaned_data["first_name"])

    def clean_last_name(self) -> str:
        return clean_person_name(self.cleaned_data["last_name"])


class ProfileForm(forms.ModelForm):
    """Update Profile, part 2: the Profile model (photo, bio, mobile, favorite category)."""

    class Meta:
        model = Profile
        fields = ["avatar", "bio", "phone", "favorite_category"]
        labels = {"avatar": "Profile photo", "bio": "About you", "phone": "Mobile number",
                  "favorite_category": "Favorite category"}
        help_texts = {"phone": "Optional. Used to fill your booking details.", "bio": "Up to 500 characters."}
        widgets = {
            "avatar": forms.FileInput(attrs={"accept": "image/*"}),
            "bio": forms.Textarea(attrs={"rows": 4, "placeholder": _("The movies you love, your favorite seat...")}),
            "phone": forms.TextInput(attrs={"placeholder": _("05X XXX XXXX"), "inputmode": "tel"}),
        }

    def clean_avatar(self):
        return check_image_size(self.cleaned_data.get("avatar"))

    def clean_phone(self) -> str:
        phone = self.cleaned_data.get("phone", "").strip()
        return clean_saudi_phone(phone) if phone else ""


def clean_person_name(value: str) -> str:
    name = " ".join(value.split())
    if not name:
        raise forms.ValidationError(_("This field is required."))
    if any(char.isdigit() for char in name):
        raise forms.ValidationError(_("A name can't have numbers."))
    return name


# ---------------------------------------------------------------- the Permissions page (team management)

# "auth" (users and groups) is never given from the site: whoever can change users can make himself a superuser
MANAGED_APPS = ["movies", "actors", "food", "bookings", "accounts"]
APP_NAMES = {"movies": _("Movies & reviews"), "actors": _("Actors"), "food": _("Snacks menu & deals"),
             "bookings": _("Cinemas & bookings"), "accounts": _("Profiles & bookmarks"), "auth": _("Users & groups")}


def managed_permissions():
    return (Permission.objects.filter(content_type__app_label__in=MANAGED_APPS)
            .select_related("content_type").order_by("content_type__app_label", "content_type__model", "codename"))


class MemberAccessForm(forms.ModelForm):
    """What a user can do: active, staff (employee), groups, and single permissions (many can be ticked)."""

    class Meta:
        model = User
        fields = ["is_active", "is_staff", "groups", "user_permissions"]
        labels = {"is_active": "Active (can log in)", "is_staff": "Employee (staff: can open the Admin panel)",
                  "groups": "Groups", "user_permissions": "Extra permissions"}
        widgets = {"groups": forms.CheckboxSelectMultiple}

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["groups"].queryset = Group.objects.order_by("name")
        self.fields["user_permissions"].queryset = managed_permissions()
        self.fields["user_permissions"].required = False
        self.fields["groups"].required = False
        self.editor = editor
        if editor and editor.pk == self.instance.pk:
            # You can't lock yourself out: your own active and staff boxes stay as they are
            for name in ("is_active", "is_staff"):
                self.fields[name].disabled = True

    def clean(self):
        data = super().clean()
        if self.instance.is_superuser and not (self.editor and self.editor.is_superuser):
            raise forms.ValidationError(_("Only a superuser can change another superuser."))
        perms = data.get("user_permissions")
        if perms and not data.get("is_staff") and any(p.content_type.app_label == "auth" for p in perms):
            self.add_error("is_staff", "Managing users is for employees: tick Employee first.")
        return data
