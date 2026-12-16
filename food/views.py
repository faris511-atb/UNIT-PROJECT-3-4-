"""The snacks menu page, and the pages to add, edit and delete menu items and deals (photos included).
Adding, editing and deleting need the food permissions (Editors, superusers): checked with permission_required
and user.has_perm()."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from food.forms import MenuItemForm, OfferForm
from food.models import MenuItem, Offer
from food.pricing import offer_example


def menu(request: HttpRequest) -> HttpResponse:
    """The whole menu by category, and the deals. Every card has an Edit button."""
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


def save_with_photo(request, form, old_photo: str, message: str):
    """Save the form; if a new photo was chosen, delete the old file."""
    obj = form.save()
    if "image" in form.changed_data and old_photo and old_photo != obj.image.name:
        obj.image.storage.delete(old_photo)
    messages.success(request, message % {"name": obj.name})
    return obj


@login_required
def item_form(request: HttpRequest, item_id: int | None = None) -> HttpResponse:
    """Add a menu item (no item_id) or edit one."""
    if not request.user.has_perm("food.change_menuitem" if item_id else "food.add_menuitem"):
        raise PermissionDenied
    item = get_object_or_404(MenuItem, id=item_id) if item_id else None
    old_photo = item.image.name if item else ""
    initial = {} if item else {"category": request.GET.get("category", ""), "has_sizes": request.GET.get("category") in ("popcorn", "drinks")}
    form = MenuItemForm(request.POST or None, request.FILES or None, instance=item, initial=initial)
    if not item:
        form.fields["image"].required = True
    if request.method == "POST" and form.is_valid():
        saved = save_with_photo(request, form, old_photo, _("“%(name)s” was saved.") if item else _("“%(name)s” was added to the menu."))
        return redirect(f"/menu/#item-{saved.id}")
    return render(request, "food/item_form.html", {"form": form, "item": item})


@login_required
@permission_required("food.delete_menuitem", raise_exception=True)
def item_delete(request: HttpRequest, item_id: int) -> HttpResponse:
    item = get_object_or_404(MenuItem, id=item_id)
    if request.method == "POST":
        name, photo = item.name, item.image.name
        item.delete()
        if photo:
            item.image.storage.delete(photo)
        messages.success(request, _("“%(name)s” was removed from the menu.") % {"name": name})
        return redirect("food:menu")
    return render(request, "food/item_delete.html", {"item": item})


@login_required
def offer_form(request: HttpRequest, offer_id: int | None = None) -> HttpResponse:
    """Add a deal (no offer_id) or edit one."""
    if not request.user.has_perm("food.change_offer" if offer_id else "food.add_offer"):
        raise PermissionDenied
    offer = get_object_or_404(Offer, id=offer_id) if offer_id else None
    old_photo = offer.image.name if offer else ""
    form = OfferForm(request.POST or None, request.FILES or None, instance=offer)
    if not offer:
        form.fields["image"].required = True
    if request.method == "POST" and form.is_valid():
        save_with_photo(request, form, old_photo, _("The deal “%(name)s” was saved."))
        return redirect("/menu/#deals")
    return render(request, "food/offer_form.html", {"form": form, "offer": offer})


@login_required
@permission_required("food.delete_offer", raise_exception=True)
def offer_delete(request: HttpRequest, offer_id: int) -> HttpResponse:
    offer = get_object_or_404(Offer, id=offer_id)
    if request.method == "POST":
        name, photo = offer.name, offer.image.name
        offer.delete()
        if photo:
            offer.image.storage.delete(photo)
        messages.success(request, _("The deal “%(name)s” was deleted.") % {"name": name})
        return redirect("/menu/#deals")
    return render(request, "food/item_delete.html", {"item": offer, "is_offer": True})
