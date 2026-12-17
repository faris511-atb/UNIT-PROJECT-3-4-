from django.urls import path

from bookings import views

app_name = "bookings"

urlpatterns = [
    path("movie/<int:movie_id>/", views.showtimes, name="showtimes"),
    path("showtime/<int:showtime_id>/seats/", views.select_seats, name="seats"),
    path("snacks/", views.snacks, name="snacks"),
    path("details/", views.details, name="details"),
    path("ticket/<str:code>/", views.ticket, name="ticket"),
]
