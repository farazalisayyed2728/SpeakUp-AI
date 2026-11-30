import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def get(url: str, timeout: float = 10.0):
    request = urllib.request.Request(  # noqa: S310
        url,
        headers={"User-Agent": "SpeakUp-AI-Deploy-Smoke/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return response.status, dict(response.headers), response.read()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    base = os.environ["SMOKE_BASE_URL"].rstrip("/")
    parsed = urllib.parse.urlparse(base)
    require(parsed.scheme == "https", "Smoke URL must use HTTPS")

    status, headers, body = get(base + "/")
    require(status == 200, "Landing page did not return 200")
    require(b"SpeakUp" in body, "Landing page content is missing")

    status, headers, ready = get(base + "/health/ready/")
    require(status == 200, "Readiness check did not return 200")
    require(b'"database": true' in ready, "Database readiness check failed")
    require(b'"cache": true' in ready, "Redis/cache readiness check failed")

    status, headers, live = get(base + "/health/live/")
    require(status == 200, "Liveness check did not return 200")
    require(
        "Content-Security-Policy" in headers or "Content-Security-Policy-Report-Only" in headers,
        "CSP header is missing",
    )
    require(
        headers.get("Permissions-Policy", "").startswith("camera=(self)"),
        "Permissions-Policy header is missing",
    )

    for path in ("privacy", "terms", "support"):
        status, _, _ = get(base + "/" + path + "/")
        require(status == 200, f"Public page /{path}/ did not return 200")

    print("Smoke test passed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, urllib.error.URLError, RuntimeError, TimeoutError) as error:
        print(f"Smoke test failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
