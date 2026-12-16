from django.db.models import Count, F
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from actors.models import Actor
from food.models import MenuItem, Offer
from food.pricing import offer_example
from movies.forms import MovieFilterForm
from movies.models import Movie, Review
from movies.views import movies_with_scores


def home(request: HttpRequest) -> HttpResponse:
    # Top movies: the highest average review score first (movies with no reviews go last)
    top_movies = list(movies_with_scores().order_by(F("avg_score").desc(nulls_last=True), F("max_score").desc(nulls_last=True),
                                                    "-review_count", "title")[:4])
    counts = dict(Movie.objects.values_list("category").annotate(total=Count("id")))
    categories = [(value, label, counts[value]) for value, label in Movie.Category.choices if value in counts]

    # Deals (with an example price: Standard tickets and the cheapest items the deal allows)
    offers = [{"offer": offer, **offer_example(offer)} for offer in Offer.objects.filter(is_active=True)]
    menu_count = MenuItem.objects.filter(is_available=True).count()

    return render(request, "main/home.html", {
        "offers": offers,
        "menu_count": menu_count,
        "search_form": MovieFilterForm(),
        "poster_wall": Movie.objects.all()[:12],
        "counts": {"movies": Movie.objects.count()},
        "categories": categories,
        "top_movies": top_movies,
        "top_actors": Actor.objects.annotate(movie_count=Count("movies")).filter(movie_count__gt=0)
                                   .order_by("-movie_count", "name")[:6],
        "latest_reviews": Review.objects.select_related("movie", "user")[:6],
    })
