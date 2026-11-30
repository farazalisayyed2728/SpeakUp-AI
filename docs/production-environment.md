# Production environment checklist

Fill this for each environment. Production values live only in the host secret manager.

| Variable | Required | Purpose |
|---|---:|---|
| `DJANGO_SETTINGS_MODULE` | Yes | `config.settings.production` |
| `DJANGO_SECRET_KEY` | Yes | 50+ random characters; never reused |
| `DJANGO_ALLOWED_HOSTS` | Yes | Bare domain and exact hostnames only |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Yes | Exact HTTPS origins |
| `DJANGO_SSL_REDIRECT` | Yes | Keep `true` |
| `DATABASE_URL` | Yes | Pooled Neon URL for web traffic |
| `DJANGO_MIGRATION_DATABASE_URL` | Yes | Direct Neon URL for migration jobs |
| `DB_POOLED` | Yes | `true` for the pooled web URL |
| `REDIS_URL` | Yes | Managed Redis URL |
| `CELERY_BROKER_URL` | Yes | Usually the same Redis URL |
| `TRUSTED_PROXY_COUNT` | Yes | Real proxy chain count, not guessed |
| `RECORDING_STORAGE` | Yes | `memory` only for local; `s3` in production |
| `RECORDING_BUCKET` | With S3 | Private recording bucket |
| `AWS_REGION` | With S3 | Storage region |
| `AWS_ACCESS_KEY_ID` | With S3 | Least-privilege storage credential |
| `AWS_SECRET_ACCESS_KEY` | With S3 | Secret-manager value only |
| `S3_ENDPOINT_URL` | Optional | Managed S3-compatible endpoint |
| `EMAIL_HOST` / `EMAIL_PORT` | Yes | Transactional email provider |
| `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` | Yes | Provider credentials |
| `DEFAULT_FROM_EMAIL` | Yes | Authenticated sender |
| `SITE_URL` | Yes | Canonical HTTPS URL |
| `SENTRY_DSN` | Recommended | Scrubbed error reporting |
| `FEATURE_AI_ENABLED` | Yes | Keep `false` until AI gates close |
| `GEMINI_API_KEY` | AI only | Server secret |
| `AI_PROVIDER` | AI only | Default `fake`; use `gemini` only in deliberate rollout |
| `AI_DAILY_ANALYSIS_LIMIT` | AI only | Tight initial limit |
| `AI_MONTHLY_ANALYSIS_LIMIT` | AI only | Tight initial limit |
| `AI_DAILY_BUDGET_MICRODOLLARS` | AI only | Real ceiling in microdollars |
| `AI_MONTHLY_BUDGET_MICRODOLLARS` | AI only | Real ceiling in microdollars |
| `ALERT_CHANNEL` | Yes | Operational owner notification endpoint |

Secrets must not appear in Git, Docker images, logs or screenshots.
