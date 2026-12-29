import copy
import json
from pathlib import Path
import tempfile
import unittest
from qbank_preflight import audit, audit_moodle

FIXTURE = Path(__file__).parent / "examples"


class PreflightTest(unittest.TestCase):
    def bank(self):
        return json.loads((FIXTURE / "bank.json").read_text())

    def test_examples_pass(self):
        self.assertEqual(audit(self.bank(), FIXTURE), [])

    def test_duplicate_and_broken_answer(self):
        bank = self.bank()
        second = copy.deepcopy(bank["questions"][0])
        second["stem"] = second["stem"].lower()
        second["answer"] = "C"
        bank["questions"].append(second)
        self.assertEqual({x["code"] for x in audit(bank, FIXTURE)}, {
            "duplicate_id", "duplicate_stem", "answer_reference"})

    def test_missing_figure_and_caption(self):
        bank = self.bank()
        bank["questions"][0]["figures"] = [{"file": "missing.svg"}]
        self.assertEqual({x["code"] for x in audit(bank, FIXTURE)}, {
            "figure_missing", "figure_caption"})
        bank["questions"][0]["figures"] = []
        self.assertEqual(audit(bank, FIXTURE)[0]["code"], "figure_required")

    def test_external_symlink_not_followed(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            outside = root / "outside.svg"
            outside.write_text("example")
            package = root / "bank"
            package.mkdir()
            (package / "circle.svg").symlink_to(outside)
            self.assertEqual(audit(self.bank(), package)[0]["code"], "figure_path")

    def test_moodle_example_and_attachment_failure(self):
        xml = (FIXTURE / "moodle.xml").read_text()
        self.assertEqual(audit_moodle(xml), [])
        self.assertEqual(audit_moodle(xml.replace('name="circle.svg"', 'name="other.svg"'))[0]["code"],
                         "missing_embedded_file")
        with self.assertRaises(ValueError):
            audit_moodle("<!DOCTYPE quiz><quiz/>")

    def test_empty_and_malformed_banks(self):
        self.assertEqual(audit([], FIXTURE)[0]["code"], "bank_format")
        self.assertEqual(audit({"version": 1, "questions": []}, FIXTURE)[0]["code"], "empty_bank")


if __name__ == "__main__":
    unittest.main()
