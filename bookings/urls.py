from django.urls import path

from bookings import views

app_name = "bookings"

urlpatterns = [
    path("movie/<int:movie_id>/", views.showtimes, name="showtimes"),
    path("showtime/<int:showtime_id>/seats/", views.select_seats, name="seats"),
    path("snacks/", views.snacks, name="snacks"),
    path("details/", views.details, name="details"),
    path("payment/", views.payment, name="payment"),
    path("pay/<str:code>/prepare/", views.payment_prepare, name="payment_prepare"),
    path("pay/<str:code>/save/", views.payment_save, name="payment_save"),
    path("pay/<str:code>/return/", views.payment_return, name="payment_return"),
    path("pay/<str:code>/cancel/", views.payment_cancel, name="payment_cancel"),
    path("payments/webhook/", views.moyasar_webhook, name="moyasar_webhook"),
    path("ticket/<str:code>/", views.ticket, name="ticket"),
    path("ticket/<str:code>/cancel/", views.cancel_booking, name="cancel"),
    path("my/", views.my_bookings, name="my_bookings"),
]
