"""Business logic that spans more than one model."""

from enum import StrEnum

from django.db import transaction
from django.utils import timezone

from .models import Grade, Student, Submission, Teacher, User


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"


def get_roles(user: User) -> list[Role]:
    """Return every role the user has.

    Usually one, but an admin can give a user both profiles (e.g. a teaching assistant),
    and accounts without a profile (e.g. superusers) have none.
    """
    roles = []
    if user.is_student:
        roles.append(Role.STUDENT)
    if user.is_teacher:
        roles.append(Role.TEACHER)
    return roles


@transaction.atomic
def register_user(
    *, username: str, password: str, role: Role, first_name: str = "", last_name: str = ""
) -> User:
    """Create a user and its role profile together, so no account exists without a role."""
    user = User.objects.create_user(
        username=username, password=password, first_name=first_name, last_name=last_name
    )
    profile_model = Teacher if role == Role.TEACHER else Student
    profile_model.objects.create(user=user)
    return user


def grade_submission(
    submission: Submission,
    *,
    teacher: Teacher,
    grade: Grade | None = None,
    teacher_notes: str | None = None,
) -> Submission:
    """Apply a teacher's grade and/or notes.

    Setting a grade (including re-grading) records who graded it and when. Editing only the
    notes leaves the grading record alone, so notes can be added before or after grading.
    """
    update_fields: list[str] = []
    if grade is not None:
        submission.grade = grade
        submission.graded_at = timezone.now()
        submission.graded_by = teacher
        update_fields += ["grade", "graded_at", "graded_by"]
    if teacher_notes is not None:
        submission.teacher_notes = teacher_notes
        update_fields.append("teacher_notes")
    if update_fields:
        submission.save(update_fields=update_fields)
    return submission
