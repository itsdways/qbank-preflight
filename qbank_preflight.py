"""Read-only preflight checks for authored question banks."""
import argparse
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import unicodedata
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET


def norm(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def audit(bank, root):
    root = Path(root).resolve()
    issues, ids, stems = [], {}, {}

    def report(row, code, message, level="error"):
        issues.append(dict(row=row, code=code, message=message, level=level))

    if not isinstance(bank, dict) or bank.get("version") != 1 or not isinstance(bank.get("questions"), list):
        report(None, "bank_format", "Expected version 1 and a questions array.")
        return issues
    if not bank["questions"]:
        report(None, "empty_bank", "The question bank contains no questions.")
    for n, q in enumerate(bank["questions"], 1):
        if not isinstance(q, dict):
            report(n, "question_format", "The question must be an object.")
            continue
        for field, seen, code in (("id", ids, "duplicate_id"), ("stem", stems, "duplicate_stem")):
            value = q.get(field)
            if not nonempty(value):
                report(n, "missing_" + field, f"Expected non-empty {field}.")
                continue
            key = value.strip() if field == "id" else norm(value)
            if key in seen:
                report(n, code, f"Matches row {seen[key]}.", "error" if field == "id" else "warning")
            else:
                seen[key] = n
        options = q.get("options")
        valid = isinstance(options, list) and len(options) >= 2 and all(
            isinstance(o, dict) and nonempty(o.get("id")) and nonempty(o.get("text"))
            for o in options)
        if not valid:
            report(n, "options_format", "Expected at least two options with IDs and text.")
        else:
            option_ids = [o["id"].strip() for o in options]
            if len(set(option_ids)) != len(option_ids):
                report(n, "duplicate_option_id", "Option IDs must be distinct.")
            if len({norm(o["text"]) for o in options}) != len(options):
                report(n, "duplicate_option_text", "Two or more choices display the same text.")
            if not nonempty(q.get("answer")) or option_ids.count(q["answer"].strip()) != 1:
                report(n, "answer_reference", "The answer must reference exactly one option ID.")
        figures = q.get("figures", [])
        if not isinstance(figures, list):
            report(n, "figures_format", "Expected figures to be an array.")
            continue
        if q.get("figure_required") is True and not figures:
            report(n, "figure_required", "The question requires a figure but lists none.")
        for i, figure in enumerate(figures, 1):
            if not isinstance(figure, dict) or not nonempty(figure.get("file")):
                report(n, "figure_format", f"Figure {i} needs a relative file path.")
                continue
            name = figure["file"].strip()
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or ":" in name or "\\" in name:
                report(n, "figure_path", f"Figure {i} must point inside the bank folder.")
                continue
            try:
                target = (root / path).resolve()
                if not target.is_relative_to(root):
                    report(n, "figure_path", f"Figure {i} resolves outside the bank folder.")
                    continue
                exists = target.is_file()
            except (OSError, RuntimeError, ValueError):
                exists = False
            if not exists:
                report(n, "figure_missing", f"Figure {i} is missing or is not a file.")
            if not nonempty(figure.get("look_for")):
                report(n, "figure_caption", f"Figure {i} lacks a teaching caption.", "warning")
        if "source" in q and not nonempty(q["source"]):
            report(n, "source_empty", "Source is present but empty.", "warning")
    return issues


class EmbeddedRefs(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.refs = []
        self.parts = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {"src", "href"} and value and value.startswith("@@PLUGINFILE@@/"):
                self.refs.append(unquote(urlsplit(value).path.removeprefix("@@PLUGINFILE@@/")))

    def handle_data(self, data):
        self.parts.append(data)


def audit_moodle(xml):
    # Exports require neither DTDs nor entities beyond XML's built-ins.
    if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise ValueError("DOCTYPE and entity declarations are unsupported.")
    root = ET.fromstring(xml)
    if root.tag != "quiz":
        raise ValueError("Expected a Moodle XML quiz export.")
    issues, ids, stems = [], {}, {}
    supported = 0
    for n, item in enumerate(root.findall("question"), 1):
        if item.get("type") != "multichoice":
            continue
        supported += 1

        def report(code, message, level="error"):
            issues.append(dict(row=n, code=code, message=message, level=level))

        key = item.findtext("idnumber", "").strip()
        if key and key in ids:
            report("duplicate_id", f"Matches row {ids[key]}.")
        if key:
            ids.setdefault(key, n)
        else:
            report("missing_id", "No idnumber in the export; ID collision check unavailable.", "warning")
        stem = EmbeddedRefs(item.findtext("questiontext/text", ""))
        stem_key = norm(" ".join(stem.parts))
        if stem_key and stem_key in stems:
            report("duplicate_stem", f"Matches row {stems[stem_key]}.", "warning")
        if stem_key:
            stems.setdefault(stem_key, n)
        for i, field in enumerate((f for f in item.iter() if f.find("text") is not None), 1):
            html = EmbeddedRefs(field.findtext("text", ""))
            files = {
                (entry.get("path", "/").strip("/") + "/" + entry.get("name", "")).lstrip("/")
                for entry in field.findall("file") if (entry.text or "").strip()
            }
            for j, ref in enumerate(html.refs, 1):
                if ref not in files:
                    report("missing_embedded_file", f"Rich-text field {i}, local attachment {j} is absent.")
        answers = item.findall("answer")
        if len(answers) < 2:
            report("options_format", "Expected at least two answers.")
        try:
            fractions = [Decimal(a.get("fraction", "")) for a in answers]
            if any(not f.is_finite() or abs(f) > 100 for f in fractions):
                raise InvalidOperation
        except InvalidOperation:
            report("invalid_fraction", "An answer has an invalid grading fraction.")
            continue
        if item.findtext("single", "").strip().lower() in {"true", "1"} and fractions.count(100) != 1:
            report("answer_reference", "Expected one 100% answer for a single-answer question.", "warning")
    if not supported:
        issues.append(dict(row=None, code="no_multichoice", message="No supported multichoice questions.", level="error"))
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--format", choices=("json", "moodle-xml"), default="json")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings as well as errors.")
    args = parser.parse_args(argv)
    try:
        payload = args.bank.read_text(encoding="utf-8-sig")
        issues = audit_moodle(payload) if args.format == "moodle-xml" else audit(json.loads(payload), args.bank.parent)
    except (OSError, UnicodeError, ValueError, ET.ParseError):
        print("Unable to read valid UTF-8 data in the selected format.", file=sys.stderr)
        return 2
    failed = any(i["level"] == "error" or args.strict for i in issues)
    print(json.dumps({"pass": not failed, "issues": issues}, indent=2))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
