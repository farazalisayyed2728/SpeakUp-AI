import os
import shutil
import subprocess
import sys


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)  # noqa: S603


def main() -> int:
    image = os.environ.get("SPEAKUP_IMAGE")
    if not image:
        print("SPEAKUP_IMAGE is required", file=sys.stderr)
        return 2
    docker = shutil.which("docker")
    if docker is None:
        print("Docker is required", file=sys.stderr)
        return 2
    run(
        [
            docker,
            "compose",
            "-f",
            "docker-compose.production.yml",
            "run",
            "--rm",
            "migrate",
            "python",
            "manage.py",
            "migrate",
            "--noinput",
        ]
    )
    run(
        [
            "docker",
            "compose",
            "-f",
            "docker-compose.production.yml",
            "up",
            "-d",
            "--remove-orphans",
        ]
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
