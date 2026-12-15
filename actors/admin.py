from django.contrib import admin
from django.db.models import Count

from actors.models import Actor


@admin.register(Actor)
class ActorAdmin(admin.ModelAdmin):
    list_display = ["name", "movie_count"]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_movies=Count("movies"))

    @admin.display(description="Movies", ordering="_movies")
    def movie_count(self, actor):
        return actor._movies
    search_fields = ["name"]
