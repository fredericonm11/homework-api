"""Fill the database with demo users, assignments and submissions for trying the API.

Usage:

    # Seed the local database (DEBUG is on by default in development). The database doesn't
    # need to be empty: existing data is left alone, and it only needs to have no users
    # named grace, alan, ada, linus or margaret:
    uv run python manage.py seed_demo

    # Only if those usernames are already taken (e.g. it was seeded before), start over
    # from an empty database, then seed:
    rm db.sqlite3
    uv run python manage.py migrate
    uv run python manage.py seed_demo

    # Refused when DEBUG is off, since the demo accounts share a public password:
    DJANGO_DEBUG=false uv run python manage.py seed_demo  # -> CommandError

    # From code, e.g. a test:
    from django.core.management import call_command
    call_command("seed_demo")

Running it again on a database that already has the demo users is refused rather than
creating duplicates.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from homework.models import Assignment, Grade, Student, Submission, Teacher, User

# Public demo credentials: the command refuses to run unless DEBUG is on.
DEMO_PASSWORD = "demo-pass-123"

TEACHERS = [("grace", "Grace", "Hopper"), ("alan", "Alan", "Turing")]
STUDENTS = [
    ("ada", "Ada", "Lovelace"),
    ("linus", "Linus", "Torvalds"),
    ("margaret", "Margaret", "Hamilton"),
]
# (name, description, creator username)
ASSIGNMENTS = [
    ("Essay 1: History of computing", "500 words on a pioneer of computing.", "grace"),
    ("Algorithms problem set", "Solve problems 1-5 from chapter 2.", "grace"),
    ("Logic quiz", "Answer the ten propositional logic questions.", "alan"),
]
# (student, assignment, days ago submitted, (grade, grading teacher, notes) or None if ungraded)
SUBMISSIONS = [
    ("ada", "Essay 1: History of computing", 20, (Grade.A, "grace", "Excellent research.")),
    ("linus", "Essay 1: History of computing", 18, (Grade.C, "grace", "Needs more sources.")),
    ("margaret", "Essay 1: History of computing", 15, (Grade.INCOMPLETE, "grace", "Unfinished.")),
    ("ada", "Algorithms problem set", 7, (Grade.B, "grace", "Problem 4 has an off-by-one.")),
    ("linus", "Algorithms problem set", 5, None),
    ("ada", "Logic quiz", 2, None),
    ("margaret", "Logic quiz", 1, (Grade.F, "alan", "Please come to office hours.")),
]


class Command(BaseCommand):
    help = "Create demo teachers, students, assignments and submissions (DEBUG only)."

    def handle(self, *args, **options) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_demo creates accounts with a public password; DEBUG only.")
        usernames = [username for username, *_ in TEACHERS + STUDENTS]
        if User.objects.filter(username__in=usernames).exists():
            raise CommandError("Demo data already exists.")

        self._seed()

        self.stdout.write(self.style.SUCCESS("Demo data created. Log in with any of these:"))
        for role, people in (("teacher", TEACHERS), ("student", STUDENTS)):
            for username, *_ in people:
                self.stdout.write(f"  {role:<8} {username:<9} password: {DEMO_PASSWORD}")

    @transaction.atomic
    def _seed(self) -> None:
        """Insert everything with one bulk query per table.

        Bulk queries skip `create_user()` and the `register_user()`/`grade_submission()`
        services, so this sets what they would: a hashed password, a profile per user, and
        all three grading fields together. Fine for demo data; the API still goes through
        the services.
        """
        # One hash shared by every demo account: hashing is deliberately slow, and they all
        # have the same public password anyway.
        password = make_password(DEMO_PASSWORD)
        users = User.objects.bulk_create(
            User(username=username, first_name=first, last_name=last, password=password)
            for username, first, last in TEACHERS + STUDENTS
        )
        by_username = {user.username: user for user in users}
        teachers = {
            teacher.user.username: teacher
            for teacher in Teacher.objects.bulk_create(
                Teacher(user=by_username[username]) for username, *_ in TEACHERS
            )
        }
        students = {
            student.user.username: student
            for student in Student.objects.bulk_create(
                Student(user=by_username[username]) for username, *_ in STUDENTS
            )
        }
        assignments = {
            assignment.name: assignment
            for assignment in Assignment.objects.bulk_create(
                Assignment(name=name, description=description, created_by=teachers[creator])
                for name, description, creator in ASSIGNMENTS
            )
        }
        submissions = Submission.objects.bulk_create(
            Submission(
                assignment=assignments[assignment],
                student=students[student],
                content=f"{student}'s work for {assignment}.",
            )
            for student, assignment, *_ in SUBMISSIONS
        )

        # submitted_at is auto_now_add, which overwrites any value passed on insert, so the
        # backdated submission dates and the grades (which must come after them, per the
        # check constraint) are set in a single bulk update instead.
        now = timezone.now()
        for submission, (*_, days_ago, grading) in zip(submissions, SUBMISSIONS, strict=True):
            submission.submitted_at = now - timedelta(days=days_ago)
            if grading is not None:
                grade, grader, notes = grading
                submission.grade = grade
                submission.teacher_notes = notes
                submission.graded_at = now
                submission.graded_by = teachers[grader]
        Submission.objects.bulk_update(
            submissions, ["submitted_at", "grade", "teacher_notes", "graded_at", "graded_by"]
        )
