"""Business logic that spans more than one model."""

from enum import StrEnum

from django.db import transaction

from .models import Student, Teacher, User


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
