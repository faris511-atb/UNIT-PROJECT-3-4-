from django.urls import path

from movies import views

app_name = "movies"

urlpatterns = [
    path("", views.all_movies, name="all"),
    path("<int:movie_id>/", views.movie_detail, name="detail"),
]
