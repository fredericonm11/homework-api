# Homework Submission API

REST API for a school's homework submission platform, built with Django REST Framework.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

API docs (Swagger UI): http://localhost:8000/api/docs/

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

## Tests & linting

```bash
uv run pytest
uv run ruff check .
uv run ty check
```
