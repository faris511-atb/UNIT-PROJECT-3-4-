from django import forms
from django.utils.translation import gettext_lazy as _

from bookings.models import Hall


class HallForm(forms.ModelForm):
    """Add or edit a hall of a branch. The experience (seat layout) can't change once the hall has showtimes:
    the sold seats and the tickets follow the layout."""

    class Meta:
        model = Hall
        fields = ["name", "experience"]
        labels = {"name": _("Hall name"), "experience": _("Experience")}
        help_texts = {"name": _("For example: Hall 4"),
                      "experience": _("The seat layout and prices: Standard 112 seats, IMAX 300, Suites 40.")}

    def __init__(self, *args, cinema=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cinema = cinema
        self.fields["name"].widget.attrs.update(placeholder=_("Hall 4"), autocomplete="off")
        self.locked = bool(self.instance.pk and self.instance.showtimes.exists())
        if self.locked:
            self.fields["experience"].disabled = True
            self.fields["experience"].help_text = _("This hall has showtimes, so its experience can't change.")

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        taken = Hall.objects.filter(cinema=self.cinema, name__iexact=name).exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(_("This branch already has a hall with this name."))
        return name

    def save(self, commit=True):
        hall = super().save(commit=False)
        hall.cinema = self.cinema
        if commit:
            hall.save()
        return hall


class BranchScheduleForm(forms.Form):
    """Add showtimes in the branch's own halls. The same rules as the Edit Movie page (bookings/schedule.py):
    no showing in the past, at most 60 days ahead, and 2.5 hours between two showings in the same hall."""

    movie = forms.ModelChoiceField(label=_("Movie"), queryset=None, empty_label=_("Choose a movie"))

    def __init__(self, *args, cinema=None, **kwargs):
        from bookings.schedule import ScheduleForm
        from movies.models import Movie
        super().__init__(*args, **kwargs)
        self.cinema = cinema
        self.fields["movie"].queryset = Movie.objects.order_by("title")
        # the fields and the checks of the Edit Movie form, with only this branch's halls
        self.schedule = ScheduleForm(*args, **kwargs)
        self.schedule.fields["hall"].choices = [("", _("Choose a hall"))] + [
            (hall.id, f"{hall.name} · {hall.get_experience_display()}") for hall in cinema.halls.order_by("name")]
        self.schedule.fields["hall"].label = _("Hall")
        for name, field in self.schedule.fields.items():
            self.fields[name] = field

    def clean(self):
        data = super().clean()
        movie = data.get("movie")
        self.schedule.movie = movie
        if not self.schedule.is_valid():
            for field, errors in self.schedule.errors.items():
                if field in self.errors:              # already said by this form (e.g. "This field is required")
                    continue
                for error in errors:
                    self.add_error(None if field == "__all__" else field, error)
            return data
        hall = self.schedule.cleaned_data["hall"]
        if hall.cinema_id != self.cinema.id:          # a hall of another branch, sent by hand
            self.add_error("hall", _("Choose a hall of this branch."))
        return data

    def save(self):
        return self.schedule.save()
