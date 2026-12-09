"""Single verification command: `uv run python tools/check.py`.

Runs lint, format check, the missing-migrations check and tests, stopping at the first failure.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def steps() -> list[list[str]]:
    py = sys.executable
    commands = [
        [py, "-m", "ruff", "check", "."],
        [py, "-m", "ruff", "format", "--check", "."],
        # Fails when a model change has no migration (test settings: no secret key needed).
        [
            py,
            "platform/manage.py",
            "makemigrations",
            "--check",
            "--dry-run",
            "--settings=workshop.settings_test",
        ],
        [py, "-m", "pytest", "platform"],
    ]
    if (ROOT / "bridging").is_dir():
        commands.append([py, "-m", "pytest", "bridging"])
    return commands


def main() -> int:
    for command in steps():
        print("$", " ".join(command[1:]), flush=True)
        result = subprocess.run(command, cwd=ROOT)
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
