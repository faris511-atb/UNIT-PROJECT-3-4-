"""URL configuration for the ClassicCinema project."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),          # set_language: the Arabic / English switch
    path("jsi18n/", JavaScriptCatalog.as_view(), name="javascript-catalog"),   # the translations for JavaScript
    path("", include("main.urls")),
    path("movies/", include("movies.urls")),
    path("actors/", include("actors.urls")),
    path("booking/", include("bookings.urls")),
    path("menu/", include("food.urls")),
    path("branch/", include("branches.urls")),
    path("accounts/", include("accounts.urls")),
]

# While developing, Django serves the uploaded images from MEDIA_ROOT
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
