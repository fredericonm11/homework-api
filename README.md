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

## Tests & linting

```bash
uv run pytest
uv run ruff check .
uv run ty check
```
