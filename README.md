# EASYTRIP Backend

Django + DRF API — the source of truth for the EASYTRIP regional transport
booking platform.

## Local setup
1. `python3 -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements/local.txt`
3. `cp .env.example .env` and set `DJANGO_SECRET_KEY`
4. Start Postgres (see docs), then `python manage.py migrate`
5. `python manage.py createsuperuser && python manage.py runserver`

## Quality
- `ruff check .` · `ruff format .` · `pytest`
- Settings split: `config/settings/{base,local,production,test}.py`
- Apps live under `apps/`.
