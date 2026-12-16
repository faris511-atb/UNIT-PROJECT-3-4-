"""The forms to add and edit the snacks menu and the deals (with a new photo)."""

from django import forms

from food.models import MenuItem, Offer
from main.validators import check_image_size
from django.utils.translation import gettext_lazy as _


class MenuItemForm(forms.ModelForm):
    class Meta:
        model = MenuItem
        fields = ["category", "name", "description", "image", "badge", "has_sizes",
                  "price_small", "price", "price_large", "is_available", "position"]
        labels = {
            "category": "Category",
            "name": "Name",
            "description": "Description",
            "image": "Photo",
            "badge": "Badge",
            "has_sizes": _("Comes in 3 sizes (Small / Medium / Large)"),
            "price_small": _("Small price (SAR)"),
            "price": _("Price (SAR)"),
            "price_large": _("Large price (SAR)"),
            "is_available": _("Available (shown in the menu)"),
            "position": _("Order in its category"),
        }
        help_texts = {
            "price": _("With 3 sizes, this is the Medium price."),
            "badge": _("Optional, e.g. Popular, New, Spicy"),
            "position": _("1 is shown first."),
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": _("e.g. Caramel Popcorn")}),
            "description": forms.TextInput(attrs={"placeholder": _("One short line about it")}),
            "badge": forms.TextInput(attrs={"placeholder": _("e.g. New")}),
            # FileInput (not ClearableFileInput): on Edit, no new file keeps the old photo
            "image": forms.FileInput(attrs={"accept": "image/*"}),
        }

    def clean_name(self) -> str:
        name = self.cleaned_data["name"].strip()
        same = MenuItem.objects.filter(name__iexact=name)
        if self.instance.pk:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise forms.ValidationError(_("An item with this name is already on the menu."))
        return name

    def clean_image(self):
        return check_image_size(self.cleaned_data.get("image"))

    def clean(self):
        data = super().clean()
        if data.get("has_sizes"):
            small, medium, large = data.get("price_small"), data.get("price"), data.get("price_large")
            if small is None:
                self.add_error("price_small", _("Enter the Small price."))
            if large is None:
                self.add_error("price_large", _("Enter the Large price."))
            if None not in (small, medium, large) and not small <= medium <= large:
                self.add_error("price", _("The prices must go up: Small ≤ Medium ≤ Large."))
        else:
            data["price_small"] = data["price_large"] = None
        return data


class OfferForm(forms.ModelForm):
    class Meta:
        model = Offer
        fields = ["name", "tagline", "image", "badge", "seats", "popcorn", "drinks", "extras",
                  "min_size", "discount_percent", "is_active", "position"]
        labels = {
            "name": "Name",
            "tagline": _("Short description"),
            "image": "Photo",
            "badge": "Badge",
            "seats": "Tickets",
            "popcorn": "Popcorn",
            "drinks": "Drinks",
            "extras": _("Snacks or sweets"),
            "min_size": _("Popcorn & drinks size (or bigger)"),
            "discount_percent": _("Discount %"),
            "is_active": _("Active (shown on the site)"),
            "position": "Order",
        }
        widgets = {"image": forms.FileInput(attrs={"accept": "image/*"})}

    def clean_image(self):
        return check_image_size(self.cleaned_data.get("image"))

    def clean_discount_percent(self) -> int:
        percent = self.cleaned_data["discount_percent"]
        if not 1 <= percent <= 90:
            raise forms.ValidationError(_("Enter a discount between 1 and 90 %."))
        return percent

    def clean(self):
        data = super().clean()
        if not any(data.get(k) for k in ("seats", "popcorn", "drinks", "extras")):
            raise forms.ValidationError(_("A deal needs at least one ticket, popcorn, drink or snack."))
        return data
