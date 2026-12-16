from django.contrib import admin

from food.models import MenuItem, Offer


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "price_small", "price", "price_large", "is_available", "position"]
    list_filter = ["category", "is_available"]
    list_editable = ["is_available", "position"]
    search_fields = ["name"]


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ["name", "seats", "popcorn", "drinks", "extras", "min_size", "discount_percent", "is_active"]
    list_editable = ["is_active"]
