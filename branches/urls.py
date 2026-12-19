from django.urls import path

from branches import views

app_name = "branches"

urlpatterns = [
    path("", views.home, name="home"),
    path("<int:cinema_id>/", views.dashboard, name="dashboard"),
]
