# Campus Bite Backend

The backend is the Django REST API for Campus Bite. It provides account registration and authentication, email OTP verification, profiles, copy-on-write market prices, pantry and shopping-list data, recipes, and the bidirectional pantry/shopping workflows used by the frontend.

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
- Sentry is optional and uses `SENTRY_DSN`.
- Neon or another S3-compatible image store uses `AWS_ENDPOINT_URL_S3`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_BUCKET_NAME`, and `AWS_REGION`. Profile avatars and Django Admin market images are uploaded to this store.

## Implemented API Overview

All application endpoints are mounted under `/api/v1/` and use Django REST Framework authentication permissions.

### Authentication and Profile

- `POST /api/v1/auth/login/`
- `POST /api/v1/auth/logout/`
- `POST /api/v1/auth/token/refresh/`
- `POST /api/v1/auth/registration/`
- `POST /api/v1/auth/email/verify/` — verify a four-digit OTP
- `POST /api/v1/auth/email/resend/` — resend an OTP with a 60-second resend limit
- `GET, PATCH /api/v1/profile/` — profile, diet goal, budget, preferences, and avatar
- `GET /api/v1/health/` — health check
- `GET /api/v1/csrf/` — CSRF token for browser requests
- Google login is available through `/api/v1/auth/google/`

New email/password registrations use a four-digit email OTP. A code expires after 10 minutes and allows up to five verification attempts.

Successful verification marks the allauth email address as verified, allowing the account to sign in. The resend response does not disclose whether an email belongs to an account.

### Market Prices

- `GET, POST /api/v1/market-prices/`
- `GET, PATCH, DELETE /api/v1/market-prices/{uuid}/`

`MarketPrice` records use UUID primary keys and support Copy-on-Write overrides:

- Global records have `user = null`.
- A user's override has `user` set and `parent_item` pointing to the global default.
- `category` is `grains`, `proteins`, `veggies`, or `other`.
- `unit` uses the supported `MarketUnit` values such as `kg`, `g`, `L`, `ml`, `piece`, `bunch`, `dozen`, `sack`, `tin`, and `bottle`.
- `image_url` is a public object-storage URL.

### Shopping List

- `GET, POST /api/v1/shopping-list/`
- `GET, PATCH, DELETE /api/v1/shopping-list/{uuid}/`
- `POST /api/v1/shopping-list/sync/` — browser sync preserving `client_id`
- `POST /api/v1/shopping-list/{uuid-or-client_id}/check-off/` — mark bought and create/update the matching pantry item

The existing `client_id` format is preserved for `/sync/`. Every sync item may include `market_price`; if omitted, the backend performs a case-insensitive name match against the user's override first, then the global default.

The shopping list quantity is stored as a decimal value so fractional quantities such as `2.5 kg` are supported.

### Pantry

- `GET, POST /api/v1/pantry/`
- `GET, PATCH, DELETE /api/v1/pantry/{uuid}/`
- `POST /api/v1/pantry/{uuid}/restock/` — create or update an unbought shopping-list item

`PantryItem` uses UUID primary keys and is user-scoped. It includes `market_price`, `item_name`, `status`, decimal `quantity`, `unit`, `price`, `currency`, and `updated_at`.

Check-off moves a shopping item into the pantry atomically with `status = "plenty"`, preserving quantity, unit, and estimated price. Restock reverses the workflow by creating or updating an unbought shopping item.

### Recipes

- `GET /api/v1/recipes/`
- `GET /api/v1/recipes/{slug}/`

Recipe ingredients may link to a global `MarketPrice` item for estimated-cost calculations.

## Data Model Summary

- `MarketPrice`: user-visible global market catalog and Copy-on-Write personal overrides.
- `ShoppingListItem`: user shopping entry with UUID `id`, UUID `client_id`, decimal quantity, and optional `market_price` link.
- `PantryItem`: UUID pantry record linked to an optional `MarketPrice` and one of `plenty`, `low`, or `out` statuses.
- `MarketUnit`: shared weight, volume, count, and local-market unit choices.
- `UserProfile`: diet goal, budget, currency, preferences, and avatar URL.
- `Ingredient`, `Recipe`, `RecipeIngredient`: recipe catalog and market-linked ingredient costs.
- `EmailOTP`: registration email verification codes and resend/attempt tracking.