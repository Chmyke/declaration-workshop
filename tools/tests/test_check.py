import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check  # noqa: E402


def test_check_runs_interface_detector():
    joined = [" ".join(c) for c in check.steps()]
    assert any(
        "check-interface.ps1" in c and "-TokensName tokens.css" in c and "-Mode strict" in c
        for c in joined
    )


def test_check_runs_translation_check_and_tool_tests():
    joined = [" ".join(c) for c in check.steps()]
    assert any(c.endswith("tools/i18n.py check") for c in joined)
    assert any("pytest" in c and "tools/tests" in c for c in joined)
