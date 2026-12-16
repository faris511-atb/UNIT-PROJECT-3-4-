from django.urls import path

from food import views

app_name = "food"

urlpatterns = [
    path("", views.menu, name="menu"),
    path("add/", views.item_form, name="add"),
    path("<int:item_id>/edit/", views.item_form, name="edit"),
    path("<int:item_id>/delete/", views.item_delete, name="delete"),
    path("deals/add/", views.offer_form, name="offer_add"),
    path("deals/<int:offer_id>/edit/", views.offer_form, name="offer_edit"),
    path("deals/<int:offer_id>/delete/", views.offer_delete, name="offer_delete"),
]
