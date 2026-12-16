"""URL configuration for the ClassicCinema project."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("main.urls")),
    path("movies/", include("movies.urls")),
    path("actors/", include("actors.urls")),
    path("booking/", include("bookings.urls")),
    path("menu/", include("food.urls")),
    path("accounts/", include("accounts.urls")),
]

# While developing, Django serves the uploaded images from MEDIA_ROOT
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
