from django.contrib import admin, messages

from bookings.models import (Booking, BookingItem, BookingSeat, Cinema, EmailDelivery, Hall, Payment,
                             Showtime, Ticket, WebhookEvent)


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


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class PaymentInline(ReadOnlyInline):
    model = Payment
    fields = ["moyasar_id", "status", "amount", "currency", "method", "card_company", "card_last4", "message",
              "is_booking_payment", "needs_attention", "refund_reason", "created_at"]
    readonly_fields = fields


class TicketInline(ReadOnlyInline):
    model = Ticket
    fields = ["code", "seat", "status", "used_at", "checked_in_by"]
    readonly_fields = fields


class EmailDeliveryInline(ReadOnlyInline):
    model = EmailDelivery
    fields = ["created_at", "kind", "provider", "recipient", "status", "error"]
    readonly_fields = fields


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["code", "full_name", "user", "showtime", "seats_text", "total", "status", "paid_at", "created_at"]
    list_filter = ["status", "is_box_office", "showtime__hall__cinema"]
    search_fields = ["code", "full_name", "phone", "email", "user__username", "payments__moyasar_id"]
    raw_id_fields = ["user"]
    readonly_fields = ["paid_at", "hold_expires_at", "ticket_emailed_at", "card_last4"]
    inlines = [BookingSeatInline, BookingItemInline, PaymentInline, TicketInline, EmailDeliveryInline]
    actions = ["resend_confirmation"]

    @admin.action(description="Email the confirmation and tickets again")
    def resend_confirmation(self, request, queryset):
        from bookings.emails import send_ticket_email
        sent = sum(1 for booking in queryset.filter(status=Booking.Status.CONFIRMED) if send_ticket_email(booking))
        self.message_user(request, f"{sent} email(s) sent.", messages.SUCCESS if sent else messages.WARNING)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Payment records and logs are never edited by hand: they mirror Moyasar and the emails sent."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdmin):
    list_display = ["moyasar_id", "booking", "status", "amount_sar", "currency", "method", "card_company",
                    "is_booking_payment", "needs_attention", "live", "created_at"]
    list_filter = ["status", "needs_attention", "is_booking_payment", "live", "method"]
    search_fields = ["moyasar_id", "booking__code", "booking__email"]
    actions = ["check_with_moyasar"]

    @admin.action(description="Check again with Moyasar")
    def check_with_moyasar(self, request, queryset):
        from bookings import checkout, moyasar
        for payment in queryset:
            try:
                outcome = checkout.fetch_and_apply(payment.moyasar_id, source="admin")
            except moyasar.MoyasarError as error:
                self.message_user(request, f"{payment.moyasar_id}: {error}", messages.ERROR)
                continue
            if outcome.newly_confirmed:
                from bookings.emails import send_ticket_email
                send_ticket_email(outcome.booking)
            self.message_user(request, f"{payment.moyasar_id}: {outcome.result}")


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ["code", "booking", "seat", "showtime", "status", "used_at", "checked_in_by"]
    list_filter = ["status", "showtime__hall__cinema"]
    search_fields = ["code", "booking__code"]
    readonly_fields = ["code", "booking", "showtime", "seat", "seat_type", "used_at", "checked_in_by", "created_at"]

    def has_add_permission(self, request):
        return False


@admin.register(EmailDelivery)
class EmailDeliveryAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "booking", "kind", "recipient", "provider", "status"]
    list_filter = ["kind", "status", "provider"]
    search_fields = ["booking__code", "recipient"]


@admin.register(WebhookEvent)
class WebhookEventAdmin(ReadOnlyAdmin):
    list_display = ["received_at", "type", "payment_id", "live", "result"]
    list_filter = ["type", "live", "result"]
    search_fields = ["event_id", "payment_id"]


@admin.register(BookingSeat)
class BookingSeatAdmin(admin.ModelAdmin):
    list_display = ["seat", "showtime", "seat_type", "price"]
