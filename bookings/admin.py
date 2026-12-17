from django.contrib import admin

from bookings.models import Booking, BookingItem, BookingSeat, Cinema, Hall, Showtime


class HallInline(admin.TabularInline):
    model = Hall
    extra = 0


@admin.register(Cinema)
class CinemaAdmin(admin.ModelAdmin):
    list_display = ["name", "area", "district"]
    inlines = [HallInline]


@admin.register(Hall)
class HallAdmin(admin.ModelAdmin):
    list_display = ["name", "cinema", "experience"]
    list_filter = ["experience", "cinema"]


@admin.register(Showtime)
class ShowtimeAdmin(admin.ModelAdmin):
    list_display = ["movie", "hall", "starts_at"]
    list_filter = ["hall__experience", "hall__cinema", "movie"]
    date_hierarchy = "starts_at"


class BookingSeatInline(admin.TabularInline):
    model = BookingSeat
    extra = 0


class BookingItemInline(admin.TabularInline):
    model = BookingItem
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["code", "full_name", "user", "showtime", "seats_text", "total", "status", "created_at"]
    list_filter = ["status", "is_box_office", "showtime__hall__cinema"]
    search_fields = ["code", "full_name", "phone", "email", "user__username"]
    raw_id_fields = ["user"]
    inlines = [BookingSeatInline, BookingItemInline]


@admin.register(BookingSeat)
class BookingSeatAdmin(admin.ModelAdmin):
    list_display = ["seat", "showtime", "seat_type", "price"]
