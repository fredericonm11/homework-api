from datetime import UTC, datetime

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from homework.models import Assignment, Grade, Submission
from homework.services import grade_submission

LIST_URL = reverse("submission-list")
MINE_URL = reverse("submission-mine")


def detail_url(submission: Submission) -> str:
    return reverse("submission-detail", args=[submission.pk])


def ids(response) -> set[int]:
    return {item["id"] for item in response.json()["results"]}


@pytest.fixture
def teacher(make_teacher):
    return make_teacher("grace", first_name="Grace", last_name="Hopper")


@pytest.fixture
def student(make_student):
    return make_student("ada", first_name="Ada", last_name="Lovelace")


@pytest.fixture
def assignment(teacher):
    return Assignment.objects.create(name="Essay 1", created_by=teacher)


@pytest.fixture
def make_submission(assignment, student):
    def make(*, assignment=assignment, student=student, submitted_at=None, **fields):
        submission = Submission.objects.create(
            assignment=assignment, student=student, content="My work", **fields
        )
        if submitted_at is not None:  # auto_now_add ignores values passed to create()
            Submission.objects.filter(pk=submission.pk).update(submitted_at=submitted_at)
            submission.refresh_from_db()
        return submission

    return make


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


# --- create (students) --------------------------------------------------------------------


@pytest.mark.django_db
def test_student_can_submit_homework(client_for, student, assignment):
    response = client_for(student.user).post(
        LIST_URL, {"assignment": assignment.pk, "content": "My essay"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["assignment"] == {"id": assignment.pk, "name": "Essay 1"}
    assert body["student"] == {"id": student.pk, "name": "Ada Lovelace"}
    assert body["content"] == "My essay"
    assert body["grade"] is None
    assert body["graded_at"] is None
    assert body["graded_by"] is None
    assert Submission.objects.get(pk=body["id"]).student == student


@pytest.mark.django_db
def test_student_cannot_set_teacher_or_ownership_fields(
    client_for, student, assignment, make_student, teacher
):
    other = make_student("other")

    response = client_for(student.user).post(
        LIST_URL,
        {
            "assignment": assignment.pk,
            "content": "My essay",
            "student": other.pk,
            "grade": "A",
            "teacher_notes": "Perfect!",
            "graded_by": teacher.pk,
        },
    )

    assert response.status_code == 201
    submission = Submission.objects.get(pk=response.json()["id"])
    assert submission.student == student
    assert submission.grade is None
    assert submission.teacher_notes == ""
    assert submission.graded_by is None


@pytest.mark.django_db
def test_teacher_cannot_submit_homework(client_for, teacher, assignment):
    response = client_for(teacher.user).post(
        LIST_URL, {"assignment": assignment.pk, "content": "x"}
    )

    assert response.status_code == 403
    assert not Submission.objects.exists()


@pytest.mark.django_db
def test_student_cannot_submit_same_assignment_twice(client_for, student, make_submission):
    submission = make_submission()

    response = client_for(student.user).post(
        LIST_URL, {"assignment": submission.assignment_id, "content": "Again"}
    )

    assert response.status_code == 400
    assert response.json()["assignment"] == ["You have already submitted this assignment."]
    assert Submission.objects.count() == 1


# --- teacher overview ---------------------------------------------------------------------


@pytest.mark.django_db
def test_teacher_sees_all_submissions(client_for, teacher, make_submission, make_student):
    first = make_submission()
    second = make_submission(student=make_student("bob"))

    response = client_for(teacher.user).get(LIST_URL)

    assert response.status_code == 200
    assert ids(response) == {first.pk, second.pk}


@pytest.mark.django_db
def test_student_cannot_see_overview(client_for, student):
    response = client_for(student.user).get(LIST_URL)

    assert response.status_code == 403


@pytest.mark.django_db
def test_overview_requires_authentication():
    response = APIClient().get(LIST_URL)

    assert response.status_code == 401


@pytest.mark.django_db
def test_overview_filters_by_assignment_name(client_for, teacher, make_submission):
    essay = make_submission()
    quiz = make_submission(assignment=Assignment.objects.create(name="Quiz", created_by=teacher))

    client = client_for(teacher.user)

    assert ids(client.get(LIST_URL, {"assignment": "essay"})) == {essay.pk}
    assert ids(client.get(LIST_URL, {"assignment": "QUI"})) == {quiz.pk}


@pytest.mark.django_db
def test_overview_filters_by_any_of_several_assignment_names(client_for, teacher, make_submission):
    essay = make_submission()
    quiz = make_submission(assignment=Assignment.objects.create(name="Quiz", created_by=teacher))
    make_submission(assignment=Assignment.objects.create(name="Project", created_by=teacher))

    response = client_for(teacher.user).get(LIST_URL, {"assignment": ["essay", "quiz"]})

    assert ids(response) == {essay.pk, quiz.pk}


@pytest.mark.django_db
@pytest.mark.parametrize("search", ["ada", "Lovelace", "ada love", "Ada Lovelace", "ADA"])
def test_overview_filters_by_student_name(
    client_for, teacher, make_submission, make_student, search
):
    ada = make_submission()
    make_submission(student=make_student("bob", first_name="Bob", last_name="Smith"))

    response = client_for(teacher.user).get(LIST_URL, {"student": search})

    assert ids(response) == {ada.pk}


@pytest.mark.django_db
def test_overview_filters_by_any_of_several_students(
    client_for, teacher, make_submission, make_student
):
    ada = make_submission()
    bob = make_submission(student=make_student("bob", first_name="Bob", last_name="Smith"))
    make_submission(student=make_student("cy", first_name="Cy", last_name="Young"))

    response = client_for(teacher.user).get(LIST_URL, {"student": ["lovelace", "bob smith"]})

    assert ids(response) == {ada.pk, bob.pk}


@pytest.mark.django_db
def test_overview_filters_by_date_range_inclusive(
    client_for, teacher, make_submission, make_student
):
    before = make_submission(submitted_at=utc(2026, 3, 31, 23, 59))
    first_day = make_submission(student=make_student("s2"), submitted_at=utc(2026, 4, 1, 0, 0))
    last_day = make_submission(student=make_student("s3"), submitted_at=utc(2026, 4, 30, 23, 59))
    after = make_submission(student=make_student("s4"), submitted_at=utc(2026, 5, 1, 0, 0))
    client = client_for(teacher.user)

    both = client.get(LIST_URL, {"submitted_from": "2026-04-01", "submitted_to": "2026-04-30"})
    from_only = client.get(LIST_URL, {"submitted_from": "2026-04-01"})
    to_only = client.get(LIST_URL, {"submitted_to": "2026-04-30"})

    assert ids(both) == {first_day.pk, last_day.pk}
    assert ids(from_only) == {first_day.pk, last_day.pk, after.pk}
    assert ids(to_only) == {before.pk, first_day.pk, last_day.pk}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params",
    [
        {"submitted_from": "2026-05-01", "submitted_to": "2026-04-01"},
        {"submitted_from": "not-a-date"},
    ],
)
def test_overview_rejects_invalid_date_range(client_for, teacher, params):
    response = client_for(teacher.user).get(LIST_URL, params)

    assert response.status_code == 400


@pytest.mark.django_db
def test_overview_combines_filters(client_for, teacher, make_submission, make_student):
    match = make_submission(submitted_at=utc(2026, 4, 10))
    make_submission(student=make_student("bob", first_name="Bob"), submitted_at=utc(2026, 4, 10))
    make_submission(
        assignment=Assignment.objects.create(name="Quiz", created_by=teacher),
        submitted_at=utc(2026, 4, 10),
    )

    response = client_for(teacher.user).get(
        LIST_URL,
        {"assignment": "essay", "student": "ada", "submitted_from": "2026-04-01"},
    )

    assert ids(response) == {match.pk}


# --- grading (teachers) -------------------------------------------------------------------


@pytest.mark.django_db
def test_teacher_can_grade_submission(client_for, teacher, make_submission):
    submission = make_submission()

    response = client_for(teacher.user).patch(
        detail_url(submission), {"grade": "B", "teacher_notes": "Good structure."}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["grade"] == "B"
    assert body["teacher_notes"] == "Good structure."
    assert body["graded_by"] == {"id": teacher.pk, "name": "Grace Hopper"}
    assert body["graded_at"] is not None
    submission.refresh_from_db()
    assert submission.grade == Grade.B
    assert submission.graded_by == teacher


@pytest.mark.django_db
def test_regrading_records_latest_teacher(client_for, teacher, make_teacher, make_submission):
    submission = make_submission()
    grade_submission(submission, teacher=teacher, grade=Grade.C)
    first_graded_at = submission.graded_at
    other = make_teacher("other")

    response = client_for(other.user).patch(detail_url(submission), {"grade": "A"})

    assert response.status_code == 200
    submission.refresh_from_db()
    assert submission.grade == Grade.A
    assert submission.graded_by == other
    assert submission.graded_at > first_graded_at


@pytest.mark.django_db
def test_notes_only_update_does_not_grade(client_for, teacher, make_submission):
    submission = make_submission()

    response = client_for(teacher.user).patch(
        detail_url(submission), {"teacher_notes": "Remember to cite sources."}
    )

    assert response.status_code == 200
    submission.refresh_from_db()
    assert submission.teacher_notes == "Remember to cite sources."
    assert submission.grade is None
    assert submission.graded_at is None
    assert submission.graded_by is None


@pytest.mark.django_db
def test_teacher_can_mark_incomplete(client_for, teacher, make_submission):
    submission = make_submission()

    response = client_for(teacher.user).patch(detail_url(submission), {"grade": "INCOMPLETE"})

    assert response.status_code == 200
    assert response.json()["grade"] == "INCOMPLETE"


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [{"grade": "E"}, {"grade": None}, {}])
def test_grading_validates_input(client_for, teacher, make_submission, payload):
    submission = make_submission()

    response = client_for(teacher.user).patch(detail_url(submission), payload, format="json")

    assert response.status_code == 400
    submission.refresh_from_db()
    assert submission.grade is None


@pytest.mark.django_db
def test_teacher_cannot_change_student_fields(client_for, teacher, make_submission):
    submission = make_submission()

    client_for(teacher.user).patch(detail_url(submission), {"grade": "A", "content": "Edited"})

    submission.refresh_from_db()
    assert submission.content == "My work"


@pytest.mark.django_db
def test_student_cannot_grade(client_for, student, make_submission):
    submission = make_submission()

    response = client_for(student.user).patch(detail_url(submission), {"grade": "A"})

    assert response.status_code == 403
    submission.refresh_from_db()
    assert submission.grade is None


@pytest.mark.django_db
def test_grading_missing_submission_returns_404(client_for, teacher):
    response = client_for(teacher.user).patch(
        reverse("submission-detail", args=[999]), {"grade": "A"}
    )

    assert response.status_code == 404


# --- my submissions (students) ------------------------------------------------------------


@pytest.mark.django_db
def test_student_sees_only_own_submissions(client_for, student, make_submission, make_student):
    mine = make_submission()
    make_submission(student=make_student("bob"))

    response = client_for(student.user).get(MINE_URL)

    assert response.status_code == 200
    assert ids(response) == {mine.pk}


@pytest.mark.django_db
def test_student_sees_grade_and_teacher_notes(client_for, student, teacher, make_submission):
    submission = make_submission()
    grade_submission(submission, teacher=teacher, grade=Grade.A, teacher_notes="Excellent")

    result = client_for(student.user).get(MINE_URL).json()["results"][0]

    assert result["grade"] == "A"
    assert result["teacher_notes"] == "Excellent"


@pytest.fixture
def graded_mix(student, teacher, make_submission):
    """One of the student's submissions per state: A, B, INCOMPLETE and ungraded."""
    submissions = {}
    for state in [Grade.A, Grade.B, Grade.INCOMPLETE, None]:
        name = f"Task {state or 'ungraded'}"
        submission = make_submission(
            assignment=Assignment.objects.create(name=name, created_by=teacher)
        )
        if state is not None:
            grade_submission(submission, teacher=teacher, grade=state)
        submissions[state] = submission
    return submissions


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("grades", "expected"),
    [
        (["A"], [Grade.A]),
        (["A", "B"], [Grade.A, Grade.B]),
        (["UNGRADED"], [None]),
        (["A", "UNGRADED"], [Grade.A, None]),
        (["INCOMPLETE", "UNGRADED"], [Grade.INCOMPLETE, None]),
    ],
)
def test_student_filters_by_any_of_several_grades(
    client_for, student, graded_mix, grades, expected
):
    response = client_for(student.user).get(MINE_URL, {"grade": grades})

    assert ids(response) == {graded_mix[state].pk for state in expected}


@pytest.mark.django_db
@pytest.mark.parametrize("grades", [["E"], ["A", "E"], ["a"]])
def test_student_grade_filter_rejects_unknown_values(client_for, student, grades):
    response = client_for(student.user).get(MINE_URL, {"grade": grades})

    assert response.status_code == 400


@pytest.mark.django_db
def test_student_filters_by_any_of_several_assignment_names(client_for, student, graded_mix):
    response = client_for(student.user).get(MINE_URL, {"assignment": ["task a", "ungraded"]})

    assert ids(response) == {graded_mix[Grade.A].pk, graded_mix[None].pk}


@pytest.mark.django_db
def test_blank_filter_values_are_ignored(client_for, student, graded_mix):
    response = client_for(student.user).get(MINE_URL, {"assignment": ["", " "]})

    assert ids(response) == {submission.pk for submission in graded_mix.values()}


@pytest.mark.django_db
def test_teacher_cannot_use_my_submissions(client_for, teacher):
    response = client_for(teacher.user).get(MINE_URL)

    assert response.status_code == 403
