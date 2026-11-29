import pytest
from django.core.management import CommandError, call_command

from homework.management.commands.seed_demo import ASSIGNMENTS, SUBMISSIONS
from homework.models import Assignment, Student, Submission, Teacher


@pytest.fixture
def debug(settings):
    settings.DEBUG = True


@pytest.mark.django_db
def test_seed_demo_creates_demo_data(debug):
    call_command("seed_demo")

    assert Teacher.objects.count() == 2
    assert Student.objects.count() == 3
    assert Assignment.objects.count() == len(ASSIGNMENTS)
    assert Submission.objects.count() == len(SUBMISSIONS)
    # A mix of graded and ungraded, so the grade filters have something to show.
    assert Submission.objects.filter(grade__isnull=True).exists()
    assert Submission.objects.filter(grade__isnull=False).exists()
    dates = set(Submission.objects.values_list("submitted_at__date", flat=True))
    assert len(dates) == len(SUBMISSIONS)  # backdated, not all "now"


@pytest.mark.django_db
def test_seed_demo_refuses_to_run_twice(debug):
    call_command("seed_demo")

    with pytest.raises(CommandError, match="already exists"):
        call_command("seed_demo")
    assert Submission.objects.count() == len(SUBMISSIONS)


@pytest.mark.django_db
def test_seed_demo_refuses_without_debug(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match="DEBUG only"):
        call_command("seed_demo")
    assert not Teacher.objects.exists()


@pytest.mark.django_db
def test_seed_demo_uses_bulk_queries(debug, django_assert_num_queries):
    # Existence check, then one insert per table and one bulk update, plus the savepoint
    # pair for the transaction: constant, however many rows the demo data has.
    with django_assert_num_queries(9):
        call_command("seed_demo")
