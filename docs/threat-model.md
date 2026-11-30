# Phase 9 threat model

| Threat | Rating | Existing defence | Follow-up |
|---|---|---|---|
| Account takeover / credential stuffing | High | Argon2, fixed-window limits, verified email, secure cookies | Require MFA for staff |
| Email/account enumeration | High | Neutral check-email/reset responses | Monitor volume and keep limits |
| Cross-user read/change/delete | Critical | Owner-filtered Django queries and `login_required` | Automated authorization matrix |
| Malicious or oversized upload | High | 100 MB and five-minute limits, ownership checks | Run ffprobe with strict limits in Phase 7 |
| Script injection | High | Auto-escaping, strict AI JSON schema, CSP | Keep CSP strict and remove unsafe-eval when Alpine is migrated |
| Prompt injection | High | Prompt data-section instructions and provider-neutral validation | Expand adversarial tests |
| AI denial of wallet | Critical | Separate consent, daily/monthly quotas and budget guardrails | Real billing reconciliation before public release |
| Leaked recording links | High | Short-lived signed URLs and owner checks | Verify object storage implementation before launch |
| Misused staff account | Critical | Django staff separation and audit events | MFA, least privilege and support policy |
| Compromised dependency | High | Pinned npm/Python lock strategy, CI audits | pip-audit, npm audit, gitleaks and container scan |

Accepted risks and scanner findings must be reviewed in the release record. Critical or high unresolved findings block public release.
