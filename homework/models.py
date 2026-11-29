from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import F, Q


class User(AbstractUser):
    """Login account. Roles come from the Student/Teacher profiles linked to it."""

    # Reverse one-to-one accessors added by Student/Teacher. Annotations only (no DB
    # fields), declared so type checkers know they exist. Missing profiles raise
    # RelatedObjectDoesNotExist; check is_student / is_teacher first.
    student_profile: "Student"
    teacher_profile: "Teacher"

    @property
    def is_student(self) -> bool:
        return hasattr(self, "student_profile")

    @property
    def is_teacher(self) -> bool:
        return hasattr(self, "teacher_profile")


class Student(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_profile"
    )

    def __str__(self) -> str:
        return self.user.get_full_name() or self.user.username


class Teacher(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="teacher_profile"
    )

    def __str__(self) -> str:
        return self.user.get_full_name() or self.user.username


class Assignment(models.Model):
    name = models.CharField(max_length=200, db_index=True)
    description = models.TextField(blank=True)
    due_date = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(Teacher, on_delete=models.PROTECT, related_name="assignments")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name


class Grade(models.TextChoices):
    A = "A", "A"
    B = "B", "B"
    C = "C", "C"
    D = "D", "D"
    F = "F", "F"
    INCOMPLETE = "INCOMPLETE", "Incomplete"


class Submission(models.Model):
    """A student's homework for one assignment. A null grade means "ungraded"."""

    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="submissions")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="submissions")
    content = models.TextField()
    submitted_at = models.DateTimeField(auto_now_add=True)

    # NULL (not "") means ungraded, so the grading-consistency constraint can use IS NULL.
    grade = models.CharField(  # noqa: DJ001
        max_length=10, choices=Grade.choices, null=True, blank=True
    )
    teacher_notes = models.TextField(blank=True)
    graded_at = models.DateTimeField(null=True, blank=True)
    graded_by = models.ForeignKey(
        Teacher,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="graded_submissions",
    )

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["assignment", "student"], name="one_submission_per_student_assignment"
            ),
            models.CheckConstraint(
                condition=Q(grade__isnull=True) | Q(grade__in=Grade.values),
                name="submission_grade_valid",
            ),
            # Grading fields are all set together or all empty: no half-graded rows.
            models.CheckConstraint(
                condition=(
                    Q(grade__isnull=True, graded_at__isnull=True, graded_by__isnull=True)
                    | Q(grade__isnull=False, graded_at__isnull=False, graded_by__isnull=False)
                ),
                name="submission_grading_fields_consistent",
            ),
            models.CheckConstraint(
                condition=Q(graded_at__isnull=True) | Q(graded_at__gte=F("submitted_at")),
                name="submission_graded_after_submitted",
            ),
        ]
        indexes = [
            # Teacher overview: date-range filter and default ordering.
            models.Index(fields=["submitted_at"], name="submission_submitted_at_idx"),
            # Student view: "my submissions filtered by grade".
            models.Index(fields=["student", "grade"], name="submission_student_grade_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.student} – {self.assignment}"

    @property
    def is_graded(self) -> bool:
        return self.grade is not None
