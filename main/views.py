from datetime import timedelta

from django.db.models import Count, F, Min, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from actors.models import Actor
from bookings.layouts import EXPERIENCES, capacity, price_from
from bookings.models import Cinema, Hall, Showtime
from food.models import MenuItem, Offer
from food.pricing import offer_example
from movies.forms import MovieFilterForm
from movies.models import Movie, Review
from movies.views import movies_with_scores


def home(request: HttpRequest) -> HttpResponse:
    # Staff with bookings.view_booking get the dashboard as their home page (?view=site shows the visitors' home)
    user = request.user
    if user.is_staff and user.has_perm("bookings.view_booking") and request.GET.get("view") != "site":
        from bookings.views import dashboard_context
        return render(request, "bookings/dashboard.html", {**dashboard_context(request), "as_home": True})
    now = timezone.now()
    week_end = timezone.localdate() + timedelta(days=7)
    upcoming = Showtime.objects.filter(starts_at__gt=now, starts_at__date__lt=week_end)

    # Now showing: the movies with showtimes this week, with their next showing and experiences
    now_showing = list(
        movies_with_scores().filter(showtimes__in=upcoming).distinct()
        .annotate(next_show=Min("showtimes__starts_at", filter=Q(showtimes__starts_at__gt=now)))
        .order_by("next_show")[:8]
    )
    experiences_of = {}
    for movie_id, experience in upcoming.values_list("movie_id", "hall__experience").distinct():
        experiences_of.setdefault(movie_id, set()).add(experience)
    order = list(EXPERIENCES)
    for movie in now_showing:
        movie.experience_list = [(key, EXPERIENCES[key]["name"]) for key in order if key in experiences_of.get(movie.id, set())]

    # The big screen at the top: a wide picture of each movie showing this week (its first gallery image)
    # and its next showtimes (time buttons that open the seat map)
    for movie in now_showing:
        first = movie.gallery.first()
        movie.wide_image = first.image.url if first else movie.featured_image.url
        movie.next_times = list(upcoming.filter(movie=movie, starts_at__date=timezone.localdate(movie.next_show))
                                .select_related("hall__cinema").order_by("starts_at")[:5])

    # The moving film strip: two stills of every movie showing this week (from its gallery)
    stills = [(picture.image.url, movie) for movie in now_showing for picture in movie.gallery.all()[1:3]]

    # The experiences (Standard, IMAX, Suites)
    hall_counts = dict(Hall.objects.values_list("experience").annotate(total=Count("id")))
    experiences = [
        {"key": key, "name": info["name"], "tagline": info["tagline"], "features": info["features"],
         "price_from": price_from(key), "seats": capacity(key), "halls": hall_counts.get(key, 0)}
        for key, info in EXPERIENCES.items()
    ]
    featured = Movie.objects.filter(title="Interstellar").first() or (now_showing[0] if now_showing else None)

    # Our cinemas, with their experiences and today's showings
    today = timezone.localdate()
    cinemas = list(Cinema.objects.annotate(
        shows_today=Count("halls__showtimes", filter=Q(halls__showtimes__starts_at__gt=now, halls__showtimes__starts_at__date=today))))
    for cinema in cinemas:
        kinds = {hall.experience for hall in cinema.halls.all()}
        cinema.experience_list = [(key, EXPERIENCES[key]["name"]) for key in order if key in kinds]
        cinema.hall_count = cinema.halls.count()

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
        "stills": stills,
        "menu_count": menu_count,
        "search_form": MovieFilterForm(),
        "poster_wall": Movie.objects.all()[:12],
        "counts": {"movies": Movie.objects.count(), "cinemas": len(cinemas), "shows": upcoming.count()},
        "now_showing": now_showing,
        "experiences": experiences,
        "featured": featured,
        "cinemas": cinemas,
        "categories": categories,
        "top_movies": top_movies,
        "top_actors": Actor.objects.annotate(movie_count=Count("movies")).filter(movie_count__gt=0)
                                   .order_by("-movie_count", "name")[:6],
        "latest_reviews": Review.objects.select_related("movie", "user")[:6],
    })


def csrf_failure(request: HttpRequest, reason: str = "") -> HttpResponse:
    """Shown when a form is sent without a valid CSRF token (e.g. an old page, or a form from another site)."""
    return render(request, "main/csrf_failure.html", {"reason": reason}, status=403)
