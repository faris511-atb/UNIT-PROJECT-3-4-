"""Views of the movies app: all movies (search + filters + pages), details (+ reviews), add, edit (+ gallery), delete,
and the reviews moderation page.

Who can do what:
- Everyone: see the movies and the reviews.
- Logged-in users: write one review per movie, edit or delete their own review.
- movies.add_movie / change_movie / delete_movie (Editors, superusers): add, edit and delete movies and the gallery.
- movies.view_review / change_review / delete_review (Moderators): the moderation page, edit or delete any review.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db.models import Avg, Count, F, Max
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from actors.models import Actor
from main.pagination import paginate
from main.utils import safe_next
from movies.forms import GalleryForm, MovieFilterForm, MovieForm, ReviewForm
from movies.models import GALLERY_MAX_IMAGES, Movie, MovieImage, Review
from movies.summaries import refresh_review_summary
from django.utils.translation import gettext as _, ngettext

SORT_ORDERS = {
    "newest": ["-release_year", "title"],
    "top": [F("avg_score").desc(nulls_last=True), "-review_count", "title"],
    "highest": [F("max_score").desc(nulls_last=True), F("avg_score").desc(nulls_last=True), "title"],
    "reviews": ["-review_count", "title"],
    "favorites": ["-favorite_count", "title"],
    "title": ["title"],
}


def movies_with_scores():
    """All movies with their average and highest review score, the number of reviews and of favorites, the newest first.
    (order_by again: Meta.ordering is not used in queries with annotate(Count(...)))
    distinct=True: the reviews and the favorites are two joins, so each one is counted once."""
    return Movie.objects.annotate(
        avg_score=Avg("reviews__score"),
        max_score=Max("reviews__score"),
        review_count=Count("reviews", distinct=True),
        favorite_count=Count("favorited_by", distinct=True),
    ).order_by("-release_year", "title")


def cast_with_counts(movie: Movie):
    """The movie's cast, each actor with the number of ALL their movies on the site.
    (movie.cast.annotate(...) would only count this movie, so the actors are fetched by id.)"""
    return Actor.objects.filter(id__in=movie.cast.values("id")).annotate(movie_count=Count("movies"))


def delete_movie_files(movie: Movie) -> None:
    """Delete the movie's images from the media folder (the database rows are deleted by CASCADE)."""
    for picture in movie.gallery.all():
        picture.image.delete(save=False)
    movie.featured_image.delete(save=False)
    if movie.trailer_file:
        movie.trailer_file.delete(save=False)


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
    user = request.user
    my_review = Review.objects.filter(movie=movie, user=user).first() if user.is_authenticated else None

    # The review form is sent to this same page (POST). Only logged-in users can post; posting again edits the review.
    review_form = ReviewForm(request.POST or None, instance=my_review)
    if request.method == "POST":
        if not user.is_authenticated:
            messages.error(request, _("Log in to write a review."))
            return redirect(f"{reverse('accounts:login')}?next={reverse('movies:detail', args=[movie.id])}%23review-form")
        if review_form.is_valid():
            review = review_form.save(commit=False)     # commit=False: add the movie and the user before saving
            review.movie = movie
            review.user = user
            review.save()
            refresh_review_summary(movie)
            messages.success(request, _("Your review was updated.") if my_review else _("Thank you! Your review was posted."))
            return redirect(reverse("movies:detail", args=[movie.id]) + "#reviews")

    # Movies you might also like: the same category first, then the newest others
    same = list(movies_with_scores().filter(category=movie.category).exclude(id=movie.id)[:4])
    others = movies_with_scores().exclude(id__in=[movie.id] + [m.id for m in same])[: 4 - len(same)]

    reviews = movie.reviews.select_related("user__profile")
    score_counts = dict(reviews.values_list("score").annotate(total=Count("id")))
    return render(request, "movies/movie_detail.html", {
        "movie": movie,
        "cast": cast_with_counts(movie),
        "gallery": movie.gallery.all(),
        "reviews_page": paginate(request, reviews, param="reviews"),
        "score_bars": [(score, score_counts.get(score, 0)) for score in range(5, 0, -1)],
        "review_form": review_form,
        "my_review": my_review,
        "is_favorite": user.is_authenticated and movie.favorited_by.filter(user=user).exists(),
        "is_bookmarked": user.is_authenticated and movie.bookmarks.filter(user=user).exists(),
        "more_movies": same + list(others),
    })


# ---------------------------------------------------------------- add, edit, delete (permissions)
@login_required
@permission_required("movies.add_movie", raise_exception=True)
def add_movie(request: HttpRequest) -> HttpResponse:
    # request.FILES has the uploaded image (the <form> needs enctype="multipart/form-data")
    form = MovieForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        movie = form.save()             # also saves the cast (ManyToMany)
        if request.user.has_perm("bookings.add_showtime"):
            # next step: its showtimes (cinema, hall, days and times), on the Edit page
            messages.success(request, _("“%(title)s” was added. Now choose where and when it shows.") % {"title": movie.title})
            return redirect(reverse("movies:edit", args=[movie.id]) + "#showtimes")
        messages.success(request, _("“%(title)s” was added. You can add gallery images from Edit Movie.") % {"title": movie.title})
        return redirect("movies:detail", movie_id=movie.id)
    return render(request, "movies/movie_form.html", {"form": form})


@login_required
@permission_required("movies.change_movie", raise_exception=True)
def edit_movie(request: HttpRequest, movie_id: int) -> HttpResponse:
    movie = get_object_or_404(Movie, id=movie_id)
    old_image = movie.featured_image.name
    old_trailer = movie.trailer_file.name
    form = MovieForm(request.POST or None, request.FILES or None, instance=movie)
    if request.method == "POST" and form.is_valid():
        movie = form.save()
        if "featured_image" in form.changed_data and old_image:
            movie.featured_image.storage.delete(old_image)        # the old image is replaced
        if "trailer_file" in form.changed_data and old_trailer and old_trailer != movie.trailer_file.name:
            movie.trailer_file.storage.delete(old_trailer)        # the old video is replaced or cleared
        messages.success(request, _("“%(title)s” was updated.") % {"title": movie.title})
        return redirect("movies:detail", movie_id=movie.id)
    return render_edit_page(request, movie, form, GalleryForm(movie=movie))


def render_edit_page(request, movie, form, gallery_form, schedule_form=None):
    from bookings.schedule import panel_context      # the Showtimes section (for the team that runs the cinemas)
    return render(request, "movies/movie_form.html", {
        "form": form,
        "movie": movie,
        "gallery": movie.gallery.all(),
        "gallery_form": gallery_form,
        "gallery_max": GALLERY_MAX_IMAGES,
        **panel_context(movie, request.user, schedule_form),
    })


@login_required
@permission_required("movies.change_movie", raise_exception=True)
@require_POST
def add_gallery_images(request: HttpRequest, movie_id: int) -> HttpResponse:
    movie = get_object_or_404(Movie, id=movie_id)
    gallery_form = GalleryForm(request.POST, request.FILES, movie=movie)
    if gallery_form.is_valid():
        for image in gallery_form.cleaned_data["images"]:
            MovieImage.objects.create(movie=movie, image=image)
        count = len(gallery_form.cleaned_data["images"])
        messages.success(request, ngettext("%(count)s image added to the gallery.", "%(count)s images added to the gallery.",
                                           count) % {"count": count})
        return redirect(reverse("movies:edit", args=[movie.id]) + "#gallery")
    # Show the Edit page again with the gallery error
    return render_edit_page(request, movie, MovieForm(instance=movie), gallery_form)


@login_required
@permission_required("movies.change_movie", raise_exception=True)
@require_POST
def remove_gallery_image(request: HttpRequest, image_id: int) -> HttpResponse:
    picture = get_object_or_404(MovieImage, id=image_id)
    movie_id = picture.movie_id
    picture.image.delete(save=False)
    picture.delete()
    messages.success(request, _("The image was removed from the gallery."))
    return redirect(reverse("movies:edit", args=[movie_id]) + "#gallery")


@login_required
@permission_required("movies.delete_movie", raise_exception=True)
def delete_movie(request: HttpRequest, movie_id: int) -> HttpResponse:
    """GET: the confirmation page.  POST: delete the movie (its reviews and gallery go with it: CASCADE)."""
    movie = get_object_or_404(Movie, id=movie_id)
    if request.method == "POST":
        title = movie.title
        delete_movie_files(movie)
        movie.delete()
        messages.success(request, _("“%(title)s” was deleted.") % {"title": title})
        return redirect("movies:all")
    return render(request, "movies/movie_delete.html", {"movie": movie})


# ---------------------------------------------------------------- reviews: edit / delete, and moderation
@login_required
def edit_review(request: HttpRequest, review_id: int) -> HttpResponse:
    review = get_object_or_404(Review.objects.select_related("movie", "user"), id=review_id)
    if not review.can_edit(request.user):              # the author, or user.has_perm("movies.change_review")
        raise PermissionDenied
    form = ReviewForm(request.POST or None, instance=review)
    if request.method == "POST" and form.is_valid():
        form.save()
        refresh_review_summary(review.movie)
        messages.success(request, _("The review was updated."))
        return redirect(safe_next(request, reverse("movies:detail", args=[review.movie_id]) + "#reviews"))
    return render(request, "movies/review_form.html", {"form": form, "review": review,
                                                       "next": request.GET.get("next", "")})


@login_required
def delete_review(request: HttpRequest, review_id: int) -> HttpResponse:
    """GET: the confirmation page.  POST: delete the review."""
    review = get_object_or_404(Review.objects.select_related("movie", "user"), id=review_id)
    if not review.can_delete(request.user):            # the author, or user.has_perm("movies.delete_review")
        raise PermissionDenied
    if request.method != "POST":
        return render(request, "movies/review_delete.html", {"review": review, "next": request.GET.get("next", "")})
    movie = review.movie
    review.delete()
    refresh_review_summary(movie)
    movie_id = movie.id
    messages.success(request, _("The review was deleted."))
    return redirect(safe_next(request, reverse("movies:detail", args=[movie_id]) + "#reviews"))


@login_required
@permission_required("movies.view_review", raise_exception=True)
def moderate_reviews(request: HttpRequest) -> HttpResponse:
    """All the reviews, the newest first, with filters by score and movie (for Moderators)."""
    reviews = Review.objects.select_related("movie", "user")
    score = request.GET.get("score", "")
    movie_id = request.GET.get("movie", "")
    if score in {"1", "2", "3", "4", "5"}:
        reviews = reviews.filter(score=int(score))
    if movie_id.isdigit():
        reviews = reviews.filter(movie_id=int(movie_id))
    stats = Review.objects.aggregate(total=Count("id"), average=Avg("score"), highest=Max("score"))
    return render(request, "movies/moderate_reviews.html", {
        "page_obj": paginate(request, reviews), "stats": stats, "score": score, "movie_id": movie_id,
        "movies": Movie.objects.order_by("title").only("id", "title"),
    })
