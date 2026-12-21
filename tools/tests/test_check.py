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
