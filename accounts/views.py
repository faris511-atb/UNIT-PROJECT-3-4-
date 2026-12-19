"""Sign up, log in / log out, the profile (view + update), favorites, bookmarks and the user's reviews."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib.auth.models import Group
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.db.models import Avg, Count, Max, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.forms import (APP_NAMES, LoginForm, MemberAccessForm, ProfileForm, RegisterForm, UserUpdateForm,
                            managed_permissions)
from accounts.models import Bookmark, get_profile
from bookings.models import Booking
from main.pagination import paginate
from main.utils import safe_next
from movies.models import Movie, Review
from movies.views import movies_with_scores
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy


def register(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("accounts:profile")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        # The user and their profile are saved together: both or nothing
        with transaction.atomic():
            user = form.save()
            get_profile(user)
        login(request, user)
        messages.success(request, _("Welcome to ClassicCinema, %(name)s! Your account is ready.") % {"name": user.first_name})
        return redirect(safe_next(request, "accounts:profile"))
    return render(request, "accounts/register.html", {"form": form, "next": request.GET.get("next", "")})


class SiteLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.get_user()
        messages.success(self.request, _("Welcome back, %(name)s!") % {"name": user.first_name or user.username})
        return response

    def get_default_redirect_url(self):
        """Without ?next=, a branch account goes to its branch dashboard (everyone else: the profile)."""
        from branches.access import branch_of
        if branch_of(self.request.user) is not None:
            return reverse("branches:home")
        return super().get_default_redirect_url()


@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    """Log out with POST only (a form with the CSRF token), so a link on another site can't log you out."""
    logout(request)
    messages.info(request, _("You are logged out. See you at the movies!"))
    return redirect("main:home")


@login_required
def profile(request: HttpRequest) -> HttpResponse:
    user = request.user
    profile = get_profile(user)
    # Aggregation: the numbers of the user's reviews in one query
    review_stats = Review.objects.filter(user=user).aggregate(
        total=Count("id"), average=Avg("score"), highest=Max("score"))
    bookings = Booking.objects.filter(user=user).select_related("showtime__movie", "showtime__hall__cinema")
    upcoming = [b for b in bookings.filter(status=Booking.Status.CONFIRMED, showtime__starts_at__gt=timezone.now())
                .order_by("showtime__starts_at")[:3]]
    favorite_ids = profile.favorites.values("id")
    suggestions = []
    if profile.favorite_category:
        suggestions = movies_with_scores().filter(category=profile.favorite_category).exclude(id__in=favorite_ids)[:4]
    return render(request, "accounts/profile.html", {
        "profile": profile,
        "review_stats": review_stats,
        "counts": {"favorites": profile.favorites.count(), "bookmarks": user.bookmarks.count(),
                   "bookings": bookings.filter(status=Booking.Status.CONFIRMED).count()},
        "favorites": movies_with_scores().filter(id__in=favorite_ids)[:4],
        "recent_reviews": Review.objects.filter(user=user).select_related("movie")[:3],
        "upcoming": upcoming,
        "suggestions": suggestions,
    })


@login_required
def edit_profile(request: HttpRequest) -> HttpResponse:
    profile = get_profile(request.user)
    old_avatar = profile.avatar.name
    user_form = UserUpdateForm(request.POST or None, instance=request.user)
    profile_form = ProfileForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == "POST" and user_form.is_valid() and profile_form.is_valid():
        with transaction.atomic():
            user_form.save()
            profile = profile_form.save(commit=False)      # commit=False: the profile can be changed before saving
            profile.user = request.user
            profile.save()
        if "avatar" in profile_form.changed_data and old_avatar and old_avatar != profile.avatar.name:
            profile.avatar.storage.delete(old_avatar)       # the old photo is replaced
        messages.success(request, _("Your profile was updated."))
        return redirect("accounts:profile")
    return render(request, "accounts/edit_profile.html", {"user_form": user_form, "profile_form": profile_form,
                                                          "profile": profile})


@login_required
@require_POST
def remove_avatar(request: HttpRequest) -> HttpResponse:
    profile = get_profile(request.user)
    if profile.avatar:
        profile.avatar.delete(save=True)
        messages.success(request, _("Your profile photo was removed."))
    return redirect("accounts:edit_profile")


# ---------------------------------------------------------------- favorites (ManyToMany on the profile)
@login_required
def favorites(request: HttpRequest) -> HttpResponse:
    profile = get_profile(request.user)
    movies = movies_with_scores().filter(id__in=profile.favorites.values("id"))
    return render(request, "accounts/movie_list.html", {
        "page_obj": paginate(request, movies), "kind": "favorites",
        "title": _("My Favorites"), "icon": "bi-heart-fill",
        "empty": _("No favorites yet. Tap the heart on any movie to add it here."),
    })


@login_required
@require_POST
def toggle_favorite(request: HttpRequest, movie_id: int) -> HttpResponse:
    movie = get_object_or_404(Movie, id=movie_id)
    profile = get_profile(request.user)
    if profile.favorites.filter(id=movie.id).exists():
        profile.favorites.remove(movie)
        messages.info(request, _("“%(title)s” was removed from your favorites.") % {"title": movie.title})
    else:
        profile.favorites.add(movie)
        messages.success(request, _("“%(title)s” was added to your favorites.") % {"title": movie.title})
    return redirect(safe_next(request, movie_url(movie)))


# ---------------------------------------------------------------- bookmarks (a model with two ForeignKeys)
@login_required
def bookmarks(request: HttpRequest) -> HttpResponse:
    movies = movies_with_scores().filter(bookmarks__user=request.user).order_by("-bookmarks__created_at")
    return render(request, "accounts/movie_list.html", {
        "page_obj": paginate(request, movies), "kind": "bookmarks",
        "title": _("Watch Later"), "icon": "bi-bookmark-fill",
        "empty": _("No bookmarks yet. Bookmark a movie to watch it later."),
    })


@login_required
@require_POST
def toggle_bookmark(request: HttpRequest, movie_id: int) -> HttpResponse:
    movie = get_object_or_404(Movie, id=movie_id)
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, movie=movie)
    if created:
        messages.success(request, _("“%(title)s” was bookmarked to watch later.") % {"title": movie.title})
    else:
        bookmark.delete()
        messages.info(request, _("The bookmark on “%(title)s” was removed.") % {"title": movie.title})
    return redirect(safe_next(request, movie_url(movie)))


def movie_url(movie) -> str:
    return reverse("movies:detail", args=[movie.id])


# ---------------------------------------------------------------- the user's reviews
@login_required
def my_reviews(request: HttpRequest) -> HttpResponse:
    reviews = Review.objects.filter(user=request.user).select_related("movie")
    stats = reviews.aggregate(total=Count("id"), average=Avg("score"), highest=Max("score"))
    return render(request, "accounts/my_reviews.html", {"page_obj": paginate(request, reviews), "stats": stats})


# ---------------------------------------------------------------- Permissions page: the team (superusers only)
def require_superuser(request: HttpRequest) -> None:
    """Only the site owners manage accounts: anyone who can change users could make himself a superuser."""
    if not request.user.is_superuser:
        raise PermissionDenied


ROLE_FILTERS = {"": gettext_lazy("Everyone"), "customers": gettext_lazy("Customers"), "staff": gettext_lazy("Employees"),
                "admins": gettext_lazy("Superusers")}
ACTION_ORDER = ["view", "add", "change", "delete", "check"]     # check: check_in_ticket (door staff)


@login_required
def team(request: HttpRequest) -> HttpResponse:
    """Every account: search, filter by role or group, and promote a customer to employee."""
    require_superuser(request)
    User = get_user_model()
    users = (User.objects.select_related("profile").prefetch_related("groups")
             .annotate(booking_count=Count("bookings", distinct=True), review_count=Count("reviews", distinct=True))
             .order_by("-is_superuser", "-is_staff", "username"))
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    group = request.GET.get("group", "")
    if q:
        users = users.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q)
                             | Q(last_name__icontains=q))
    if role == "customers":
        users = users.filter(is_staff=False, is_superuser=False)
    elif role == "staff":
        users = users.filter(is_staff=True, is_superuser=False)
    elif role == "admins":
        users = users.filter(is_superuser=True)
    if group.isdigit():
        users = users.filter(groups__id=int(group))
    counts = User.objects.aggregate(total=Count("id"), staff=Count("id", filter=Q(is_staff=True, is_superuser=False)),
                                    admins=Count("id", filter=Q(is_superuser=True)))
    counts["customers"] = counts["total"] - counts["staff"] - counts["admins"]
    return render(request, "accounts/team.html", {
        "page_obj": paginate(request, users), "q": q, "role": role, "group": group, "roles": ROLE_FILTERS,
        "groups": Group.objects.annotate(members=Count("user")).order_by("name"), "counts": counts,
    })


@login_required
@require_POST
def toggle_staff(request: HttpRequest, user_id: int) -> HttpResponse:
    """Quick button on the list: make a customer an employee, or back."""
    require_superuser(request)
    member = get_object_or_404(get_user_model(), id=user_id)
    if member == request.user:
        messages.error(request, _("You can't change your own employee status."))
    elif member.is_superuser and not request.user.is_superuser:
        messages.error(request, _("Only a superuser can change another superuser."))
    else:
        member.is_staff = not member.is_staff
        member.save(update_fields=["is_staff"])
        if member.is_staff:
            messages.success(request, _("%(user)s is now an employee. Give them a group or permissions next.") % {"user": member.username})
        else:
            messages.info(request, _("%(user)s is a customer again.") % {"user": member.username})
    return redirect(safe_next(request, reverse("accounts:team")))


@login_required
def team_member(request: HttpRequest, user_id: int) -> HttpResponse:
    """One account: active, employee, groups and the single permissions, all in one form."""
    require_superuser(request)
    member = get_object_or_404(get_user_model().objects.select_related("profile"), id=user_id)
    if member == request.user:
        messages.error(request, _("You can't change your own access. Ask another superuser."))
        return redirect("accounts:team")
    form = MemberAccessForm(request.POST or None, instance=member, editor=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()                                  # also saves groups and user_permissions (ManyToMany)
        messages.success(request, _("The access of %(user)s was saved.") % {"user": member.username})
        return redirect("accounts:team_member", user_id=member.id)

    # The permissions as a table: one row per model, a box per action (view / add / change / delete)
    ticked = {int(v) for v in (form["user_permissions"].value() or [])}
    from_groups = set(member.groups.values_list("permissions__id", flat=True)) if member.pk else set()
    if request.method == "POST":
        from_groups = set(Group.objects.filter(id__in=[int(g) for g in (form["groups"].value() or []) if str(g).isdigit()])
                          .values_list("permissions__id", flat=True))
    sections = {}
    for perm in managed_permissions():
        app = perm.content_type.app_label
        model = perm.content_type.model_class()
        model_name = model._meta.verbose_name_plural.title() if model else perm.content_type.model
        action = perm.codename.split("_", 1)[0]
        row = sections.setdefault(app, {"name": APP_NAMES.get(app, app), "rows": {}})["rows"].setdefault(
            model_name, {"name": model_name, "cells": {}})
        row["cells"][action] = {"perm": perm, "checked": perm.id in ticked, "from_group": perm.id in from_groups}
    for section in sections.values():
        section["rows"] = [{"name": r["name"], "cells": [r["cells"].get(a) for a in ACTION_ORDER]}
                           for r in section["rows"].values()]
    return render(request, "accounts/team_member.html", {
        "member": member, "form": form,
        "sections": [sections[app] for app in ["movies", "actors", "food", "bookings", "accounts", "auth"] if app in sections], "actions": ACTION_ORDER,
        "is_self": member == request.user,
    })
