from django.urls import path

from branches import views

app_name = "branches"

urlpatterns = [
    path("", views.home, name="home"),
    path("<int:cinema_id>/", views.dashboard, name="dashboard"),
    path("<int:cinema_id>/halls/add/", views.hall_add, name="hall_add"),
    path("<int:cinema_id>/halls/<int:hall_id>/edit/", views.hall_edit, name="hall_edit"),
    path("<int:cinema_id>/halls/<int:hall_id>/delete/", views.hall_delete, name="hall_delete"),
    path("<int:cinema_id>/showtimes/", views.showtimes, name="showtimes"),
    path("<int:cinema_id>/showtimes/<int:showtime_id>/delete/", views.showtime_delete, name="showtime_delete"),
]
