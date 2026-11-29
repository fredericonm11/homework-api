import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import exceptions
from rest_framework.authtoken.models import Token

from homework.authentication import ProfileTokenAuthentication
from homework.models import User
from homework.services import Role, register_user

from .factories import PASSWORD


def make_token(role: Role) -> Token:
    user = register_user(username=f"{role}-user", password=PASSWORD, role=role)
    return Token.objects.create(user=user)


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.STUDENT, Role.TEACHER])
def test_authenticate_and_role_checks_take_one_query(role):
    token = make_token(role)

    with CaptureQueriesContext(connection) as queries:
        user, auth = ProfileTokenAuthentication().authenticate_credentials(token.key)
        is_student, is_teacher = user.is_student, user.is_teacher

    assert len(queries) == 1
    assert auth == token
    assert (is_student, is_teacher) == (role == Role.STUDENT, role == Role.TEACHER)


@pytest.mark.django_db
def test_invalid_token_is_rejected():
    with pytest.raises(exceptions.AuthenticationFailed):
        ProfileTokenAuthentication().authenticate_credentials("not-a-real-token")


@pytest.mark.django_db
def test_inactive_user_is_rejected():
    token = make_token(Role.STUDENT)
    User.objects.filter(pk=token.user_id).update(is_active=False)

    with pytest.raises(exceptions.AuthenticationFailed):
        ProfileTokenAuthentication().authenticate_credentials(token.key)
