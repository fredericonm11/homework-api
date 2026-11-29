from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from homework.models import Assignment, Submission
from homework.services import Role, register_user

from .factories import PASSWORD

LIST_URL = reverse("assignment-list")


def detail_url(assignment: Assignment) -> str:
    return reverse("assignment-detail", args=[assignment.pk])


@pytest.fixture
def teacher(make_teacher):
    return make_teacher("grace", first_name="Grace", last_name="Hopper")


@pytest.fixture
def student(make_student):
    return make_student("ada")


@pytest.fixture
def assignment(teacher):
    return Assignment.objects.create(name="Essay 1", created_by=teacher)


# --- list ---------------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.STUDENT, Role.TEACHER])
def test_any_logged_in_user_can_list_assignments(client_for, assignment, role):
    # A fresh user, so in the teacher case the caller isn't the assignment's creator.
    caller = register_user(username="caller", password=PASSWORD, role=role)

    response = client_for(caller).get(LIST_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["results"][0] == {
        "id": assignment.pk,
        "name": "Essay 1",
        "description": "",
        "due_date": None,
        "created_by": {"id": assignment.created_by_id, "name": "Grace Hopper"},
        "created_at": body["results"][0]["created_at"],
    }


@pytest.mark.django_db
def test_list_requires_authentication(assignment):
    response = APIClient().get(LIST_URL)

    assert response.status_code == 401


# --- create -------------------------------------------------------------------------------


@pytest.mark.django_db
def test_teacher_can_create_assignment(client_for, teacher):
    due = timezone.now() + timedelta(days=7)

    response = client_for(teacher.user).post(
        LIST_URL, {"name": "Essay 2", "description": "500 words", "due_date": due.isoformat()}
    )

    assert response.status_code == 201
    created = Assignment.objects.get(pk=response.json()["id"])
    assert created.name == "Essay 2"
    assert created.created_by == teacher
    assert created.due_date == due


@pytest.mark.django_db
def test_created_by_cannot_be_set_by_client(client_for, teacher, make_teacher):
    other = make_teacher("other")

    response = client_for(teacher.user).post(LIST_URL, {"name": "Essay 2", "created_by": other.pk})

    assert response.status_code == 201
    assert Assignment.objects.get(pk=response.json()["id"]).created_by == teacher


@pytest.mark.django_db
def test_student_cannot_create_assignment(client_for, student):
    response = client_for(student.user).post(LIST_URL, {"name": "Essay 2"})

    assert response.status_code == 403
    assert not Assignment.objects.exists()


# --- delete -------------------------------------------------------------------------------


@pytest.mark.django_db
def test_creator_can_delete_assignment(client_for, assignment):
    response = client_for(assignment.created_by.user).delete(detail_url(assignment))

    assert response.status_code == 204
    assert not Assignment.objects.exists()


@pytest.mark.django_db
def test_other_teacher_cannot_delete_assignment(client_for, assignment, make_teacher):
    response = client_for(make_teacher("other").user).delete(detail_url(assignment))

    assert response.status_code == 403
    assert Assignment.objects.exists()


@pytest.mark.django_db
def test_student_cannot_delete_assignment(client_for, assignment, student):
    response = client_for(student.user).delete(detail_url(assignment))

    assert response.status_code == 403
    assert Assignment.objects.exists()


@pytest.mark.django_db
def test_assignment_with_submissions_cannot_be_deleted(client_for, assignment, student):
    Submission.objects.create(assignment=assignment, student=student, content="My essay")

    response = client_for(assignment.created_by.user).delete(detail_url(assignment))

    assert response.status_code == 409
    assert Assignment.objects.exists()


@pytest.mark.django_db
def test_delete_missing_assignment_returns_404(client_for, teacher):
    response = client_for(teacher.user).delete(reverse("assignment-detail", args=[999]))

    assert response.status_code == 404
