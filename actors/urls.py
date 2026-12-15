from django.urls import path

from actors import views

app_name = "actors"

urlpatterns = [
    path("", views.all_actors, name="all"),
    path("<int:actor_id>/", views.actor_detail, name="detail"),
]
