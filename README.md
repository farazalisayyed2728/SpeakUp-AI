# SpeakUp AI

SpeakUp AI is a browser-based speaking-practice product. Practice sessions can be typed or
timer-only speak-aloud exercises. Users can separately opt in to upload a recording and then
separately consent to AI processing; no recording is started or sent automatically.

## Code boundaries

This is one Django monolith in one repository, with a clear backend/frontend boundary:

- **Backend:** Django domain apps and services live under `apps/`. Practice content is in
  `apps/practice/`; session ownership, lifecycle, and timing are in `apps/practice_sessions/`.
- **Frontend:** Django templates live under `templates/`; browser JavaScript and CSS sources live
  under `static_src/`. Vite builds those assets into `static/dist/`.
- Templates call backend views; business rules and ownership checks stay in backend services.
  There is no separate SPA or second deployment to maintain.

## Run with Docker

Requires Docker Desktop. The default stack starts PostgreSQL, Redis, migrations, the Django web
server, the Celery worker, and Celery Beat (which checks for abandoned sessions every 15 minutes).

```powershell
Copy-Item .env.example .env
docker compose up --build
docker compose run --rm web python manage.py createsuperuser
```

Open the app at `http://localhost:8000`; health checks are at `/health/live/` and `/health/ready/`.

## Run without Docker

Requires local PostgreSQL and Redis. Set `DATABASE_URL` and `REDIS_URL` in `.env` for those
services. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m playwright install chromium
npm ci
npm run build
python manage.py migrate
python manage.py runserver
```

Start the background worker and scheduled cleanup in separate terminals:

```powershell
celery -A config worker -l info -Q default
celery -A config beat -l info
```

## Local AI coaching (typed answers)

For AI feedback without a hosted model API, configure `.env` with:

```dotenv
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=qwen2.5:3b
```

Start the optional local model service and download the model once:

```powershell
docker compose --profile ai-local up -d ollama
docker compose --profile ai-local exec ollama ollama pull qwen2.5:3b
docker compose up -d --force-recreate web heavy-worker
```

The model runs on the machine hosting Docker; its first download requires internet and several
gigabytes of storage. Ollama is not exposed on a host port. This local provider currently supports
typed-answer coaching only; audio transcription still requires a separate local speech-to-text
engine.

## Quality checks

```powershell
ruff check .
ruff format --check .
python manage.py check
python manage.py makemigrations --check --dry-run
python -m pytest
python -m pytest tests/browser
```

## Frontend development

`npm run dev` rebuilds Vite assets while templates and browser code change.

## Production database

Use `config.settings.production` with the Neon `DATABASE_URL`. If the web app uses a pooled
endpoint, run migrations as a release step with the direct (non-pooled) connection.

## Phase 10 release

Use `docs/production-environment.md`, `docs/deployment.md`, `docs/go-live-checklist.md`
and `docs/runbooks.md`. The deploy workflow requires manual production approval. Before public
launch, complete real-domain HTTPS, DNS, email deliverability, storage, monitoring, backup,
rollback and beta verification. The included smoke test is only for deploy-time application checks:

```powershell
$env:SMOKE_BASE_URL="https://staging.example"
python scripts/smoke_test.py
```
