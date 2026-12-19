"""Schedule a movie's showtimes from its Edit Movie page (bookings.add_showtime / bookings.delete_showtime).

The team picks a hall (every hall belongs to a cinema and has an experience: Standard, IMAX or Suites), a first day,
one or more start times, and how many days to repeat them. Rules:
- no showing in the past, and at most MAX_DAYS_AHEAD days ahead
- two showings in the same hall must be at least HALL_GAP apart (the movie, the ads and cleaning the hall)
- a showing with sold or held seats can't be deleted (cancel its bookings first, from the Admin panel)
Customers see the showtimes of the next 7 days (DAYS_AHEAD in bookings/views.py).
"""

import re
from datetime import datetime, time, timedelta

from django import forms
from django.db.models import Count
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.functional import lazy
from django.utils.translation import gettext_lazy as _, gettext, ngettext

from bookings.layouts import EXPERIENCES, capacity
from bookings.models import Hall, Showtime
from main.templatetags import translate_db

HALL_GAP = timedelta(hours=2, minutes=30)
MAX_DAYS_AHEAD = 60
MAX_REPEAT_DAYS = 14
MAX_TIMES_PER_DAY = 6
TIME = re.compile(r"^([01]?\d|2[0-3])[:.]([0-5]\d)$")


def hall_choices():
    """The halls grouped by cinema, for a <select> with <optgroup>s."""
    groups = {}
    for hall in Hall.objects.select_related("cinema").order_by("cinema__name", "name"):
        label = f"{translate_db.tr(hall.cinema.area)} · {translate_db.tr(hall.name)} · {hall.get_experience_display()}"
        groups.setdefault(translate_db.tr(hall.cinema.name), []).append((hall.id, label))
    return [("", _("Choose a hall"))] + list(groups.items())


class ScheduleForm(forms.Form):
    hall = forms.TypedChoiceField(label=_("Cinema and hall"), coerce=int)
    first_day = forms.DateField(label=_("First day"), widget=forms.DateInput(attrs={"type": "date"}))
    times = forms.CharField(label=_("Start times"), max_length=60,
                            help_text=_("One or more, separated by commas, for example 16:45, 19:30, 22:15"),
                            widget=forms.TextInput(attrs={"placeholder": "16:45, 19:30, 22:15", "dir": "ltr",
                                                          "inputmode": "numeric", "autocomplete": "off"}))
    days = forms.IntegerField(label=_("Repeat for (days)"), min_value=1, max_value=MAX_REPEAT_DAYS, initial=1,
                              # lazy: translated when the page is shown, in the visitor's language
                              help_text=lazy(lambda: gettext("1 = only the first day. Up to %(days)s days.")
                                             % {"days": MAX_REPEAT_DAYS}, str)())

    def __init__(self, *args, movie=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.movie = movie
        self.fields["hall"].choices = hall_choices()
        today = timezone.localdate()
        self.fields["first_day"].initial = today
        self.fields["first_day"].widget.attrs.update(min=today.isoformat(),
                                                     max=(today + timedelta(days=MAX_DAYS_AHEAD)).isoformat())

    def clean_hall(self):
        hall = Hall.objects.select_related("cinema").filter(id=self.cleaned_data["hall"]).first()
        if hall is None:
            raise forms.ValidationError(gettext("Choose a hall."))
        return hall

    def clean_times(self):
        found = []
        for text in re.split(r"[,\s،]+", self.cleaned_data["times"].strip()):
            if not text:
                continue
            match = TIME.match(text)
            if not match:
                raise forms.ValidationError(gettext("“%(time)s” is not a time. Write it like 19:30.") % {"time": text})
            found.append(time(int(match.group(1)), int(match.group(2))))
        found = sorted(set(found))
        if not found:
            raise forms.ValidationError(gettext("Write at least one start time."))
        if len(found) > MAX_TIMES_PER_DAY:
            raise forms.ValidationError(gettext("At most %(count)s times a day.") % {"count": MAX_TIMES_PER_DAY})
        return found

    def clean(self):
        data = super().clean()
        hall, first_day, times, days = (data.get(k) for k in ("hall", "first_day", "times", "days"))
        if not (hall and first_day and times and days):
            return data
        now = timezone.now()
        last_allowed = timezone.localdate() + timedelta(days=MAX_DAYS_AHEAD)
        if first_day + timedelta(days=days - 1) > last_allowed:
            raise forms.ValidationError(gettext("Showtimes can be added up to %(days)s days ahead.")
                                        % {"days": MAX_DAYS_AHEAD})

        starts = [timezone.make_aware(datetime.combine(first_day + timedelta(days=offset), start))
                  for offset in range(days) for start in times]
        past = [start for start in starts if start <= now]
        if past:
            raise forms.ValidationError(gettext("%(when)s is in the past.") % {"when": self.when(past[0])})

        # the new showings must be HALL_GAP apart from each other ...
        for before, after in zip(starts, starts[1:]):
            if after - before < HALL_GAP:
                raise forms.ValidationError(
                    gettext("%(first)s and %(second)s are too close: the hall needs %(gap)s between two showings.")
                    % {"first": self.when(before, short=True), "second": self.when(after, short=True),
                       "gap": self.gap_text()})
        # ... and from the showings already in the hall
        clashes = Showtime.objects.filter(hall=hall, starts_at__gt=starts[0] - HALL_GAP,
                                          starts_at__lt=starts[-1] + HALL_GAP).select_related("movie")
        for show in clashes:
            near = next((start for start in starts if abs(show.starts_at - start) < HALL_GAP), None)
            if near is not None:
                raise forms.ValidationError(
                    gettext("%(hall)s already shows %(movie)s at %(when)s: too close to %(new)s "
                            "(the hall needs %(gap)s between two showings).")
                    % {"hall": f"{translate_db.tr(hall.cinema.name)} · {translate_db.tr(hall.name)}",
                       "movie": translate_db.tr(show.movie.title), "when": self.when(show.starts_at),
                       "new": self.when(near, short=True), "gap": self.gap_text()})
        data["starts"] = starts
        return data

    @staticmethod
    def when(moment, short=False) -> str:
        local = timezone.localtime(moment)
        return date_format(local, "D j M H:i" if not short else "j M H:i")

    @staticmethod
    def gap_text() -> str:
        minutes = int(HALL_GAP.total_seconds() // 60)
        return ngettext("%(minutes)s minute", "%(minutes)s minutes", minutes) % {"minutes": minutes}

    def save(self) -> list[Showtime]:
        hall = self.cleaned_data["hall"]
        return Showtime.objects.bulk_create(
            [Showtime(movie=self.movie, hall=hall, starts_at=start) for start in self.cleaned_data["starts"]])


def upcoming_showtimes(movie):
    """The movie's coming showings, with how many seats are sold or held (they can't be deleted then)."""
    shows = list(Showtime.objects.filter(movie=movie, starts_at__gt=timezone.now())
                 .select_related("hall__cinema").annotate(sold=Count("booked_seats")).order_by("starts_at"))
    for show in shows:
        show.local_day = timezone.localtime(show.starts_at).date()
        show.seats = capacity(show.hall.experience)
        show.experience_key = show.hall.experience if show.hall.experience in EXPERIENCES else "standard"
    return shows


def panel_context(movie, user, form=None) -> dict:
    """What the Showtimes section of Edit Movie needs (nothing for a user who can't see showtimes)."""
    if not user.has_perm("bookings.view_showtime"):
        return {}
    return {
        "schedule_form": form or ScheduleForm(movie=movie),
        "upcoming": upcoming_showtimes(movie),
        "hall_gap": ScheduleForm.gap_text(),
    }
