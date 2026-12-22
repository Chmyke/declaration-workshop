"""A decision offers its options as equals: no option is styled as the expected answer."""

import re
from collections import defaultdict
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[2]
BUTTON = re.compile(r"<button\b[^>]*>", re.S)
ATTRIBUTE = re.compile(r'([\w-]+)="([^"]*)"')


def _decision_buttons() -> dict[tuple[str, str], list[str]]:
    """Classes of submit buttons sharing a `name` in one template, keyed by (template, name)."""
    groups = defaultdict(list)
    for template in PLATFORM.glob("*/templates/**/*.html"):
        for tag in BUTTON.findall(template.read_text(encoding="utf-8")):
            attributes = dict(ATTRIBUTE.findall(tag))
            if "name" in attributes and "value" in attributes:
                key = (template.relative_to(PLATFORM).as_posix(), attributes["name"])
                groups[key].append(attributes.get("class", ""))
    return {key: classes for key, classes in groups.items() if len(classes) > 1}


def test_paired_decision_buttons_share_their_classes():
    pairs = _decision_buttons()
    names = {name for _template, name in pairs}
    assert {"approve", "uphold", "decision"} <= names, names
    for key, classes in pairs.items():
        assert len(set(classes)) == 1, (key, classes)
        assert "btn--primary" not in classes[0], key
