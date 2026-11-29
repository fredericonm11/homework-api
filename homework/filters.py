from datetime import date, datetime, time, timedelta

import django_filters
from django import forms
from django.db.models import Q, QuerySet, Value
from django.db.models.functions import Concat
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field

from .models import Grade, Submission

UNGRADED = "UNGRADED"


class MultipleCharField(forms.Field):
    """Form field holding every value of a repeated query parameter, as a list of strings."""

    widget = forms.MultipleHiddenInput  # reads all values (?x=a&x=b), not just the last

    def to_python(self, value: list[str] | None) -> list[str]:
        return [item.strip() for item in value or [] if item.strip()]


@extend_schema_field(OpenApiTypes.STR)  # documents it as an array of strings, not of choices
class MultiCharFilter(django_filters.MultipleChoiceFilter):
    """Free-text filter taking several values and matching any of them.

    `?assignment=essay&assignment=quiz` -> name contains "essay" OR name contains "quiz".
    Built on MultipleChoiceFilter for its OR-ing and its docs (a repeated parameter), with a
    field that accepts any text instead of a fixed list of choices.
    """

    field_class = MultipleCharField

    def __init__(self, *args, **kwargs) -> None:
        kwargs.setdefault("distinct", False)  # no to-many joins, so DISTINCT is pure cost
        super().__init__(*args, **kwargs)


class SubmissionFilter(django_filters.FilterSet):
    """Filters shared by the teacher and student submission lists."""

    assignment = MultiCharFilter(
        field_name="assignment__name",
        lookup_expr="icontains",
        help_text="Assignment name contains this text (case-insensitive). Repeat to match any.",
    )

    class Meta:
        model = Submission
        fields: list[str] = []


class TeacherSubmissionFilterForm(forms.Form):
    def clean(self) -> dict:
        cleaned = super().clean() or {}
        start, end = cleaned.get("submitted_from"), cleaned.get("submitted_to")
        if start and end and start > end:
            raise forms.ValidationError("submitted_from must be on or before submitted_to.")
        return cleaned


def _start_of_day(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


class TeacherSubmissionFilter(SubmissionFilter):
    """Teacher overview: assignment name, submission date range and student name."""

    submitted_from = django_filters.DateFilter(
        method="filter_submitted_from",
        help_text="Submitted on or after this date (YYYY-MM-DD).",
    )
    submitted_to = django_filters.DateFilter(
        method="filter_submitted_to",
        help_text="Submitted on or before this date (YYYY-MM-DD), inclusive.",
    )
    student = MultiCharFilter(
        method="filter_student",
        help_text=(
            "Student's first name, last name, full name or username contains this text. "
            "Repeat to match any."
        ),
    )

    class Meta(SubmissionFilter.Meta):
        form = TeacherSubmissionFilterForm

    # Compare against datetimes (not `submitted_at__date`) so the submitted_at index is used.
    def filter_submitted_from(self, queryset: QuerySet, name: str, value: date) -> QuerySet:
        return queryset.filter(submitted_at__gte=_start_of_day(value))

    def filter_submitted_to(self, queryset: QuerySet, name: str, value: date) -> QuerySet:
        return queryset.filter(submitted_at__lt=_start_of_day(value + timedelta(days=1)))

    def filter_student(self, queryset: QuerySet, name: str, values: list[str]) -> QuerySet:
        if not values:
            return queryset
        match_any = Q()
        for value in values:
            match_any |= Q(student_full_name__icontains=value)
            match_any |= Q(student__user__username__icontains=value)
        return queryset.annotate(
            student_full_name=Concat(
                "student__user__first_name", Value(" "), "student__user__last_name"
            )
        ).filter(match_any)


class StudentSubmissionFilter(SubmissionFilter):
    """A student's own submissions: grade (including "ungraded") and assignment name."""

    grade = django_filters.MultipleChoiceFilter(
        choices=[*Grade.choices, (UNGRADED, "Ungraded")],
        method="filter_grade",
        help_text=(
            "A-F, INCOMPLETE, or UNGRADED for submissions not graded yet. Repeat to match any."
        ),
    )

    def filter_grade(self, queryset: QuerySet, name: str, values: list[str]) -> QuerySet:
        if not values:
            return queryset
        # UNGRADED isn't a stored value: it means "no grade", i.e. NULL.
        match_any = Q(grade__in=[value for value in values if value != UNGRADED])
        if UNGRADED in values:
            match_any |= Q(grade__isnull=True)
        return queryset.filter(match_any)
