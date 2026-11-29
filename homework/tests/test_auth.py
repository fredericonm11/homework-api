from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from homework.models import Student, Teacher, User
from homework.services import Role, get_roles, register_user

from .factories import PASSWORD


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def register_payload(**overrides) -> dict:
    return {
        "username": "ada",
        "password": PASSWORD,
        "first_name": "Ada",
        "last_name": "Lovelace",
        "role": "student",
    } | overrides


# --- services -----------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("role", "profile_model"), [(Role.STUDENT, Student), (Role.TEACHER, Teacher)]
)
def test_register_user_creates_matching_profile(role, profile_model):
    user = register_user(username="ada", password=PASSWORD, role=role)

    assert profile_model.objects.filter(user=user).exists()
    assert get_roles(user) == [role]
    assert user.check_password(PASSWORD)


@pytest.mark.django_db
def test_user_without_profile_has_no_roles():
    user = User.objects.create_user(username="admin", password=PASSWORD)

    assert get_roles(user) == []
    assert not user.is_student
    assert not user.is_teacher


@pytest.mark.django_db
def test_user_with_both_profiles_has_both_roles(client):
    user = register_user(username="ta", password=PASSWORD, role=Role.STUDENT)
    Teacher.objects.create(user=user)
    user.refresh_from_db()  # drop the cached "no teacher profile" result

    assert get_roles(user) == [Role.STUDENT, Role.TEACHER]
    assert user.is_student
    assert user.is_teacher

    response = client.post(reverse("auth-login"), {"username": "ta", "password": PASSWORD})
    assert response.json()["user"]["roles"] == ["student", "teacher"]


# --- register endpoint --------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["student", "teacher"])
def test_register_returns_token_and_user(client, role):
    response = client.post(reverse("auth-register"), register_payload(role=role))

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["username"] == "ada"
    assert body["user"]["roles"] == [role]
    assert "password" not in body["user"]
    assert Token.objects.get(user__username="ada").key == body["token"]
    assert User.objects.get(username="ada").last_login is not None


@pytest.mark.django_db
def test_register_rejects_duplicate_username(client):
    client.post(reverse("auth-register"), register_payload())

    response = client.post(reverse("auth-register"), register_payload(role="teacher"))

    assert response.status_code == 400
    assert "username" in response.json()


@pytest.mark.django_db
def test_register_rejects_unknown_role(client):
    response = client.post(reverse("auth-register"), register_payload(role="principal"))

    assert response.status_code == 400
    assert "role" in response.json()
    assert not User.objects.exists()


@pytest.mark.django_db
def test_register_rejects_weak_password(client):
    response = client.post(reverse("auth-register"), register_payload(password="123"))

    assert response.status_code == 400
    assert "password" in response.json()
    assert not User.objects.exists()


# --- login -------------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["student", "teacher"])
def test_login_returns_same_token_as_register(client, role):
    token = client.post(reverse("auth-register"), register_payload(role=role)).json()["token"]

    response = client.post(reverse("auth-login"), {"username": "ada", "password": PASSWORD})

    assert response.status_code == 200
    assert response.json()["token"] == token
    assert response.json()["user"]["roles"] == [role]


@pytest.mark.django_db
def test_login_rejects_wrong_password(client):
    client.post(reverse("auth-register"), register_payload())

    User.objects.filter(username="ada").update(last_login=None)

    response = client.post(reverse("auth-login"), {"username": "ada", "password": "wrong"})

    assert response.status_code == 400
    assert User.objects.get(username="ada").last_login is None


@pytest.mark.django_db
def test_login_updates_last_login(client):
    client.post(reverse("auth-register"), register_payload())
    earlier = timezone.now() - timedelta(days=1)
    User.objects.filter(username="ada").update(last_login=earlier)

    client.post(reverse("auth-login"), {"username": "ada", "password": PASSWORD})

    last_login = User.objects.get(username="ada").last_login
    assert last_login is not None
    assert last_login > earlier
