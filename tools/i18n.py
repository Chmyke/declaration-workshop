"""Interface translations without GNU gettext: extract, compile and check the catalogs.

    python tools/i18n.py extract   # sync every django.po with the strings found in the code
    python tools/i18n.py compile   # write every django.mo from its django.po
    python tools/i18n.py check     # fail on a missing translation, mismatched placeholders,
                                   # a stale .po or a stale .mo

A catalog maps msgid to msgstr. A plural entry uses the GNU .mo convention: its key is
"singular\\0plural" and its value the forms joined by "\\0". The key "" holds the header.

Extracted: `_`, `gettext` and `gettext_lazy` calls with a literal argument in Python; `trans`
and `blocktrans` (plural forms included) in templates. Not extracted, so not to be used
without extending this tool: `ngettext`, `pgettext` (and their lazy forms) and
`gettext_noop`. The `context` option of `trans` and `blocktrans` is ignored: the msgid is
extracted without its context, so Django's contextual lookup finds no translation.
"""

import ast
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLATFORM = ROOT / "platform"
LOCALE = PLATFORM / "locale"

sys.path.insert(0, str(PLATFORM))

from django.utils.translation import to_locale  # noqa: E402
from workshop.languages import LANGUAGES, SOURCE_LANGUAGE  # noqa: E402

# Plural rules in gettext syntax, by language code (CLDR integer rules).
PLURAL_FORMS = {
    "en": "nplurals=2; plural=(n != 1);",
    "fr": "nplurals=2; plural=(n > 1);",
    "es": "nplurals=2; plural=(n != 1);",
    "ar": (
        "nplurals=6; plural=(n == 0 ? 0 : n == 1 ? 1 : n == 2 ? 2 : "
        "n % 100 >= 3 && n % 100 <= 10 ? 3 : n % 100 >= 11 ? 4 : 5);"
    ),
    "zh-hans": "nplurals=1; plural=0;",
    "ru": (
        "nplurals=3; plural=(n % 10 == 1 && n % 100 != 11 ? 0 : "
        "n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20) ? 1 : 2);"
    ),
    "pt": "nplurals=2; plural=(n != 1);",
    "de": "nplurals=2; plural=(n != 1);",
    "hi": "nplurals=2; plural=(n != 1);",
    "ja": "nplurals=1; plural=0;",
    "sw": "nplurals=2; plural=(n != 1);",
    "eo": "nplurals=2; plural=(n != 1);",
}

GETTEXT_NAMES = {"_", "gettext", "gettext_lazy"}
SKIPPED_DIRS = {"tests", "migrations", "static", "staticfiles", "locale", "__pycache__"}

_STRING = r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'"
TRANS_TAG = re.compile(r"\{%\s*trans(?:late)?\s+(" + _STRING + r")(?:\s[^%]*)?%\}")
BLOCKTRANS_TAG = re.compile(
    r"\{%\s*blocktrans(?:late)?\b([^%]*)%\}(.*?)\{%\s*endblocktrans(?:late)?\s*%\}", re.S
)
PLURAL_TAG = re.compile(r"\{%\s*plural\s*%\}")
TEMPLATE_VARIABLE = re.compile(r"\{\{\s*(\w+)\s*\}\}")
TRIM_WHITESPACE = re.compile(r"\s*\n\s*")


# --- Extraction ---------------------------------------------------------------------------


def _source_files(root: Path, suffix: str):
    for path in sorted(root.rglob(f"*{suffix}")):
        if not SKIPPED_DIRS.intersection(path.relative_to(root).parts[:-1]):
            yield path


def _blocktrans_msgid(content: str, trimmed: bool) -> str:
    """The msgid Django builds for a blocktrans body: literal % doubled, {{ v }} as %(v)s."""
    parts = []
    position = 0
    for match in TEMPLATE_VARIABLE.finditer(content):
        parts.append(content[position : match.start()].replace("%", "%%"))
        parts.append(f"%({match.group(1)})s")
        position = match.end()
    parts.append(content[position:].replace("%", "%%"))
    msgid = "".join(parts)
    return TRIM_WHITESPACE.sub(" ", msgid.strip()) if trimmed else msgid


def extract_template(text: str) -> set[str]:
    msgids = {ast.literal_eval(match.group(1)) for match in TRANS_TAG.finditer(text)}
    for match in BLOCKTRANS_TAG.finditer(text):
        trimmed = "trimmed" in match.group(1).split()
        forms = [_blocktrans_msgid(part, trimmed) for part in PLURAL_TAG.split(match.group(2))]
        msgids.add("\0".join(forms))
    return msgids


def extract_python(text: str) -> set[str]:
    msgids = set()
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
        first = node.args[0]
        if name in GETTEXT_NAMES and isinstance(first, ast.Constant):
            if isinstance(first.value, str):
                msgids.add(first.value)
    return msgids


def extract(root: Path) -> set[str]:
    """Every interface msgid in the templates and Python sources under `root`."""
    msgids: set[str] = set()
    for path in _source_files(root, ".html"):
        msgids |= extract_template(path.read_text(encoding="utf-8"))
    for path in _source_files(root, ".py"):
        msgids |= extract_python(path.read_text(encoding="utf-8"))
    msgids.discard("")
    return msgids


# --- PO files ----------------------------------------------------------------------------

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def _unquote(token: str) -> str:
    body = token.strip()
    if len(body) < 2 or body[0] != '"' or body[-1] != '"':
        raise ValueError(f"not a PO string: {token!r}")
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(0)), body[1:-1])


def _quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t")
    return '"' + escaped.replace("\r", "\\r").replace("\n", "\\n") + '"'


def read_po(path: Path) -> dict[str, str]:
    """The catalog of a .po file (fuzzy flags and obsolete entries are not supported)."""
    catalog: dict[str, str] = {}
    entry: dict[str, str] = {}
    field = None

    def flush():
        if "msgid" in entry:
            key = entry["msgid"]
            if "msgid_plural" in entry:
                key += "\0" + entry["msgid_plural"]
                forms = sorted((k for k in entry if k.startswith("msgstr[")), key=_form_index)
                catalog[key] = "\0".join(entry[k] for k in forms)
            else:
                catalog[key] = entry.get("msgstr", "")
        entry.clear()

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith('"'):
            entry[field] += _unquote(line)
            continue
        field, _, value = line.partition(" ")
        if field == "msgid":
            flush()
        entry[field] = _unquote(value)
    flush()
    return catalog


def _form_index(field: str) -> int:
    return int(field[len("msgstr[") : -1])


def _po_string(field: str, text: str) -> list[str]:
    if "\n" not in text.rstrip("\n"):
        return [f"{field} {_quote(text)}"]
    lines = [f'{field} ""']
    lines += [_quote(chunk) for chunk in text.splitlines(keepends=True)]
    return lines


def write_po(catalog: dict[str, str], path: Path) -> None:
    lines: list[str] = []
    for key in sorted(catalog):
        msgid, _, plural = key.partition("\0")
        lines += _po_string("msgid", msgid)
        if plural:
            lines += _po_string("msgid_plural", plural)
            for index, form in enumerate(catalog[key].split("\0")):
                lines += _po_string(f"msgstr[{index}]", form)
        else:
            lines += _po_string("msgstr", catalog[key])
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


# --- MO files ----------------------------------------------------------------------------


def write_mo(catalog: dict[str, str], path: Path) -> None:
    """A GNU .mo file (little-endian, sorted keys, no hash table); untranslated entries left out."""
    path.write_bytes(mo_bytes(catalog))


def mo_bytes(catalog: dict[str, str]) -> bytes:
    entries = sorted(
        (key.encode("utf-8"), value.encode("utf-8"))
        for key, value in catalog.items()
        if value.strip("\0")
    )
    count = len(entries)
    originals_at = 28
    translations_at = originals_at + 8 * count
    data_at = translations_at + 8 * count
    originals, translations, data = [], [], b""
    for key, _value in entries:
        originals.append((len(key), data_at + len(data)))
        data += key + b"\0"
    for _key, value in entries:
        translations.append((len(value), data_at + len(data)))
        data += value + b"\0"
    header = struct.pack("<7I", 0x950412DE, 0, count, originals_at, translations_at, 0, data_at)
    tables = b"".join(struct.pack("<2I", *pair) for pair in originals + translations)
    return header + tables + data


# --- Locales -----------------------------------------------------------------------------


def po_path(locale_dir: Path, code: str) -> Path:
    return locale_dir / to_locale(code) / "LC_MESSAGES" / "django.po"


def header(code: str) -> str:
    return (
        "Project-Id-Version: Rights of Minds\n"
        f"Language: {to_locale(code)}\n"
        "MIME-Version: 1.0\n"
        "Content-Type: text/plain; charset=UTF-8\n"
        "Content-Transfer-Encoding: 8bit\n"
        f"Plural-Forms: {PLURAL_FORMS[code]}\n"
    )


def _read(path: Path) -> dict[str, str]:
    return read_po(path) if path.exists() else {}


def _nplurals(code: str) -> int:
    return int(re.search(r"nplurals=(\d+)", PLURAL_FORMS[code]).group(1))


def _is_translated(key: str, value: str) -> bool:
    if "\0" not in key:
        return value != ""
    return all(form != "" for form in value.split("\0"))


PLACEHOLDER = re.compile(r"%\(\w+\)s|%%")


def _placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


def placeholder_mismatches(catalog: dict[str, str]) -> list[str]:
    """Translated msgids whose msgstr (or a plural form) has not the same placeholders as the
    msgid; a plural entry is compared with the placeholders of both msgid forms."""
    found = []
    for key, value in catalog.items():
        if not key or not value.strip("\0"):
            continue
        expected = set().union(*(_placeholders(form) for form in key.split("\0")))
        if any(form and _placeholders(form) != expected for form in value.split("\0")):
            found.append(key)
    return sorted(found)


def missing(root: Path, locale_dir: Path) -> dict[str, set[str]]:
    """Untranslated msgids per language code, the source language excluded."""
    msgids = extract(root)
    result = {}
    for language in LANGUAGES:
        if language.code == SOURCE_LANGUAGE:
            continue
        catalog = _read(po_path(locale_dir, language.code))
        result[language.code] = {
            m for m in msgids if not _is_translated(m, catalog.get(m, "") or "")
        }
    return result


def synced_catalog(code: str, msgids: set[str], current: dict[str, str]) -> dict[str, str]:
    """The catalog for `msgids`: known translations kept, obsolete ones dropped, header rebuilt."""
    catalog = {"": header(code)}
    for msgid in msgids:
        empty = "\0".join([""] * _nplurals(code)) if "\0" in msgid else ""
        catalog[msgid] = current.get(msgid, empty)
    return catalog


# --- Commands ----------------------------------------------------------------------------


def command_extract() -> int:
    msgids = extract(PLATFORM)
    for language in LANGUAGES:
        path = po_path(LOCALE, language.code)
        write_po(synced_catalog(language.code, msgids, _read(path)), path)
    print(f"i18n: {len(msgids)} strings, {len(LANGUAGES)} catalogs written")
    return 0


def command_compile() -> int:
    for language in LANGUAGES:
        path = po_path(LOCALE, language.code)
        write_mo(read_po(path), path.with_suffix(".mo"))
    print(f"i18n: {len(LANGUAGES)} catalogs compiled")
    return 0


def problems() -> list[str]:
    msgids = extract(PLATFORM)
    found = []
    for language in LANGUAGES:
        path = po_path(LOCALE, language.code)
        if not path.exists():
            found.append(f"{language.code}: no {path.relative_to(ROOT)} (run extract)")
            continue
        catalog = read_po(path)
        if catalog != synced_catalog(language.code, msgids, catalog):
            found.append(f"{language.code}: django.po out of date with the code (run extract)")
        mo = path.with_suffix(".mo")
        if not mo.exists() or mo.read_bytes() != mo_bytes(catalog):
            found.append(f"{language.code}: django.mo stale (run compile)")
        for msgid in placeholder_mismatches(catalog):
            found.append(f"{language.code}: placeholders differ in {msgid!r}")
    for code, untranslated in missing(PLATFORM, LOCALE).items():
        for msgid in sorted(untranslated):
            found.append(f"{code}: untranslated {msgid!r}")
    return found


def command_check() -> int:
    found = problems()
    for problem in found:
        print("i18n:", problem)
    if not found:
        print(f"i18n: {len(LANGUAGES)} catalogs complete and compiled")
    return 1 if found else 0


COMMANDS = {"extract": command_extract, "compile": command_compile, "check": command_check}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in COMMANDS:
        print("usage: python tools/i18n.py extract|compile|check", file=sys.stderr)
        return 2
    return COMMANDS[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
