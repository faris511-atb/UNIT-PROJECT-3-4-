from django.contrib import admin
from django.db.models import Avg, Count

from movies.models import Movie, MovieImage, Review


class MovieImageInline(admin.TabularInline):
    model = MovieImage
    extra = 1


class ReviewInline(admin.TabularInline):
    model = Review
    extra = 0
    fields = ["user", "score", "text"]
    raw_id_fields = ["user"]


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ["title", "release_year", "category", "age_rating", "avg_score", "review_count"]
    list_filter = ["category", "age_rating"]
    search_fields = ["title"]
    filter_horizontal = ["cast"]
    inlines = [MovieImageInline, ReviewInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_avg=Avg("reviews__score"), _count=Count("reviews"))

    @admin.display(description="Average score", ordering="_avg")
    def avg_score(self, movie):
        return round(movie._avg, 1) if movie._avg is not None else "-"

    @admin.display(description="Reviews", ordering="_count")
    def review_count(self, movie):
        return movie._count


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["movie", "user", "score", "short_text", "created_at"]
    list_filter = ["score", "movie"]
    search_fields = ["text", "movie__title", "user__username"]
    raw_id_fields = ["user"]
    date_hierarchy = "created_at"

    @admin.display(description="Review")
    def short_text(self, review):
        return review.text[:60] + ("..." if len(review.text) > 60 else "")


@admin.register(MovieImage)
class MovieImageAdmin(admin.ModelAdmin):
    list_display = ["movie", "image"]
    list_filter = ["movie"]
