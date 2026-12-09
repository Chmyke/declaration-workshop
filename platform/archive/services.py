"""Public Git archive of the declaration: export after each adoption and consistency check.

The archive holds the current articles, the journal hashes and the licence, so anyone can
verify the history outside the platform. It never contains an email address: only article
text, public handles and hashes are written.
"""

import logging
import os
import re
import subprocess
from pathlib import Path

from amendments.models import Amendment
from committee.models import MotivatedResponse
from declaration.services import current_text
from django.conf import settings
from journal.models import JournalEntry
from journal.services import verify_chain
from moderation.services import masked_notices

logger = logging.getLogger(__name__)

AUTHOR_NAME = "Declaration Workshop"
AUTHOR_EMAIL = "archive@invalid"
FOUNDING_TITLE = "Founding text"
LICENSE_TEXT = (
    "The text of this declaration and its archive are licensed under the Creative Commons\n"
    "Attribution-ShareAlike 4.0 International licence (CC BY-SA 4.0).\n"
    "\n"
    "Legal code: https://creativecommons.org/licenses/by-sa/4.0/legalcode\n"
)
HASHES_PATH = "journal/hashes.txt"
MASKED_PATH = "moderation/masked.md"


GIT_TIMEOUT = 60  # seconds, for every git call including push
_AMBIENT_GIT_VARIABLES = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
)
_KEY_PATTERN = re.compile(r"[-a-zA-Z0-9_]+")


def _run_git(repo_path: Path, *args: str, input: str | None = None, text: bool = True):
    env = {k: v for k, v in os.environ.items() if k not in _AMBIENT_GIT_VARIABLES}
    env.update(
        GIT_AUTHOR_NAME=AUTHOR_NAME,
        GIT_AUTHOR_EMAIL=AUTHOR_EMAIL,
        GIT_COMMITTER_NAME=AUTHOR_NAME,
        GIT_COMMITTER_EMAIL=AUTHOR_EMAIL,
    )
    kwargs = {"encoding": "utf-8"} if text else {}
    return subprocess.run(
        ["git", *args],
        check=True,
        capture_output=True,
        text=text,
        cwd=repo_path,
        env=env,
        input=input,
        timeout=GIT_TIMEOUT,
        **kwargs,
    ).stdout


def _git(repo_path: Path, *args: str, input: str | None = None) -> str:
    return _run_git(repo_path, *args, input=input)


def _git_bytes(repo_path: Path, *args: str) -> bytes:
    """Raw output, so line endings are compared exactly as stored."""
    return _run_git(repo_path, *args, text=False)


def _init_repo(repo_path: Path) -> None:
    repo_path.mkdir(parents=True, exist_ok=True)
    if (repo_path / ".git").exists():
        return
    _git(repo_path, "init", "-b", "main")
    _git(repo_path, "config", "user.name", AUTHOR_NAME)
    _git(repo_path, "config", "user.email", AUTHOR_EMAIL)
    _git(repo_path, "config", "core.autocrlf", "false")


def _article_files() -> dict[str, bytes]:
    """Expected `articles/...` files (relative POSIX path -> bytes) for the current text."""
    files = {}
    for v in current_text():
        key = v.article.key
        if not _KEY_PATTERN.fullmatch(key):
            raise ValueError(f"Unsafe article key for the archive: {key!r}")
        files[f"articles/{v.position:02d}-{key}.md"] = f"# {v.title}\n\n{v.body}\n".encode()
    return files


def _hashes_file() -> bytes:
    lines = [f"{seq} {hash_}\n" for seq, hash_ in _journal_rows()]
    return "".join(lines).encode()


def _masked_file() -> bytes | None:
    """The record of masked contributions, or None when nothing is masked. Contributions are
    never exported, so this file only states that a masking happened, and why."""
    notices = masked_notices()
    if not notices:
        return None
    lines = ["# Masked contributions\n", "\n"]
    lines += [
        f"- {n.kind} {n.object_id}, {n.date}: {' '.join(n.reason.split())}\n" for n in notices
    ]
    return "".join(lines).encode()


def _journal_rows() -> list[tuple[int, str]]:
    return list(JournalEntry.objects.order_by("seq").values_list("seq", "hash"))


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _commit_message(amendment_id: int | None) -> str:
    if amendment_id is None:
        return "Sync archive"
    amendment = Amendment.objects.get(pk=amendment_id)
    revision = amendment.latest_revision
    title = (
        FOUNDING_TITLE
        if amendment.kind == Amendment.FOUNDING or revision is None
        else revision.proposed_title
    )
    response = (
        MotivatedResponse.objects.filter(
            review__amendment_id=amendment_id, decision=MotivatedResponse.ADOPTED
        )
        .order_by("-created_at", "-id")
        .first()
    )
    parts = [f"Adopt amendment #{amendment_id}: {title}"]
    if response is not None:
        handles = sorted(response.signatories.values_list("public_handle", flat=True))
        parts += [response.motivation.strip(), f"Signed: {', '.join(handles)}"]
    return "\n\n".join(parts) + "\n"


def export(repo_path: Path, amendment_id: int | None = None) -> str | None:
    """Write the archive files into `repo_path` and commit if anything changed.

    Returns the new commit id, or None when the archive was already up to date. Rerunning
    after an interrupted export (files written, no commit) completes it with one commit.
    """
    repo_path = Path(repo_path)
    _init_repo(repo_path)
    articles = _article_files()
    articles_dir = repo_path / "articles"
    if articles_dir.is_dir():
        for existing in articles_dir.iterdir():
            if existing.is_file() and f"articles/{existing.name}" not in articles:
                existing.unlink()
    for relative, content in articles.items():
        target = repo_path / relative
        if articles_dir.resolve() not in target.resolve().parents:
            raise ValueError(f"Refusing to write outside the articles directory: {relative}")
        _write(target, content)
    _write(repo_path / HASHES_PATH, _hashes_file())
    masked = _masked_file()
    if masked is not None:
        _write(repo_path / MASKED_PATH, masked)
    _write(repo_path / "LICENSE", LICENSE_TEXT.encode())

    _git(repo_path, "add", "-A")
    if not _git(repo_path, "status", "--porcelain").strip():
        return None
    _git(repo_path, "commit", "-F", "-", input=_commit_message(amendment_id))
    return _git(repo_path, "rev-parse", "HEAD").strip()


class ArchivePushError(Exception):
    """A push to the archive remote failed. The message never contains the remote URL."""


def _redact(text: str, remote: str) -> str:
    return (text or "").replace(remote, "<remote>").strip()


def _push(repo_path: Path, remote: str) -> None:
    """Push `main` to `remote`. The remote URL may embed a credential, so a failure is
    re-raised as ArchivePushError with the URL redacted and the original exception (whose
    message holds the full command line) dropped."""
    try:
        _git(repo_path, "push", remote, "main")
    except subprocess.CalledProcessError as error:
        message = (
            f"git push to <remote> failed ({type(error).__name__}, return code "
            f"{error.returncode}): {_redact(error.stderr, remote)}"
        )
    except (subprocess.SubprocessError, OSError) as error:
        message = f"git push to <remote> failed ({type(error).__name__})"
    else:
        return
    raise ArchivePushError(message) from None


def export_after_adoption(amendment_id: int) -> str | None:
    """Export to `ARCHIVE_PATH` after an adoption, then push to `ARCHIVE_REMOTE` if set."""
    path = settings.ARCHIVE_PATH
    if not path:
        logger.warning("ARCHIVE_PATH is not set: no archive export for amendment %s.", amendment_id)
        return None
    repo_path = Path(path)
    commit = export(repo_path, amendment_id)
    if settings.ARCHIVE_REMOTE:
        _push(repo_path, settings.ARCHIVE_REMOTE)
    return commit


def export_after_adoption_receiver(sender, amendment_id, **kwargs):
    """Signal receiver: an archive failure must never undo the committed adoption.

    The failure is logged and stays detectable later by `verify_archive`."""
    try:
        export_after_adoption(amendment_id)
    except Exception:
        logger.exception("Archive export failed after amendment %s.", amendment_id)


def _head_files(repo_path: Path) -> dict[str, bytes]:
    """Every file of the HEAD commit (relative POSIX path -> bytes)."""
    names = _git_bytes(repo_path, "ls-tree", "-r", "--name-only", "-z", "HEAD")
    return {
        name: _git_bytes(repo_path, "show", f"HEAD:{name}")
        for name in names.decode("utf-8").split("\0")
        if name
    }


def verify_archive(repo_path: Path) -> list[str]:
    """Human-readable discrepancies between the database and the committed archive.

    Files are read from the HEAD commit, the published history, not the working tree; an
    uncommitted working tree or a repository without commits is itself a discrepancy."""
    repo_path = Path(repo_path)
    problems = []
    try:
        _git(repo_path, "rev-parse", "--verify", "HEAD")
        committed = _head_files(repo_path)
        if _git(repo_path, "status", "--porcelain").strip():
            problems.append("The archive has uncommitted changes.")
    except (subprocess.CalledProcessError, FileNotFoundError, NotADirectoryError):
        problems.append("The archive has no commit (missing or empty repository).")
        committed = None

    if committed is not None:
        expected = _article_files()
        present = {name for name in committed if name.startswith("articles/")}
        for relative in sorted(expected):
            content = committed.get(relative)
            if content is None:
                problems.append(f"Article file missing: {relative}")
            elif content != expected[relative]:
                problems.append(f"Article file differs from the database: {relative}")
        for relative in sorted(present - set(expected)):
            problems.append(f"Unexpected article file: {relative}")

        raw = committed.get(HASHES_PATH)
        if raw is None:
            problems.append(f"Journal hashes file missing: {HASHES_PATH}")
        else:
            archived = {}
            for line in raw.decode("utf-8", errors="replace").splitlines():
                seq, _, hash_ = line.partition(" ")
                archived[seq] = hash_
            rows = dict(_journal_rows())
            for seq, hash_ in rows.items():
                if str(seq) not in archived:
                    problems.append(f"Journal hash missing for entry {seq}")
                elif archived[str(seq)] != hash_:
                    problems.append(f"Journal hash differs for entry {seq}")
            for seq in sorted(set(archived) - {str(s) for s in rows}):
                problems.append(f"Unexpected journal hash for entry {seq}")

    if committed is not None:
        expected_masked = _masked_file()
        archived_masked = committed.get(MASKED_PATH)
        if expected_masked is not None and archived_masked is None:
            problems.append(f"Masked contributions file missing: {MASKED_PATH}")
        elif expected_masked is not None and archived_masked != expected_masked:
            problems.append(f"Masked contributions file differs from the database: {MASKED_PATH}")
        elif expected_masked is None and archived_masked is not None:
            problems.append(f"Unexpected masked contributions file: {MASKED_PATH}")

    for seq in verify_chain():
        problems.append(f"Journal chain invalid at entry {seq}")
    return problems
