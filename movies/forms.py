"""The movies forms: Django builds the fields, checks the input, and shows a message under any field that needs fixing."""

from django import forms

from movies.models import Movie
from django.utils.translation import gettext_lazy as _


class MovieFilterForm(forms.Form):
    """The search and filters on All Movies (sent with GET, so they stay in the URL and in the boxes).
    Many categories and age ratings can be ticked together: ?category=action&category=scifi"""

    SORTS = [("newest", _("Newest first")), ("top", _("Top rated")), ("highest", _("Highest single score")),
             ("reviews", _("Most reviewed")), ("title", _("Title A-Z"))]
    MIN_SCORES = [("", _("Any score")), ("3", _("3+ stars")), ("4", _("4+ stars")), ("4.5", _("4.5+ stars"))]

    q = forms.CharField(required=False, max_length=150, label=_("Title"),
                        widget=forms.TextInput(attrs={"placeholder": _("Search by title, e.g. night")}))
    category = forms.MultipleChoiceField(required=False, label=_("Categories"), choices=Movie.Category.choices,
                                         widget=forms.CheckboxSelectMultiple)
    age_rating = forms.MultipleChoiceField(required=False, label=_("Age ratings"), choices=Movie.AgeRating.choices,
                                           widget=forms.CheckboxSelectMultiple)
    min_score = forms.ChoiceField(required=False, label=_("Average score"), choices=MIN_SCORES)
    sort = forms.ChoiceField(required=False, label=_("Sort by"), choices=SORTS)
