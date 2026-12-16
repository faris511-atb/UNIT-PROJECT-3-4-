from django.urls import path

from food import views

app_name = "food"

urlpatterns = [
    path("", views.menu, name="menu"),
]
