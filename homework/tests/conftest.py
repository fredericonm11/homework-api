from collections.abc import Callable

import pytest
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from homework.models import Student, Teacher, User
from homework.services import Role, register_user

from .factories import PASSWORD


@pytest.fixture(autouse=True)
def fast_password_hashing(settings):
    """Use a cheap hasher in tests.

    The real PBKDF2 hasher takes ~0.2s per password by design (to slow down cracking);
    tests hash on every registration and login, so it dominated the suite's runtime.
    """
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def make_student(db) -> Callable[..., Student]:
    def make(username: str = "student", **names: str) -> Student:
        user = register_user(username=username, password=PASSWORD, role=Role.STUDENT, **names)
        return user.student_profile

    return make


@pytest.fixture
def make_teacher(db) -> Callable[..., Teacher]:
    def make(username: str = "teacher", **names: str) -> Teacher:
        user = register_user(username=username, password=PASSWORD, role=Role.TEACHER, **names)
        return user.teacher_profile

    return make


@pytest.fixture
def client_for() -> Callable[[User], APIClient]:
    """An API client authenticated as the given user.

    Uses a real token (not force_authenticate) so requests go through the same
    authentication as production.
    """

    def make(user: User) -> APIClient:
        token, _ = Token.objects.get_or_create(user=user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return client

    return make
