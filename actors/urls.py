from django.urls import path

from actors import views

app_name = "actors"

urlpatterns = [
    path("", views.all_actors, name="all"),
    path("add/", views.add_actor, name="add"),
    path("<int:actor_id>/", views.actor_detail, name="detail"),
    path("<int:actor_id>/edit/", views.edit_actor, name="edit"),
    path("<int:actor_id>/delete/", views.delete_actor, name="delete"),
]
