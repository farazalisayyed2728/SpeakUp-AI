# Go-live checklist

Record evidence: date, operator, commit SHA, image SHA, environment URL and screenshots/exports.

## Release gates

- [ ] Cross-user read/change/delete tests pass.
- [ ] Secret scan, dependency scan and container scan have no unresolved critical/high finding.
- [ ] Recording consent, deletion and derived transcript deletion pass.
- [ ] Registration, verification, login, reset, logout and account deletion pass.
- [ ] Migration safety was reviewed and every live migration is backward-compatible.
- [ ] Production settings and `check --deploy` pass.
- [ ] A backup has been restored into a clean environment and data integrity is recorded.
- [ ] Deleted backup data retention is disclosed in the reviewed privacy policy.
- [ ] AI remains off unless quota, cost controls and provider terms are verified.
- [ ] Staff 2FA is enabled and staff accounts use least privilege.

## Domain and HTTPS

- [ ] DNS targets the real deployment.
- [ ] HTTP redirects to HTTPS.
- [ ] Certificate is valid and renews automatically.
- [ ] Bare and `www` host strategy is fixed.
- [ ] HSTS is staged before preload.
- [ ] CSP, Permissions-Policy and security headers scan clean.

## Email

- [ ] SPF, DKIM and DMARC are configured.
- [ ] Verification email passes Gmail, Outlook and Yahoo tests.
- [ ] Reset email passes the same deliverability tests.
- [ ] Support mailbox is monitored.

## Services

- [ ] Exactly one Beat process runs.
- [ ] Default, scheduled and heavy workers are running.
- [ ] Web readiness and liveness endpoints pass from outside.
- [ ] Static assets load with compression and cache headers.
- [ ] Storage write/read/delete smoke test passes using synthetic data.
- [ ] Redis, database and provider circuits return gracefully.

## Monitoring

- [ ] Sentry receives a test event with no PII.
- [ ] Uptime monitor covers liveness and readiness.
- [ ] Alerts reach a named person or channel.
- [ ] Queue depth, task failures, database, Redis and HTTP dashboards exist.
- [ ] AI spend dashboard and kill switch are ready before AI activation.

## Launch

- [ ] Staging dress rehearsal completed.
- [ ] One release and one rollback drill completed.
- [ ] Private beta users are listed and monitored.
- [ ] Public privacy policy and terms are approved and published.
- [ ] Support contact is published.
- [ ] Launch scope is core app, with recording/AI off unless separately approved.
