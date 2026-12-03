# MudhoTech Premium School

A modern school management platform: **Next.js + React + TypeScript + Tailwind + shadcn/ui**
over **Django + DRF + PostgreSQL + Redis + Celery**.

The legacy CodeIgniter system at `../mks/` is the **functional reference only** — never
modified, never imported, never migrated. See `../mks/docs/MASTER_BLUEPRINT.md`.

```
MudhoTech-Premium-School/
├── backend/     Django + DRF
├── frontend/    Next.js
├── infra/       docker-compose (PostgreSQL + Redis)
└── docs/        API_CONVENTIONS.md
```

## Prerequisites

Python 3.13 · Node 20+ · Docker (for PostgreSQL and Redis)

## Getting started

**1 — Infrastructure**

```bash
cd infra
docker compose up -d          # postgres:5432, redis:6379
```

**2 — Backend**

```bash
cd backend
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements/development.txt   # Windows
# source .venv/bin/activate && pip install -r requirements/development.txt  # macOS/Linux

cp .env.example .env          # then set DJANGO_SECRET_KEY

./.venv/Scripts/python.exe manage.py migrate
./.venv/Scripts/python.exe manage.py seed_foundation    # permission catalogue + roles
./.venv/Scripts/python.exe manage.py createsuperuser
./.venv/Scripts/python.exe manage.py runserver 8000
```

**3 — Celery worker** (separate terminal; `--pool=solo` is required on Windows)

```bash
cd backend
./.venv/Scripts/python.exe -m celery -A config worker --pool=solo --loglevel=info
```

**4 — Frontend**

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev                   # http://localhost:3000
```

## Verify

| What | Where |
|---|---|
| App | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/api/docs/ |
| Health check | http://localhost:8000/api/v1/health/ |
| Django admin | http://localhost:8000/admin/ |

The signed-in workspace includes a knowledge assistant. It starts in built-in
guide mode; see [docs/KNOWLEDGE_ASSISTANT.md](docs/KNOWLEDGE_ASSISTANT.md) for
optional AI configuration and the information sent to the provider.

> Use `localhost` for both, not `127.0.0.1` for one. The session cookie is
> `SameSite=Lax`; `localhost` and `127.0.0.1` are different sites, so mixing
> them means the browser drops the session immediately after login.

## Tests

```bash
cd backend && ./.venv/Scripts/python.exe -m pytest
cd frontend && npm test && npx tsc --noEmit && npx eslint src && npm run build
```

The repository includes a test-only GitHub Actions workflow in
`.github/workflows/ci.yml`. It uses an isolated PostgreSQL container with
generated temporary credentials; it does not deploy the application. Its first
hosted run has not yet been verified.

## Non-negotiables

These are enforced in code and in review. Each one exists because the legacy system
got it wrong — see `../mks/docs/MASTER_BLUEPRINT.md`.

1. **Money is `NUMERIC(18,4)`** via `apps.core.fields.MoneyField`, `Decimal` in Python,
   a **string** over JSON. Never float, never int, never varchar.
2. **The frontend never computes a financial figure.** It formats and displays.
3. **Business logic lives in `apps/<module>/services/`**, never in views, never in
   frontend components.
4. **Every module owns its permission codenames.** Never borrow another module's.
   A view without `permission_module` fails closed.
5. **Every list endpoint is paginated server-side.**
6. **Real HTTP status codes and one error envelope** — see `docs/API_CONVENTIONS.md`.
7. **No secrets in version control.** Environment variables only.
8. **`../mks/` is never touched.**

## Where things stand

`../mks/docs/PROGRESS.md` is the single source of truth for build status. Check it
before starting any session.
