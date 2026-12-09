import logging
import subprocess

import pytest
from accounts.models import User
from amendments.services import propose_founding
from amendments.tests.factories import make_amendment
from archive import services
from archive.services import export, export_after_adoption_receiver, verify_archive
from committee import services as committee_services
from committee.signals import amendment_adopted
from declaration.models import Article
from declaration.services import current_version
from declaration.tests.factories import make_version
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from journal.models import JournalEntry
from journal.tests.helpers import raw_update_payload

pytestmark = pytest.mark.django_db


def make_user(handle, committee=False):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        email=f"{handle}@example.org",
        password="pw-123456!",
        is_committee=committee,
        licence_accepted_at=timezone.now(),
    )


@pytest.fixture
def repo(tmp_path):
    return tmp_path / "archive"


@pytest.fixture
def board(db):
    return [make_user(f"c{i}", committee=True) for i in range(1, 6)]


@pytest.fixture
def adopted(board):
    """An amendment adopted through the committee flow; returns (amendment, article)."""
    version = make_version("a", 1, 1, "Rights", "old text")
    amendment = make_amendment(make_user("member"), version, title="New rights", body="new text")
    review = committee_services.open_review(amendment, board[0])
    for member in board[:3]:
        committee_services.cast_vote(review, member, True)
    committee_services.close_review(review, board[0], "Clearer wording.")
    return amendment


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout


def commit_count(repo):
    return int(git(repo, "rev-list", "--count", "HEAD").strip())


def test_export_writes_expected_files_and_commits(repo, adopted):
    commit = export(repo, adopted.pk)
    assert commit == git(repo, "rev-parse", "HEAD").strip()
    assert (repo / "articles" / "01-a.md").read_bytes() == b"# New rights\n\nnew text\n"
    hashes = (repo / "journal" / "hashes.txt").read_text(encoding="utf-8").splitlines()
    assert hashes == [f"{e.seq} {e.hash}" for e in JournalEntry.objects.order_by("seq")]
    licence = (repo / "LICENSE").read_text(encoding="utf-8")
    assert "https://creativecommons.org/licenses/by-sa/4.0/legalcode" in licence
    assert b"\r" not in (repo / "articles" / "01-a.md").read_bytes()
    assert git(repo, "config", "core.autocrlf").strip() == "false"


def test_commit_message_and_identity_without_email(repo, adopted):
    export(repo, adopted.pk)
    message = git(repo, "log", "-1", "--format=%B")
    assert message.startswith(f"Adopt amendment #{adopted.pk}: New rights\n\nClearer wording.\n")
    assert "Signed: c1, c2, c3" in message
    assert git(repo, "log", "-1", "--format=%an <%ae>|%cn <%ce>").strip() == (
        "Declaration Workshop <archive@invalid>|Declaration Workshop <archive@invalid>"
    )
    tracked = git(repo, "ls-files").split()
    content = message + "".join((repo / name).read_text(encoding="utf-8") for name in tracked)
    assert "@" not in message
    assert "example.org" not in content
    assert git(repo, "config", "--local", "user.email").strip() == "archive@invalid"


def test_founding_amendment_title(repo, board):
    amendment = propose_founding(
        board[0], [{"key": "one", "position": 1, "title": "One", "body": "First."}], "Start."
    )
    review = committee_services.open_review(amendment, board[1])
    for member in board[1:4]:
        committee_services.cast_vote(review, member, True)
    committee_services.close_review(review, board[1], "Founding.")
    export(repo, amendment.pk)
    assert git(repo, "log", "-1", "--format=%s").strip() == (
        f"Adopt amendment #{amendment.pk}: Founding text"
    )


def test_second_export_without_change_is_noop(repo, adopted):
    export(repo, adopted.pk)
    assert export(repo) is None
    assert commit_count(repo) == 1


def test_sync_message_without_amendment(repo):
    make_version("a", 1, 1, "A", "text")
    export(repo)
    assert git(repo, "log", "-1", "--format=%s").strip() == "Sync archive"


def test_removed_article_file_is_deleted(repo):
    make_version("a", 1, 1, "A", "text")
    make_version("b", 1, 2, "B", "text")
    export(repo)
    make_version("b", 2, 2, "B", "text", is_deleted=True)
    export(repo)
    assert not (repo / "articles" / "02-b.md").exists()
    assert (repo / "articles" / "01-a.md").exists()


def test_interrupted_export_resumes_with_single_commit(repo, adopted, monkeypatch):
    export(repo)
    make_version("a", 3, 1, "A2", "later")
    real_git = services._git

    def failing_git(repo_path, *args, **kwargs):
        if args[0] == "commit":
            raise RuntimeError("interrupted")
        return real_git(repo_path, *args, **kwargs)

    monkeypatch.setattr(services, "_git", failing_git)
    with pytest.raises(RuntimeError):
        export(repo)
    assert commit_count(repo) == 1
    monkeypatch.setattr(services, "_git", real_git)
    assert export(repo) is not None
    assert commit_count(repo) == 2
    assert verify_archive(repo) == []
    assert export(repo) is None


def commit_all(repo, message="manual"):
    git(repo, "add", "-A")
    git(
        repo,
        "-c",
        "user.name=x",
        "-c",
        "user.email=x@invalid",
        "commit",
        "-q",
        "-m",
        message,
    )


def test_verify_archive_detects_committed_edits(repo, adopted):
    export(repo, adopted.pk)
    assert verify_archive(repo) == []

    article = repo / "articles" / "01-a.md"
    original = article.read_bytes()
    article.write_bytes(b"# Tampered\n\nx\n")
    commit_all(repo)
    assert any("01-a.md" in p for p in verify_archive(repo))
    article.unlink()
    commit_all(repo)
    assert any("missing" in p and "01-a.md" in p for p in verify_archive(repo))
    article.write_bytes(original)
    (repo / "articles" / "09-extra.md").write_bytes(b"x")
    commit_all(repo)
    assert any("09-extra.md" in p for p in verify_archive(repo))
    (repo / "articles" / "09-extra.md").unlink()
    commit_all(repo)
    assert verify_archive(repo) == []

    hashes = repo / "journal" / "hashes.txt"
    lines = hashes.read_text(encoding="utf-8").splitlines()
    hashes.write_text("\n".join(lines[1:]) + "\n", encoding="utf-8")
    commit_all(repo)
    assert any("missing for entry 1" in p for p in verify_archive(repo))
    hashes.write_text("\n".join([*lines, "999 abc"]) + "\n", encoding="utf-8")
    commit_all(repo)
    assert any("Unexpected journal hash for entry 999" in p for p in verify_archive(repo))
    hashes.write_text("\n".join(["1 bad", *lines[1:]]) + "\n", encoding="utf-8")
    commit_all(repo)
    assert any("differs for entry 1" in p for p in verify_archive(repo))


def test_verify_archive_reports_uncommitted_state(repo, adopted):
    export(repo, adopted.pk)
    make_version("a", 3, 1, "A3", "later")
    # Correct files written but never committed (e.g. a swallowed commit failure).
    services._write(repo / "articles" / "01-a.md", b"# A3\n\nlater\n")
    services._write(repo / "journal" / "hashes.txt", services._hashes_file())
    problems = verify_archive(repo)
    assert any("uncommitted" in p.lower() for p in problems)
    assert any("01-a.md" in p for p in problems)  # HEAD still holds the old text


def test_verify_archive_reports_dirty_tree_after_reverted_tamper(repo, adopted):
    export(repo, adopted.pk)
    (repo / "scratch.txt").write_text("x", encoding="utf-8")
    assert any("uncommitted" in p.lower() for p in verify_archive(repo))


def test_verify_archive_without_head(repo, adopted):
    services._init_repo(repo)
    assert any("no commit" in p.lower() for p in verify_archive(repo))


def test_export_refuses_unsafe_article_key(repo):
    make_version("../evil", 1, 1, "Evil", "x")
    with pytest.raises(ValueError):
        export(repo)
    assert not (repo.parent / "evil.md").exists()
    assert not any(repo.rglob("*evil*"))


def test_propose_founding_refuses_non_slug_keys(board):
    for key in ["../x", "a/b", "", "a b"]:
        with pytest.raises(ValidationError):
            propose_founding(
                board[0], [{"key": key, "position": 1, "title": "T", "body": "B"}], "r"
            )


def test_git_ignores_ambient_repo_variables(repo, tmp_path, monkeypatch):
    make_version("a", 1, 1, "A", "text")
    other = tmp_path / "other"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    export(repo)
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_WORK_TREE")
    assert (repo / ".git").is_dir()
    assert git(repo, "ls-files").split()[0] == "LICENSE" or "articles/01-a.md" in git(
        repo, "ls-files"
    )
    assert not (other / "articles").exists()


def test_git_calls_have_a_timeout(repo, monkeypatch):
    seen = {}

    def fake_run(*args, **kwargs):
        seen.update(kwargs)
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(services.subprocess, "run", fake_run)
    with pytest.raises(subprocess.TimeoutExpired):
        services._git(repo, "status")
    assert seen["timeout"] == services.GIT_TIMEOUT


def test_verify_archive_reports_altered_journal_entry(repo, adopted):
    export(repo, adopted.pk)
    entry = JournalEntry.objects.order_by("seq").first()
    raw_update_payload(entry.seq, {"forged": True})
    problems = verify_archive(repo)
    assert any(f"chain invalid at entry {entry.seq}" in p for p in problems)


def test_receiver_exports_after_adoption(repo, board, settings, django_capture_on_commit_callbacks):
    settings.ARCHIVE_PATH = str(repo)
    settings.ARCHIVE_REMOTE = ""
    version = make_version("a", 1, 1, "Rights", "old")
    amendment = make_amendment(make_user("member"), version, title="New", body="new")
    with django_capture_on_commit_callbacks(execute=True):
        review = committee_services.open_review(amendment, board[0])
        for member in board[:3]:
            committee_services.cast_vote(review, member, True)
        committee_services.close_review(review, board[0], "Ok.")
    assert git(repo, "log", "-1", "--format=%s").strip() == f"Adopt amendment #{amendment.pk}: New"
    assert verify_archive(repo) == []


def test_receiver_swallows_and_logs_failure(repo, adopted, settings, caplog, monkeypatch):
    settings.ARCHIVE_PATH = str(repo)

    def boom(*args, **kwargs):
        raise RuntimeError("git exploded")

    monkeypatch.setattr(services, "export", boom)
    with caplog.at_level(logging.ERROR, logger="archive.services"):
        amendment_adopted.send(sender=type(adopted), amendment_id=adopted.pk)
    assert "Archive export failed" in caplog.text
    # The signal is connected through the app config.
    assert amendment_adopted.has_listeners()
    export_after_adoption_receiver(None, adopted.pk)  # direct call also never raises


def test_receiver_warns_when_path_unset(adopted, settings, caplog):
    settings.ARCHIVE_PATH = ""
    with caplog.at_level(logging.WARNING, logger="archive.services"):
        assert services.export_after_adoption(adopted.pk) is None
    assert "ARCHIVE_PATH is not set" in caplog.text


def test_export_after_adoption_pushes_to_remote(tmp_path, adopted, settings):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)
    repo = tmp_path / "archive"
    settings.ARCHIVE_PATH = str(repo)
    settings.ARCHIVE_REMOTE = str(remote)
    commit = services.export_after_adoption(adopted.pk)
    pushed = git(remote, "rev-parse", "main").strip()
    assert pushed == commit


def test_commands(repo, adopted, capsys):
    call_command("export_archive", path=str(repo))
    call_command("check_archive", path=str(repo))
    (repo / "articles" / "01-a.md").write_bytes(b"changed\n")
    with pytest.raises(CommandError):
        call_command("check_archive", path=str(repo))


def test_commands_require_a_path(settings):
    settings.ARCHIVE_PATH = ""
    with pytest.raises(CommandError):
        call_command("check_archive")


def test_current_version_unaffected_by_export(repo, adopted):
    export(repo, adopted.pk)
    assert current_version(Article.objects.get()).title == "New rights"


def test_push_failure_log_never_contains_the_remote(tmp_path, adopted, settings, caplog):
    """The remote URL may embed a credential: a failed push is logged redacted."""
    secret_remote = str(tmp_path / "missing-SECRET-TOKEN.git")
    settings.ARCHIVE_PATH = str(tmp_path / "archive")
    settings.ARCHIVE_REMOTE = secret_remote
    with caplog.at_level(logging.ERROR, logger="archive.services"):
        export_after_adoption_receiver(None, adopted.pk)
    assert "Archive export failed" in caplog.text
    assert "push" in caplog.text and "<remote>" in caplog.text
    assert "SECRET-TOKEN" not in caplog.text
