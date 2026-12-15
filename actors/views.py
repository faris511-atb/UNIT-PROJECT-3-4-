"""Views of the actors app: all actors (search + pages) and the details of an actor."""

from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from actors.forms import ActorSearchForm
from actors.models import Actor
from main.pagination import paginate
from movies.views import movies_with_scores


def all_actors(request: HttpRequest) -> HttpResponse:
    """/actors/?q=tom -> part of the name, any capital letters."""
    form = ActorSearchForm(request.GET)
    # order_by again: Meta.ordering is not used in queries with annotate(Count(...))
    actors = Actor.objects.annotate(movie_count=Count("movies")).order_by("name")
    q = ""
    if form.is_valid():
        q = form.cleaned_data["q"].strip()
        if q:
            actors = actors.filter(name__icontains=q)
    return render(request, "actors/all_actors.html", {"form": form, "page_obj": paginate(request, actors), "q": q})


def actor_detail(request: HttpRequest, actor_id: int) -> HttpResponse:
    actor = get_object_or_404(Actor, id=actor_id)
    # The other side of the ManyToMany: the movies this actor appears in (related_name="movies")
    movies = movies_with_scores().filter(cast=actor)
    return render(request, "actors/actor_detail.html", {"actor": actor, "movies": movies})
