"""Sign up, log in / log out and the profile (view + update)."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.db.models import Avg, Count, Max
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.forms import LoginForm, ProfileForm, RegisterForm, UserUpdateForm
from accounts.models import get_profile
from main.utils import safe_next
from movies.models import Review
from movies.views import movies_with_scores
from django.utils.translation import gettext as _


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
    suggestions = []
    if profile.favorite_category:
        suggestions = movies_with_scores().filter(category=profile.favorite_category)[:4]
    return render(request, "accounts/profile.html", {
        "profile": profile,
        "review_stats": review_stats,
        "recent_reviews": Review.objects.filter(user=user).select_related("movie")[:3],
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
