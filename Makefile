.PHONY: up down test browser-test lint fmt migrate assets production-check smoke
up:        ; docker compose up --build
down:      ; docker compose down
migrate:   ; docker compose run --rm migrate
test:      ; python -m pytest --cov=apps --cov-report=term-missing
browser-test: ; python -m pytest tests/browser
lint:      ; ruff check . && ruff format --check .
fmt:       ; ruff check --fix . && ruff format .
assets:    ; npm ci && npm run build
production-check: ; DJANGO_SETTINGS_MODULE=config.settings.production python manage.py check --deploy
smoke:     ; python scripts/smoke_test.py
