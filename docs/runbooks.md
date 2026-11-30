# Operational runbooks

## Database unavailable

1. Check `/health/ready/` and the database provider dashboard.
2. Stop deployments and pause heavy/AI jobs if writes are failing.
3. Restore the database or wait for the managed instance to recover.
4. Recheck migrations and `/health/ready/` before resuming traffic.

## Redis unavailable

1. Confirm cache and broker health.
2. The in-process rate-limit fallback remains active.
3. Increase retry/delivery delay cautiously and avoid a retry storm.
4. Restore Redis, verify queue depth, then resume scheduled work.

## AI bill spike

1. Set `FEATURE_AI_ENABLED=false`.
2. Check the AI usage/admin dashboard and provider billing.
3. Lower quotas and budgets, then investigate duplicate jobs or provider misuse.
4. Re-enable only after a real owner approves.

## Queue backed up

1. Check queue depth and worker heartbeat.
2. Restart only unhealthy workers.
3. Scale worker concurrency gradually.
4. Inspect poison jobs and move repeated failures to a dead-letter/manual review state.

## Restore from backup

1. Create a clean staging database and restore the latest approved backup.
2. Verify migration state and application startup.
3. Reconcile users, sessions and recording metadata.
4. Record backup time, restore time and validation result.

## Leaked secret

1. Revoke/rotate the key at the provider and in the secret manager.
2. Remove it from deployment variables and logs.
3. Review access and provider usage since the suspected leak.
4. Redeploy and run secret scanning on the full history.
