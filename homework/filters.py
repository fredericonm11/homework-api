from datetime import date, datetime, time, timedelta

import django_filters
from django import forms
from django.db.models import Q, QuerySet, Value
from django.db.models.functions import Concat
from django.utils import timezone

from .models import Grade, Submission

UNGRADED = "UNGRADED"


class SubmissionFilter(django_filters.FilterSet):
    """Filters shared by the teacher and student submission lists."""

    assignment = django_filters.CharFilter(
        field_name="assignment__name",
        lookup_expr="icontains",
        help_text="Assignment name contains this text (case-insensitive).",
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
    student = django_filters.CharFilter(
        method="filter_student",
        help_text="Student's first name, last name, full name or username contains this text.",
    )

    class Meta(SubmissionFilter.Meta):
        form = TeacherSubmissionFilterForm

    # Compare against datetimes (not `submitted_at__date`) so the submitted_at index is used.
    def filter_submitted_from(self, queryset: QuerySet, name: str, value: date) -> QuerySet:
        return queryset.filter(submitted_at__gte=_start_of_day(value))

    def filter_submitted_to(self, queryset: QuerySet, name: str, value: date) -> QuerySet:
        return queryset.filter(submitted_at__lt=_start_of_day(value + timedelta(days=1)))

    def filter_student(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        return queryset.annotate(
            student_full_name=Concat(
                "student__user__first_name", Value(" "), "student__user__last_name"
            )
        ).filter(
            Q(student_full_name__icontains=value) | Q(student__user__username__icontains=value)
        )


class StudentSubmissionFilter(SubmissionFilter):
    """A student's own submissions: grade (including "ungraded") and assignment name."""

    grade = django_filters.ChoiceFilter(
        choices=[*Grade.choices, (UNGRADED, "Ungraded")],
        method="filter_grade",
        help_text="A-F, INCOMPLETE, or UNGRADED for submissions not graded yet.",
    )

    def filter_grade(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        if value == UNGRADED:
            return queryset.filter(grade__isnull=True)
        return queryset.filter(grade=value)
