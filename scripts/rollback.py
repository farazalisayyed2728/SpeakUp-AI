import os
import shutil
import subprocess
import sys


def main() -> int:
    image = os.environ.get("SPEAKUP_ROLLBACK_IMAGE")
    if not image:
        print("SPEAKUP_ROLLBACK_IMAGE is required", file=sys.stderr)
        return 2
    docker = shutil.which("docker")
    if docker is None:
        print("Docker is required", file=sys.stderr)
        return 2
    subprocess.run(  # noqa: S603
        [
            docker,
            "compose",
            "-f",
            "docker-compose.production.yml",
            "up",
            "-d",
            "--remove-orphans",
        ],
        env=os.environ | {"SPEAKUP_IMAGE": image},
        check=True,  # noqa: S603
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
