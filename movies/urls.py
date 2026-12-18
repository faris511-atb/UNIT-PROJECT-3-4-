from django.urls import path

from movies import views

app_name = "movies"

urlpatterns = [
    path("", views.all_movies, name="all"),
    path("add/", views.add_movie, name="add"),
    path("<int:movie_id>/", views.movie_detail, name="detail"),
    path("<int:movie_id>/edit/", views.edit_movie, name="edit"),
    path("<int:movie_id>/delete/", views.delete_movie, name="delete"),
    path("<int:movie_id>/gallery/add/", views.add_gallery_images, name="gallery_add"),
    path("gallery/<int:image_id>/remove/", views.remove_gallery_image, name="gallery_remove"),
    path("reviews/", views.moderate_reviews, name="moderate_reviews"),
    path("reviews/<int:review_id>/edit/", views.edit_review, name="review_edit"),
    path("reviews/<int:review_id>/delete/", views.delete_review, name="review_delete"),
]
