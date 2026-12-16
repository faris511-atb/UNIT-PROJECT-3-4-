from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils.translation import gettext, ngettext

SIZES = [("S", _("Small")), ("M", _("Medium")), ("L", _("Large"))]
SIZE_NAMES = dict(SIZES)
SIZE_RANK = {"": 0, "S": 1, "M": 2, "L": 3}


class MenuItem(models.Model):
    """Something to eat or drink at the cinema. Popcorn and drinks come in 3 sizes, the others have one price."""

    class Category(models.TextChoices):
        POPCORN = "popcorn", _("Popcorn")
        DRINKS = "drinks", _("Drinks")
        SNACKS = "snacks", _("Snacks")
        SWEETS = "sweets", _("Sweets")

    category = models.CharField(max_length=10, choices=Category.choices)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200)
    image = models.ImageField(upload_to="food/")
    badge = models.CharField(max_length=20, blank=True, help_text=_("e.g. Popular, New"))
    has_sizes = models.BooleanField(default=False)
    price = models.PositiveSmallIntegerField(help_text=_("SAR. With sizes: the Medium price"))
    price_small = models.PositiveSmallIntegerField(null=True, blank=True)
    price_large = models.PositiveSmallIntegerField(null=True, blank=True)
    is_available = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["category", "position", "name"]

    def __str__(self) -> str:
        return self.name

    def price_for(self, size: str = "") -> int:
        if not self.has_sizes:
            return self.price
        return {"S": self.price_small, "M": self.price, "L": self.price_large}.get(size) or self.price

    def size_options(self) -> list[tuple[str, str, int]]:
        """[("S", "Small", 17), ("M", "Medium", 22), ("L", "Large", 27)]"""
        return [(code, name, self.price_for(code)) for code, name in SIZES] if self.has_sizes else []


class Offer(models.Model):
    """A deal: book these tickets + food together and save a percent of their price (applied by itself)."""

    name = models.CharField(max_length=80)
    tagline = models.CharField(max_length=150)
    image = models.ImageField(upload_to="offers/")
    badge = models.CharField(max_length=20, blank=True)
    seats = models.PositiveSmallIntegerField(default=0, help_text=_("Tickets in the deal"))
    popcorn = models.PositiveSmallIntegerField(default=0)
    drinks = models.PositiveSmallIntegerField(default=0)
    extras = models.PositiveSmallIntegerField(default=0, help_text=_("Snacks or sweets"))
    min_size = models.CharField(max_length=1, choices=SIZES, default="M", help_text=_("Popcorn and drinks of this size or bigger"))
    discount_percent = models.PositiveSmallIntegerField()
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return f"{self.name} (-{self.discount_percent}%)"

    def includes(self) -> list[str]:
        """["2 tickets", "2 popcorn (Medium or Large)", ...]"""
        size = {"S": gettext("any size"), "M": gettext("Medium or Large"), "L": gettext("Large")}[self.min_size]
        parts = []
        if self.seats:
            parts.append(ngettext("%(n)s ticket", "%(n)s tickets", self.seats) % {"n": self.seats})
        if self.popcorn:
            parts.append(ngettext("%(n)s popcorn (%(size)s)", "%(n)s popcorn (%(size)s)", self.popcorn)
                         % {"n": self.popcorn, "size": size})
        if self.drinks:
            parts.append(ngettext("%(n)s drink (%(size)s)", "%(n)s drinks (%(size)s)", self.drinks)
                         % {"n": self.drinks, "size": size})
        if self.extras:
            parts.append(ngettext("%(n)s snack or sweet", "%(n)s snacks or sweets", self.extras) % {"n": self.extras})
        return parts
