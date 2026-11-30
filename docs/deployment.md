# Deployment

## Staging rehearsal

1. Build a commit-tagged image.
2. Apply migrations once through the direct database URL.
3. Roll out web, default, scheduled and heavy workers, and exactly one Beat.
4. Start the new containers and wait for readiness.
5. Run `SMOKE_BASE_URL=https://staging.example python scripts/smoke_test.py`.
6. Exercise the real worker and mail provider using dedicated staging accounts.
7. Verify storage and deletion with synthetic objects.
8. Retire the old containers only after smoke tests pass.

## Production

1. Trigger the build workflow and require production environment approval.
2. Record a database restore point and image SHAs.
3. Run `scripts/release.py` with the migration direct URL and image tag.
4. Wait for web readiness from the load balancer.
5. Run the same smoke script against production.
6. Watch HTTP, database, Redis, worker and Sentry dashboards for the agreed observation period.

## Rollback

Redeploy the previous commit-tagged image first:

```powershell
$env:SPEAKUP_ROLLBACK_IMAGE="ghcr.io/OWNER/speakup-ai:PREVIOUS_SHA"
python scripts/rollback.py
```

Do not restore a database merely for an application-only rollback. Restore only after a backward-compatible migration failure or corrupting migration, following the backup runbook. Rolling back code cannot reverse a migration.
