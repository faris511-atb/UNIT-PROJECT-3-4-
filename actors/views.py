"""Views of the actors app: all actors (search + pages), details, add, edit, delete.
Add / edit / delete need the permissions actors.add_actor / change_actor / delete_actor (Editors, superusers)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from actors.forms import ActorForm, ActorSearchForm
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


@login_required
@permission_required("actors.add_actor", raise_exception=True)
def add_actor(request: HttpRequest) -> HttpResponse:
    form = ActorForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        actor = form.save()
        messages.success(request, _("%(name)s was added.") % {"name": actor.name})
        return redirect("actors:detail", actor_id=actor.id)
    return render(request, "actors/actor_form.html", {"form": form})


@login_required
@permission_required("actors.change_actor", raise_exception=True)
def edit_actor(request: HttpRequest, actor_id: int) -> HttpResponse:
    actor = get_object_or_404(Actor, id=actor_id)
    old_avatar = actor.avatar.name
    form = ActorForm(request.POST or None, request.FILES or None, instance=actor)
    if request.method == "POST" and form.is_valid():
        actor = form.save()
        if "avatar" in form.changed_data and old_avatar:
            actor.avatar.storage.delete(old_avatar)        # the old avatar is replaced
        messages.success(request, _("%(name)s was updated.") % {"name": actor.name})
        return redirect("actors:detail", actor_id=actor.id)
    return render(request, "actors/actor_form.html", {"form": form, "actor": actor})


@login_required
@permission_required("actors.delete_actor", raise_exception=True)
def delete_actor(request: HttpRequest, actor_id: int) -> HttpResponse:
    """GET: the confirmation page.  POST: delete the actor (they are removed from the movies' cast)."""
    actor = get_object_or_404(Actor, id=actor_id)
    if request.method == "POST":
        name = actor.name
        actor.avatar.delete(save=False)
        actor.delete()
        messages.success(request, _("%(name)s was deleted.") % {"name": name})
        return redirect("actors:all")
    return render(request, "actors/actor_delete.html", {"actor": actor, "movie_count": actor.movies.count()})
