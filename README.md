# EASYTRIP Backend

Django + DRF API — the source of truth for the EASYTRIP regional transport
booking platform.

## Local setup (native)
Needs Python 3.12, PostgreSQL and Redis running locally.

1. `python3 -m venv venv && source venv/bin/activate`
2. `pip install -r requirements/local.txt`
3. `cp .env.example .env` and set `DJANGO_SECRET_KEY` and `DATABASE_URL`
4. `python manage.py migrate`
5. `python manage.py createsuperuser && python manage.py runserver`
6. In two more terminals (background jobs — payouts, hold expiry, notification retries):
   - `celery -A config worker -l info`
   - `celery -A config beat -l info`

API docs: http://localhost:8000/api/docs/

> Tip: set `CELERY_TASK_ALWAYS_EAGER=True` in `.env` to run tasks inline without a
> worker. Scheduled jobs (beat) still need `celery beat`.

## Local setup (Docker)
`cp .env.example .env`, set `DJANGO_SECRET_KEY`, then `docker compose up --build`.
This starts Postgres, Redis, the API, a Celery worker and Celery beat. Postgres and
Redis are exposed on host ports 5433/6380 so they don't clash with local installs.

## Simulating Mobile Money payments (dev)
With `PAYMENT_PROVIDER=mock`, payments stay `PENDING` until the provider's webhook
arrives. After starting a payment in the app, complete it with:

```
python manage.py simulate_payment BK-001234            # booking reference
python manage.py simulate_payment PAY-XXXXXXXXXXXX     # or payment reference
python manage.py simulate_payment BK-001234 --status FAILED
```

## Quality
- `ruff check .` · `ruff format .` · `pytest`
- CI (`.github/workflows/ci.yml`) runs lint, Django checks, a migrations check and tests.
- API contract: `python scripts/check_api_contract.py` checks that every endpoint the
  web (`../easytrip-web`) and mobile (`../easytrip-mobile`) apps call exists in this
  API with the right HTTP method. It also runs inside `pytest` when those repos are
  checked out next to this one.
- Settings split: `config/settings/{base,local,production,test}.py`
- Apps live under `apps/`.

## Dependencies
- `requirements/base.txt` / `local.txt` / `production.txt` hold version ranges.
- `requirements/lock.txt` holds exact, known-good versions. Regenerate (UTF-8) with
  `pip freeze > requirements/lock.txt` after changing dependencies.

## External services
SMS (Africa's Talking), push (Firebase), email (SMTP) and payments (Onafriq): status,
settings and go-live questions in [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).
