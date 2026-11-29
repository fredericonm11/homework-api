import pytest
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from homework.models import Student, Teacher, User
from homework.permissions import role_required
from homework.services import Role

from .factories import PASSWORD


class StudentOnlyView(APIView):
    @role_required(Role.STUDENT)
    def post(self, request):
        return Response({"ok": True})


class StudentOrTeacherView(APIView):
    @role_required(Role.STUDENT, Role.TEACHER)
    def post(self, request):
        return Response({"ok": True})


class PublicStudentOnlyView(APIView):
    """Opts out of the default IsAuthenticated, so the decorator must handle anonymous users."""

    permission_classes = [AllowAny]

    @role_required(Role.STUDENT)
    def post(self, request):
        return Response({"ok": True})


def make_user(*profile_models) -> User:
    user = User.objects.create_user(username="u", password=PASSWORD)
    for profile_model in profile_models:
        profile_model.objects.create(user=user)
    return User.objects.get(pk=user.pk)  # fresh instance, no cached profile lookups


def call(view_class, user=None):
    request = APIRequestFactory().post("/")
    if user is not None:
        force_authenticate(request, user=user)
    return view_class.as_view()(request)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("profiles", "expected_status"),
    [
        ([Student], 200),
        ([Teacher], 403),
        ([Student, Teacher], 200),
        ([], 403),  # e.g. a superuser without a profile
    ],
)
def test_role_required_student(profiles, expected_status):
    response = call(StudentOnlyView, make_user(*profiles))

    assert response.status_code == expected_status


@pytest.mark.django_db
def test_role_required_rejection_explains_required_role():
    response = call(StudentOnlyView, make_user(Teacher))

    assert response.data["detail"] == "Only a student can perform this action."


@pytest.mark.django_db
@pytest.mark.parametrize("profile_model", [Student, Teacher])
def test_role_required_accepts_any_listed_role(profile_model):
    response = call(StudentOrTeacherView, make_user(profile_model))

    assert response.status_code == 200


def test_role_required_rejects_anonymous_user():
    response = call(PublicStudentOnlyView)

    assert response.status_code == 401


def test_role_required_needs_a_role():
    with pytest.raises(ValueError):
        role_required()
