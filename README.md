# Homework Submission API

[![CI](https://github.com/fredericonm11/homework-api/actions/workflows/ci.yml/badge.svg)](https://github.com/fredericonm11/homework-api/actions/workflows/ci.yml)

REST API for a school's homework submission platform, built with Django REST Framework.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

API docs (Swagger UI): http://localhost:8000/api/docs/

### Demo data

To try the API without registering users by hand, load some demo data (only works with
`DJANGO_DEBUG=true`, the default, because the accounts share a public password):

```bash
uv run python manage.py seed_demo
```

This creates two teachers (`grace`, `alan`), three students (`ada`, `linus`, `margaret`),
three assignments and seven submissions spread over the last three weeks, some graded
(including one `INCOMPLETE`) and some not. Every account's password is `demo-pass-123`.
Running it again is refused rather than creating duplicates; delete `db.sqlite3` and
re-run `migrate` to start over.

### Environment variables

Defaults are for local development only.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | insecure dev key | Set a real secret outside local dev |
| `DJANGO_DEBUG` | `true` | Set to `false` in production |
| `DJANGO_ALLOWED_HOSTS` | empty | Comma-separated hostnames |

## Authentication

The API uses token authentication. Sign-up is open for both roles so the API is easy to try;
in a real school, teacher accounts would be created by an administrator instead.

Each account gets one role at sign-up. Because roles are separate profiles, an administrator
can give a user both (e.g. a teaching assistant), so the API reports `roles` as a list.

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/auth/register/` | none | Create a `student` or `teacher` account; returns a token |
| `POST` | `/api/auth/login/` | none | Exchange username and password for a token |

Send the token on every other request:

```
Authorization: Token <token>
```

**From the docs page:** open `/api/docs/`, call `register` or `login` with "Try it out", copy
the `token`, click **Authorize**, and enter `Token <token>` (including the word `Token`).

## Assignments

| Method | Endpoint | Who | Description |
| --- | --- | --- | --- |
| `GET` | `/api/assignments/` | any logged-in user | List assignments, newest first (paginated) |
| `POST` | `/api/assignments/` | teachers | Create an assignment; `created_by` is the caller |
| `DELETE` | `/api/assignments/{id}/` | the teacher who created it | Delete an assignment |

- `due_date` is optional, but must be in the future when given.
- An assignment that already has submissions can't be deleted (`409 Conflict`), so no
  student work or grades are lost.
- Lists are paginated (20 per page): responses have `count`, `next`, `previous` and
  `results`; use `?page=2` for the next page.

## Submissions

| Method | Endpoint | Who | Description |
| --- | --- | --- | --- |
| `POST` | `/api/submissions/` | students | Submit homework: `assignment` (id) and `content` |
| `GET` | `/api/submissions/` | teachers | Overview of all submissions (paginated) |
| `PATCH` | `/api/submissions/{id}/` | teachers | Grade: `grade` and/or `teacher_notes` |
| `GET` | `/api/submissions/mine/` | students | The caller's own submissions (paginated) |

**Filters** (query parameters, all optional and combinable):

| Endpoint | Parameter | Matches |
| --- | --- | --- |
| overview | `assignment` | Assignment name contains the text (case-insensitive) |
| overview | `submitted_from`, `submitted_to` | Submission date range, `YYYY-MM-DD`, both inclusive (UTC) |
| overview | `student` | Student's first, last or full name, or username, contains the text |
| mine | `assignment` | Assignment name contains the text (case-insensitive) |
| mine | `grade` | `A`, `B`, `C`, `D`, `F`, `INCOMPLETE`, or `UNGRADED` |

`assignment`, `student` and `grade` can be repeated to match any of the values, e.g.
`?grade=A&grade=B` or `?grade=A&grade=UNGRADED`. Different parameters must all match. The
date range takes one value each.

Examples:

- `GET /api/submissions/?assignment=essay&student=ada&submitted_from=2026-04-01`
- `GET /api/submissions/?student=ada&student=linus`
- `GET /api/submissions/mine/?grade=A&grade=B&assignment=essay`

**Rules and design notes**

- Students and teachers each send only their own fields: a submission's `student` is always
  the caller, and grading fields (`grade`, `teacher_notes`, `graded_at`, `graded_by`) can only
  be changed by a teacher. Fields outside these are ignored.
- One submission per student per assignment (enforced in the database); a second attempt
  returns `400`.
- Grading uses `PATCH` because a teacher changes only part of a submission. Setting a grade,
  including re-grading, records `graded_at` and `graded_by`; changing only the notes doesn't.
  A grade can't be removed once set.
- "Incomplete" is modelled as a grade a teacher can give (`INCOMPLETE`); "ungraded" means no
  grade yet. The brief lists incomplete as a filter value but not as a grade, so this is an
  interpretation.
- Any teacher can see and grade any submission: there are no classes/courses linking teachers
  to students (a natural next step).
- The overview and "mine" are separate endpoints rather than one that changes by role, so a
  user who is both a student and a teacher gets predictable results.

## Tests & linting

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs all of these, plus a
check for missing migrations, on every push to `main` and on pull requests.
