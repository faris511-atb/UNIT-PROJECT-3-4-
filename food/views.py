"""The snacks menu page: the menu by category and the deals."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from food.models import MenuItem, Offer
from food.pricing import offer_example


def menu(request: HttpRequest) -> HttpResponse:
    """The whole menu by category, and the deals."""
    # The team (food.change_menuitem) also sees the items and deals that are hidden from visitors
    can_manage = request.user.has_perm("food.change_menuitem")
    items = MenuItem.objects.all() if can_manage else MenuItem.objects.filter(is_available=True)
    offers = Offer.objects.all() if request.user.has_perm("food.change_offer") else Offer.objects.filter(is_active=True)
    sections = [{"key": key, "name": name, "items": [i for i in items if i.category == key]}
                for key, name in MenuItem.Category.choices]
    return render(request, "food/menu.html", {
        "sections": sections,
        "offers": [{"offer": offer, **offer_example(offer)} for offer in offers],
        "count": len(items),
    })
