"""The movies forms: Django builds the fields, checks the input, and shows a message under any field that needs fixing."""

from datetime import date

from django import forms

from main.validators import check_image_size
from movies.models import FIRST_FILM_YEAR, GALLERY_MAX_IMAGES, Movie, Review
from django.utils.translation import gettext_lazy as _

TRAILER_MAX_MB = 200


class MovieFilterForm(forms.Form):
    """The search and filters on All Movies (sent with GET, so they stay in the URL and in the boxes).
    Many categories and age ratings can be ticked together: ?category=action&category=scifi"""

    SORTS = [("newest", _("Newest first")), ("top", _("Top rated")), ("highest", _("Highest single score")),
             ("reviews", _("Most reviewed")), ("favorites", _("Most favorited")), ("title", _("Title A-Z"))]
    MIN_SCORES = [("", _("Any score")), ("3", _("3+ stars")), ("4", _("4+ stars")), ("4.5", _("4.5+ stars"))]

    q = forms.CharField(required=False, max_length=150, label=_("Title"),
                        widget=forms.TextInput(attrs={"placeholder": _("Search by title, e.g. night")}))
    category = forms.MultipleChoiceField(required=False, label=_("Categories"), choices=Movie.Category.choices,
                                         widget=forms.CheckboxSelectMultiple)
    age_rating = forms.MultipleChoiceField(required=False, label=_("Age ratings"), choices=Movie.AgeRating.choices,
                                           widget=forms.CheckboxSelectMultiple)
    min_score = forms.ChoiceField(required=False, label=_("Average score"), choices=MIN_SCORES)
    sort = forms.ChoiceField(required=False, label=_("Sort by"), choices=SORTS)


class MovieForm(forms.ModelForm):
    class Meta:
        model = Movie
        fields = ["title", "description", "release_year", "category", "age_rating", "cast", "featured_image", "trailer_url", "trailer_file"]
        labels = {
            "title": _("Title"),
            "description": "Description",
            "release_year": _("Release Year"),
            "category": "Category",
            "age_rating": _("Age Rating"),
            "cast": "Cast",
            "featured_image": _("Featured Image"),
            "trailer_url": _("Trailer: YouTube link"),
            "trailer_file": _("Trailer: video file"),
        }
        help_texts = {
            "trailer_url": _("Paste a YouTube link of the trailer."),
            "trailer_file": f"Or upload your own video (MP4 or WebM, up to {TRAILER_MAX_MB} MB). The file is used before the link.",
        }
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": _("e.g. Inception")}),
            "description": forms.Textarea(attrs={"rows": 5, "placeholder": _("A short summary of the movie")}),
            "release_year": forms.NumberInput(attrs={"placeholder": "e.g. 2010"}),
            "trailer_url": forms.URLInput(attrs={"placeholder": _("https://youtu.be/...")}),
            # ManyToMany: a checkbox for every actor, the visitor can tick many
            "cast": forms.CheckboxSelectMultiple,
            # FileInput (not ClearableFileInput): on Edit, no new file keeps the old image
            "featured_image": forms.FileInput(attrs={"accept": "image/*"}),
            # ClearableFileInput: shows the current video with a "Clear" box to remove it
            "trailer_file": forms.ClearableFileInput(attrs={"accept": "video/mp4,video/webm,video/quicktime,.mp4,.webm,.mov,.m4v"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = [("", "Choose a category")] + Movie.Category.choices
        self.fields["age_rating"].choices = [("", "Choose an age rating")] + Movie.AgeRating.choices

    def clean_title(self) -> str:
        title = self.cleaned_data["title"].strip()
        if len(title) < 2:
            raise forms.ValidationError(_("The title must be at least 2 characters."))
        same = Movie.objects.filter(title__iexact=title)
        if self.instance.pk:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise forms.ValidationError(_("A movie with this title is already on the site."))
        return title

    def clean_description(self) -> str:
        description = self.cleaned_data["description"].strip()
        if len(description.split()) < 5:
            raise forms.ValidationError(_("Write at least 5 words about the movie."))
        return description

    def clean_release_year(self) -> int:
        year = self.cleaned_data["release_year"]
        latest = date.today().year + 2
        if not FIRST_FILM_YEAR <= year <= latest:
            raise forms.ValidationError(f"Enter a year between {FIRST_FILM_YEAR} and {latest}.")
        return year

    def clean_featured_image(self):
        return check_image_size(self.cleaned_data.get("featured_image"))

    def clean_trailer_url(self) -> str:
        url = self.cleaned_data.get("trailer_url", "").strip()
        if url and Movie(trailer_url=url).youtube_id == "":
            raise forms.ValidationError(_("Enter a YouTube link, e.g. https://youtu.be/zSWdZVtXT7E"))
        return url

    def clean_trailer_file(self):
        video = self.cleaned_data.get("trailer_file")
        # Only a new upload has content_type (no new file on Edit = the old video stays)
        if video and hasattr(video, "content_type"):
            if video.size > TRAILER_MAX_MB * 1024 * 1024:
                raise forms.ValidationError(_("The video is too big (max %(mb)s MB).") % {"mb": TRAILER_MAX_MB})
            if not video.content_type.startswith("video/"):
                raise forms.ValidationError(_("Choose a video file (MP4 or WebM)."))
        return video


class MultipleImageInput(forms.ClearableFileInput):
    """A file box that lets the visitor choose many images at once."""
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """Checks every chosen file with ImageField's checks (it must be a real image)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleImageInput(attrs={"accept": "image/*"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        one = super().clean
        if not data:
            raise forms.ValidationError(_("Choose at least one image."), code="required")
        if isinstance(data, (list, tuple)):
            return [one(item, initial) for item in data]
        return [one(data, initial)]


class GalleryForm(forms.Form):
    """Add images to a movie's gallery (on Edit Movie). A gallery holds up to GALLERY_MAX_IMAGES images."""

    images = MultipleImageField(label=_("Add gallery images"))

    def __init__(self, *args, movie=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.movie = movie

    def clean_images(self):
        images = self.cleaned_data["images"]
        for image in images:
            check_image_size(image)
        free = GALLERY_MAX_IMAGES - self.movie.gallery.count()
        if len(images) > free:
            if free <= 0:
                raise forms.ValidationError(_("The gallery is full (%(max)s images). Remove an image first.") % {"max": GALLERY_MAX_IMAGES})
            raise forms.ValidationError(
                f"A gallery holds up to {GALLERY_MAX_IMAGES} images. You can add {free} more.")
        return images


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["score", "text"]       # the movie is set in the view
        labels = {"score": "Your Score", "text": "Your Review"}
        widgets = {
            "score": forms.RadioSelect,
            "text": forms.Textarea(attrs={"rows": 4, "placeholder": _("What did you think of the movie?")}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Without the empty "---------" choice: the visitor must pick a score
        self.fields["score"].choices = Review.Score.choices

    def clean_text(self) -> str:
        text = self.cleaned_data["text"].strip()
        if len(text) < 10:
            raise forms.ValidationError(_("The review must be at least 10 characters."))
        return text
