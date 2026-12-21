"""Single verification command: `uv run python tools/check.py`.

Runs lint, format check, the missing-migrations check, the translation check and tests,
stopping at the first failure.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def powershell() -> str:
    """PowerShell executable for the interface detector; a missing one fails the check."""
    found = shutil.which("pwsh") or shutil.which("powershell")
    if found is None:
        sys.exit("check: PowerShell (pwsh or powershell) is required for the interface detector")
    return found


def interface_commands() -> list[list[str]]:
    """The interface detector over static files and templates (it also reads HTML)."""
    base = [
        powershell(),
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        "tools/check-interface.ps1",
    ]
    return [[*base, "-Root", "platform", "-TokensName", "tokens.css", "-Mode", "strict"]]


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
        # Fails on an untranslated interface string or a stale catalog.
        [py, "tools/i18n.py", "check"],
        [py, "-m", "pytest", "platform", "tools/tests"],
    ]
    commands.extend(interface_commands())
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
