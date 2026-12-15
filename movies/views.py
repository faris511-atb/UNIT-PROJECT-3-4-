"""Views of the movies app: all movies (search + filters + pages) and the details of a movie."""

from django.db.models import Avg, Count, F, Max
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from actors.models import Actor
from main.pagination import paginate
from movies.forms import MovieFilterForm
from movies.models import Movie

SORT_ORDERS = {
    "newest": ["-release_year", "title"],
    "top": [F("avg_score").desc(nulls_last=True), "-review_count", "title"],
    "highest": [F("max_score").desc(nulls_last=True), F("avg_score").desc(nulls_last=True), "title"],
    "reviews": ["-review_count", "title"],
    "title": ["title"],
}


def movies_with_scores():
    """All movies with their average and highest review score and the number of reviews, the newest first.
    (order_by again: Meta.ordering is not used in queries with annotate(Count(...)))"""
    return Movie.objects.annotate(
        avg_score=Avg("reviews__score"),
        max_score=Max("reviews__score"),
        review_count=Count("reviews"),
    ).order_by("-release_year", "title")


def cast_with_counts(movie: Movie):
    """The movie's cast, each actor with the number of ALL their movies on the site.
    (movie.cast.annotate(...) would only count this movie, so the actors are fetched by id.)"""
    return Actor.objects.filter(id__in=movie.cast.values("id")).annotate(movie_count=Count("movies"))


def all_movies(request: HttpRequest) -> HttpResponse:
    """/movies/?q=night&category=horror&category=scifi&age_rating=16%2B&min_score=4&sort=top&page=2
    The search and the filters work alone or together, 6 movies a page."""
    form = MovieFilterForm(request.GET)
    movies = movies_with_scores()
    searched = False
    filter_labels = []          # e.g. ["Horror", "Sci-Fi", "16+"] to show what was chosen

    if form.is_valid():
        q = form.cleaned_data["q"].strip()
        categories = form.cleaned_data["category"]
        age_ratings = form.cleaned_data["age_rating"]
        min_score = form.cleaned_data["min_score"]
        if q:
            movies = movies.filter(title__icontains=q)              # part of the title, any capital letters
        if categories:
            movies = movies.filter(category__in=categories)         # any of the ticked categories
            filter_labels += [Movie.Category(value).label for value in categories]
        if age_ratings:
            movies = movies.filter(age_rating__in=age_ratings)
            filter_labels += [Movie.AgeRating(value).label for value in age_ratings]
        if min_score:
            movies = movies.filter(avg_score__gte=float(min_score))
            filter_labels.append(dict(MovieFilterForm.MIN_SCORES)[min_score])
        movies = movies.order_by(*SORT_ORDERS.get(form.cleaned_data["sort"] or "newest"))
        searched = bool(q or categories or age_ratings or min_score)

    return render(request, "movies/all_movies.html", {
        "form": form, "page_obj": paginate(request, movies), "searched": searched, "filter_labels": filter_labels,
    })


def movie_detail(request: HttpRequest, movie_id: int) -> HttpResponse:
    movie = get_object_or_404(movies_with_scores(), id=movie_id)
    # Movies you might also like: the same category first, then the newest others
    same = list(movies_with_scores().filter(category=movie.category).exclude(id=movie.id)[:4])
    others = movies_with_scores().exclude(id__in=[movie.id] + [m.id for m in same])[: 4 - len(same)]

    reviews = movie.reviews.all()
    score_counts = dict(reviews.values_list("score").annotate(total=Count("id")))
    return render(request, "movies/movie_detail.html", {
        "movie": movie,
        "cast": cast_with_counts(movie),
        "gallery": movie.gallery.all(),
        "reviews_page": paginate(request, reviews, param="reviews"),
        "score_bars": [(score, score_counts.get(score, 0)) for score in range(5, 0, -1)],
        "more_movies": same + list(others),
    })
