# QBank Preflight

A small, local release check for **independently authored** multiple-choice question banks. Catch missing figures, duplicated IDs that can collide in imports, and answer keys that do not point to a choice before learners see the release. No question bank or textbook content is included.

## Try it

Requires Python 3.10+. No dependencies, telemetry, or network calls.

```sh
python3 qbank_preflight.py examples/bank.json
python3 -m unittest -v
```

Export a JSON object with `"version": 1` and a `questions` array. Each question has an `id`, a `stem`, an `options` array of objects with `id` and `text`, and an `answer` holding the correct option ID. Optional fields: `source` (a label), `figure_required` (boolean), and `figures` (objects with `file` relative to the bank and a short `look_for` teaching caption). The repository includes a complete example.

Exit codes: 0 pass, 1 findings failed the check, 2 invalid invocation or unreadable JSON. Use `--strict` to fail on warnings. The report uses row numbers and does not print stems or figure paths. It does not modify any input.

This is a release check, not a quiz app, QTI importer, plagiarism detector, or answer validator. Duplicate stems are exact after case/whitespace normalization and are warnings because related questions may legitimately share a stem. Answer checks verify links, not subject-matter correctness. Figure checks verify file presence, not image content or licensing. Keep human subject and visual review in the release process.

## Moodle XML pre-import check

```sh
python3 qbank_preflight.py --format moodle-xml examples/moodle.xml
```

This mode reads Moodle XML `multichoice` questions. It checks `idnumber` collisions, duplicate normalized stem text, and missing embedded files referenced with `@@PLUGINFILE@@` in rich-text fields. It flags unusual 100% keys for single-answer questions as warnings. It does not validate the complete export, cross-check external URLs, or verify file payloads or question types other than multiple choice. Use the platform's own import and grading tests too.

## Why another tool?

[TAO's QTI test runner](https://github.com/oat-sa/extension-tao-testqti) and [Moodle](https://github.com/moodle/moodle) serve and manage tests. For an example of the narrower release problem, a [Canvas-to-Moodle converter](https://github.com/jafranks662/canvas-qti-to-moodle-xml) documents missing images and merged duplicate identifiers. This project is a small preflight step for teams with Moodle XML or their own JSON exports, not a replacement for those platforms.

MIT. Contributions: please report problems with synthetic, shareable examples rather than private or recalled exam questions.
