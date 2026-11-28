from apps.core.ratelimit import Rule

START_SESSION_USER = Rule("practice_start_user", limit=10, window=3600)
