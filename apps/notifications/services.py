from django.core import signing

UNSUBSCRIBE_SALT = "notifications.reminder-unsubscribe"


def make_unsubscribe_token(user_id: int) -> str:
    return signing.dumps({"user_id": user_id}, salt=UNSUBSCRIBE_SALT)


def read_unsubscribe_token(token: str, max_age: int = 60 * 60 * 24 * 30) -> int:
    value = signing.loads(token, salt=UNSUBSCRIBE_SALT, max_age=max_age)
    return int(value["user_id"])


def safe_internal_link(path: str) -> str:
    if not path or not path.startswith("/") or path.startswith("//"):
        return "/"
    return path
