# Campus Bite Backend

The backend is the Django REST API for Campus Bite. It provides account registration and authentication, email verification, profile and market-price endpoints, and the data services used by the frontend.

## Technologies

- Python 3.14 or newer
- Django 6.1 and Django REST Framework
- `dj-rest-auth`, django-allauth, and Simple JWT for authentication
- SQLite for local development; PostgreSQL can be configured with `DATABASE_URL`
- `uv` for Python environment and dependency management

## Run Locally

Install Python 3.14+ and [uv](https://docs.astral.sh/uv/getting-started/installation/). From this directory:

```sh
uv sync --frozen
```

Create a `BACKEND/.env` file with local development settings. Generate a random secret with `python -c "import secrets; print(secrets.token_urlsafe(50))"` and use its output for `SECRET_KEY`.

```dotenv
SECRET_KEY=replace-with-a-random-local-secret
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
```

With the environment file in place, run migrations and start Django:

```sh
uv run python manage.py migrate
uv run python manage.py runserver
```

The API is available at `http://127.0.0.1:8000/api/v1/`; the health check is at `http://127.0.0.1:8000/api/v1/health/`. Local development uses SQLite by default. An admin account can be created with `uv run python manage.py createsuperuser`.

## Background Email Jobs

Email delivery is queued through Celery and Redis. For local development, start Redis and the worker in separate terminals from `BACKEND/`:

```sh
docker run --rm -p 6379:6379 redis:7-alpine
```

```sh
CELERY_BROKER_URL=redis://127.0.0.1:6379/0 \
  uv run celery -A campusbite worker --loglevel=INFO --queues=emails
```

Start Django as usual. With `DEBUG=True`, the worker uses Django's console email backend, so the rendered emails appear in the worker terminal.

For Render, set the same private Redis URL as `CELERY_BROKER_URL` on both the `campusbite-api` web service and `campusbite-email-worker` background worker. Keep the broker private and use its TLS URL when provided. The worker also needs the Django secret key, database URL, and SMTP settings. Deploying a queued email without a running worker leaves it waiting in Redis.

Run the backend tests with:

```sh
uv run python manage.py test
```

## Optional Integrations

- Google sign-in requires `CLIENT_ID` and `SECRET` in this backend's environment. Configure matching OAuth credentials in the frontend as described in `FRONTEND/README.md`.
- SMTP settings are needed to send real email. Configure `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` or `EMAIL_USE_SSL`, and a provider-verified `DEFAULT_FROM_EMAIL`. `EMAIL_BACKEND` can select another compatible Django email backend.
- `DATABASE_URL` selects a PostgreSQL database instead of the local SQLite database. Set `DIRECT_URL` as well if migrations should use a separate direct database connection.
- Sentry and S3-compatible image storage are optional and use the corresponding `SENTRY_DSN` and `AWS_*` environment variables in `campusbite/settings.py`.

## Email Verification API

New email/password registrations use a four-digit email OTP. A code is sent during registration, expires after 10 minutes, and allows up to five verification attempts. Resending is limited to once every 60 seconds.

- `POST /api/v1/auth/email/verify/` — JSON body: `{"email":"student@example.com","code":"0123"}`
- `POST /api/v1/auth/email/resend/` — JSON body: `{"email":"student@example.com"}`

Successful verification marks the allauth email address as verified, which allows the account to sign in. The resend response does not disclose whether an email belongs to an account.