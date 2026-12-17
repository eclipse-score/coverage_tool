# *******************************************************************************
# Copyright (c) 2026 Contributors to the Eclipse Foundation
#
# See the NOTICE file(s) distributed with this work for additional
# information regarding copyright ownership.
#
# This program and the accompanying materials are made available under the
# terms of the Apache License Version 2.0 which is available at
# https://www.apache.org/licenses/LICENSE-2.0
#
# SPDX-License-Identifier: Apache-2.0
# *******************************************************************************
"""Unit tests for generate_coverage_html: the gate primitives and the end-to-end flow.

The end-to-end tests run against a synthetic consumer workspace: a fake
reporter zip (html_report/ + lcov_report/lcov.dat) under
bazel-out/_coverage/ and a fake bazel-testlogs tree. The justification tools
are replaced by fakes where the HTML post-processing itself is out of scope.
"""
# Test modules: docstrings on every test method add nothing, tests exercise
# private helpers on purpose, TemporaryDirectory is closed in tearDown, and setUp
# fixtures are attributes.
# pylint: disable=missing-function-docstring,missing-class-docstring,protected-access,consider-using-with
# pylint: disable=too-many-instance-attributes

import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path
from unittest import mock

from score_coverage import generate_coverage_html as gch
from tests.unit.score_coverage.traceability import add_test_properties, verifies

LCOV_25_PERCENT = (
    "SF:src/covered.cpp\nDA:1,1\nDA:2,1\nLF:10\nLH:5\nend_of_record\n"
    "SF:src/uncovered.cpp\nDA:1,0\nLF:10\nLH:0\nend_of_record\n"
)


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


COBERTURA_STUB = "<coverage/>"


def _make_workspace(
    root: Path,
    lcov: str = LCOV_25_PERCENT,
    with_html: bool = True,
    with_testlogs: bool = True,
    unmapped: str | None = "",
    with_cobertura: bool = True,
) -> Path:
    """Create a fake consumer workspace with a reporter zip and test logs."""
    report = root / gch.COVERAGE_REPORT_REL
    report.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(report, "w") as zf:
        if with_html:
            zf.writestr("html_report/index.html", "<html>report</html>")
            zf.writestr("html_report/style.css", "body {}")
        zf.writestr("lcov_report/lcov.dat", lcov)
        if with_cobertura:
            zf.writestr("cobertura_report/cobertura.xml", COBERTURA_STUB)
        zf.writestr("text_report/summary.txt", "TOTAL 50%")
        if unmapped is not None:
            zf.writestr("text_report/unmapped_files.txt", unmapped)
    if with_testlogs:
        _write(root / "bazel-testlogs" / "pkg" / "some_test" / "test.xml", "<testsuites/>")
        _write(root / "bazel-testlogs" / "pkg" / "some_test" / "test.log", "log")
    return root


def _run(root: Path, argv, environ) -> tuple:
    """Run the tool quietly, returning (rc, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = gch.run(gch.parse_args(argv), root, environ)
    return rc, out.getvalue(), err.getvalue()


@verifies("tool_req__coverage_gate", derivation="boundary-values")
class ParseThresholdTest(unittest.TestCase):
    def test_default_is_100(self):
        self.assertEqual(gch.parse_threshold(None), Fraction(100))
        self.assertEqual(gch.parse_threshold(""), Fraction(100))
        self.assertEqual(gch.parse_threshold("  "), Fraction(100))
        self.assertIsInstance(gch.parse_threshold(None), Fraction)

    def test_numbers(self):
        self.assertEqual(gch.parse_threshold("85"), Fraction(85))
        self.assertEqual(gch.parse_threshold("99.5"), Fraction(199, 2))
        self.assertEqual(gch.parse_threshold("0"), Fraction(0))
        self.assertEqual(gch.parse_threshold("100"), Fraction(100))
        self.assertEqual(gch.parse_threshold("1e2"), Fraction(100))
        self.assertIsInstance(gch.parse_threshold("85"), Fraction)

    def test_decimal_text_is_taken_exactly(self):
        # The double nearest to 99.995 is a different number than 99995/1000.
        self.assertEqual(gch.parse_threshold("99.995"), Fraction(99995, 1000))

    def test_more_digits_than_a_double_holds_are_honoured(self):
        # As doubles these two thresholds are the same number, and so are the last one and 100.
        self.assertEqual(gch.parse_threshold("33.33333333333333334"), Fraction(3333333333333333334, 10**17))
        self.assertLess(gch.parse_threshold("33.33333333333333333"), gch.parse_threshold("33.33333333333333334"))
        self.assertLess(gch.parse_threshold("99.99999999999999999999"), 100)


@verifies("tool_req__coverage_no_verdict", derivation="boundary-values")
class InvalidThresholdTest(unittest.TestCase):
    def test_garbage_is_an_error_not_a_permissive_gate(self):
        for bad in ["abc", "85%", "1e999", "nan", "-1", "100.01", "inf", "1/2"]:
            with self.subTest(bad=bad), self.assertRaises(gch.GenerateError):
                gch.parse_threshold(bad)

    def test_message_tells_a_non_number_from_a_number_outside_the_range(self):
        for bad in ["abc", "85%", "1/2"]:
            with self.subTest(bad=bad), self.assertRaisesRegex(gch.GenerateError, "must be a number"):
                gch.parse_threshold(bad)
        # The last two leave the range by less than a double resolves: as doubles they are 100.0 and -0.0.
        for bad in ["1e999", "nan", "inf", "-inf", "-1", "100.01", "100.00000000000000000001", "-1e-400"]:
            with self.subTest(bad=bad), self.assertRaisesRegex(gch.GenerateError, r"must be within \[0, 100\]"):
                gch.parse_threshold(bad)

    def test_spellings_only_the_decimal_parser_would_read_stay_errors(self):
        # Stray underscores and signalling NaNs were never numbers for the gate.
        for bad in ["85_", "_85", "8__5", "_+5", "1._", "snan", "nan123"]:
            with self.subTest(bad=bad), self.assertRaisesRegex(gch.GenerateError, "must be a number"):
                gch.parse_threshold(bad)
        # A single underscore between digits always was one.
        self.assertEqual(gch.parse_threshold("8_5"), Fraction(85))

    def test_exponent_beyond_the_decimal_range_is_an_error(self):
        # float() reads the first three as 0 and the last as infinity; none has an exact value here.
        for bad in [
            "0e9999999999999999999",
            "0e-9999999999999999999",
            "1e-9999999999999999999",
            "1e9999999999999999999",
        ]:
            with self.subTest(bad=bad), self.assertRaisesRegex(gch.GenerateError, "exponent out of range"):
                gch.parse_threshold(bad)

    def test_more_decimal_places_than_the_limit_are_an_error(self):
        # The limit bounds the exact conversion: 1e-999999999 would become an integer of a billion digits.
        self.assertEqual(gch.MAX_THRESHOLD_DECIMALS, 100)
        for bad in ["1e-101", "0." + "0" * 100 + "1", "50." + "0" * 101, "0e-101", "1e-100000"]:
            with (
                self.subTest(bad=bad[:12]),
                self.assertRaisesRegex(gch.GenerateError, "must not have more than 100 decimal places"),
            ):
                gch.parse_threshold(bad)
        # Exactly 100 decimal places are read, with every digit.
        self.assertEqual(gch.parse_threshold("1e-100"), Fraction(1, 10**100))
        self.assertEqual(gch.parse_threshold("99." + "9" * 100), 100 - Fraction(1, 10**100))


@verifies("tool_req__coverage_gate", "tool_req__coverage_no_verdict")
class RawLineCoverageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sums_all_records(self):
        lcov = _write(self.root / "lcov.dat", LCOV_25_PERCENT)
        self.assertEqual(gch.raw_line_coverage_from_lcov(lcov), Fraction(25))

    def test_baseline_only_records_count_towards_the_denominator(self):
        lcov = _write(self.root / "lcov.dat", "SF:a\nLF:1\nLH:1\nend_of_record\nSF:b\nLF:1\nLH:0\nend_of_record\n")
        self.assertEqual(gch.raw_line_coverage_from_lcov(lcov), Fraction(50))

    def test_result_is_not_rounded(self):
        lcov = _write(self.root / "lcov.dat", "SF:a\nLF:200000\nLH:199999\nend_of_record\n")
        pct = gch.raw_line_coverage_from_lcov(lcov)
        self.assertLess(pct, 100)
        self.assertEqual(f"{float(pct):.2f}", "100.00")  # the printed value rounds up, the gate value must not

    def test_result_is_the_exact_ratio(self):
        # 100/3 has neither a finite binary nor a finite decimal expansion: a float on the way changes the value.
        lcov = _write(self.root / "lcov.dat", "SF:a\nLF:3\nLH:1\nend_of_record\n")
        pct = gch.raw_line_coverage_from_lcov(lcov)
        self.assertIsInstance(pct, Fraction)
        self.assertEqual(pct, Fraction(100, 3))

    def test_missing_file(self):
        with self.assertRaises(gch.GenerateError):
            gch.raw_line_coverage_from_lcov(self.root / "nope.dat")

    def test_no_instrumented_lines_is_an_error(self):
        lcov = _write(self.root / "lcov.dat", "SF:a\nLF:0\nLH:0\nend_of_record\n")
        with self.assertRaises(gch.GenerateError):
            gch.raw_line_coverage_from_lcov(lcov)
        empty = _write(self.root / "empty.dat", "")
        with self.assertRaises(gch.GenerateError):
            gch.raw_line_coverage_from_lcov(empty)

    def test_corrupt_records_are_errors(self):
        for content in ["SF:a\nLF:1\nLH:2\nend_of_record\n", "SF:a\nLF:x\nLH:0\n", "SF:a\nLF:5\nLH:-1\n"]:
            with self.subTest(content=content):
                lcov = _write(self.root / "lcov.dat", content)
                with self.assertRaises(gch.GenerateError):
                    gch.raw_line_coverage_from_lcov(lcov)


@verifies("tool_req__coverage_gate", "tool_req__coverage_no_verdict")
class EffectiveLineCoverageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _report(self, payload) -> Path:
        return _write(self.root / "report.json", json.dumps(payload))

    def test_reads_summary_value(self):
        path = self._report({"summary": {"effective_line_coverage_pct": 61.76}})
        # The double nearest to 61.76 is a different number than 6176/100.
        self.assertEqual(gch.effective_line_coverage_from_report(path), Fraction(6176, 100))

    def test_integer_is_accepted(self):
        path = self._report({"summary": {"effective_line_coverage_pct": 100}})
        pct = gch.effective_line_coverage_from_report(path)
        self.assertIsInstance(pct, Fraction)
        self.assertEqual(pct, Fraction(100))

    def _literal(self, literal: str) -> Path:
        return _write(self.root / "report.json", f'{{"summary": {{"effective_line_coverage_pct": {literal}}}}}')

    def test_more_digits_than_a_double_holds_are_honoured(self):
        # As a double this literal is 100.0.
        pct = gch.effective_line_coverage_from_report(self._literal("99.99999999999999999"))
        self.assertEqual(pct, Fraction(9999999999999999999, 10**17))
        self.assertLess(pct, 100)

    def test_literals_without_an_exact_value_yield_no_verdict(self):
        # NaN and the infinities are no JSON, but Python reads them; the last exponent is
        # beyond what the decimal module represents.
        for literal in ["NaN", "Infinity", "-Infinity", "1e1000000000000000000"]:
            with self.subTest(literal=literal), self.assertRaises(gch.GenerateError):
                gch.effective_line_coverage_from_report(self._literal(literal))

    def test_missing_report(self):
        with self.assertRaises(gch.GenerateError):
            gch.effective_line_coverage_from_report(self.root / "missing.json")

    def test_malformed_reports(self):
        for payload in [
            {},
            {"summary": {}},
            {"summary": {"effective_line_coverage_pct": "95"}},
            {"summary": {"effective_line_coverage_pct": None}},
            {"summary": {"effective_line_coverage_pct": True}},
        ]:
            with self.subTest(payload=payload), self.assertRaises(gch.GenerateError):
                gch.effective_line_coverage_from_report(self._report(payload))
        bad_json = _write(self.root / "report.json", "{not json")
        with self.assertRaises(gch.GenerateError):
            gch.effective_line_coverage_from_report(bad_json)


@verifies("tool_req__coverage_gate", derivation="boundary-values")
class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _raw_verdict(self, hit: int, found: int, threshold: str) -> bool:
        """The raw gate's verdict for LH/LF totals and a COVERAGE_THRESHOLD text, through all its primitives."""
        lcov = _write(self.root / "lcov.dat", f"SF:a\nLF:{found}\nLH:{hit}\nend_of_record\n")
        return gch.gate_passes(gch.raw_line_coverage_from_lcov(lcov), gch.parse_threshold(threshold))

    def test_boundaries(self):
        self.assertTrue(gch.gate_passes(Fraction(100), Fraction(100)))
        self.assertTrue(gch.gate_passes(Fraction(85), Fraction(85)))
        self.assertTrue(gch.gate_passes(Fraction(0), Fraction(0)))
        self.assertFalse(gch.gate_passes(Fraction(99995, 1000), Fraction(100)))
        self.assertFalse(gch.gate_passes(Fraction(84999, 1000), Fraction(85)))

    def test_ratio_equal_to_the_threshold_passes_and_the_next_ratio_below_fails(self):
        # 19999/20000 is exactly 99.995 %. The second ratio lies 5e-15 percentage points below
        # it, closer than two doubles near 100 can be (1.4e-14).
        self.assertTrue(self._raw_verdict(19999, 20000, "99.995"))
        self.assertFalse(self._raw_verdict(19999 * 10**12 - 1, 20000 * 10**12, "99.995"))

    def test_verdict_does_not_depend_on_how_a_float_percentage_would_be_formed(self):
        # 57 / 100 * 100.0 is 56.99999999999999 while 100.0 * 57 / 100 is 57.0: a float
        # gate decides this ratio, which equals the threshold, by its order of evaluation.
        self.assertTrue(self._raw_verdict(57, 100, "57"))
        # 100/3 and the first threshold are the same double (33.333333333333336): a float
        # gate passes a ratio that lies below the threshold.
        self.assertFalse(self._raw_verdict(1, 3, "33.33333333333333334"))
        self.assertTrue(self._raw_verdict(1, 3, "33.33333333333333333"))


class ParseArgsTest(unittest.TestCase):
    @add_test_properties(partially_verifies=[], test_type="interface-test", derivation_technique="design-analysis")
    def test_defaults(self):
        """The CLI assigns its documented defaults when no arguments are given."""
        opts = gch.parse_args([])
        self.assertIsNone(opts.yaml)
        self.assertIsNone(opts.archive)
        self.assertIsNone(opts.archive_dir)
        self.assertEqual(opts.platform, "linux")
        self.assertEqual(opts.testlogs_subdir, "")
        self.assertIsNone(opts.summary_md)
        self.assertIsNone(opts.output_dir)

    @add_test_properties(partially_verifies=[], test_type="interface-test", derivation_technique="design-analysis")
    def test_all_flags(self):
        """The CLI parses the supported options and positional output directory."""
        opts = gch.parse_args(
            [
                "--yaml",
                "j.yaml",
                "--archive",
                "cov",
                "--archive-dir",
                "d",
                "--platform",
                "qnx",
                "--testlogs-subdir",
                "score",
                "--summary-md",
                "s.md",
                "out",
            ]
        )
        self.assertEqual((opts.yaml, opts.archive, opts.archive_dir), ("j.yaml", "cov", "d"))
        self.assertEqual(
            (opts.platform, opts.testlogs_subdir, opts.summary_md, opts.output_dir), ("qnx", "score", "s.md", "out")
        )

    @add_test_properties(partially_verifies=[], test_type="interface-test", derivation_technique="design-analysis")
    def test_unknown_platform_rejected(self):
        """The CLI rejects a platform outside its supported choices."""
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            gch.parse_args(["--platform", "windows"])


@verifies("tool_req__coverage_gate", "tool_req__coverage_archive")
class RunWithoutYamlTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = _make_workspace(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_gate_passes_at_low_threshold_and_writes_html(self):
        rc, out, _ = _run(self.root, [], {"COVERAGE_THRESHOLD": "10"})
        self.assertEqual(rc, gch.EXIT_OK)
        self.assertTrue((self.root / "coverage_linux" / "index.html").is_file())
        self.assertIn("Raw line coverage: 25.00%", out)

    def test_gate_fails_at_default_threshold(self):
        rc, _, err = _run(self.root, [], {})
        self.assertEqual(rc, gch.EXIT_GATE_FAILED)
        self.assertIn("Raw coverage 25.00% is below threshold 100%", err)

    def test_gate_fails_exactly_below_threshold(self):
        rc, _, _ = _run(self.root, [], {"COVERAGE_THRESHOLD": "25.01"})
        self.assertEqual(rc, gch.EXIT_GATE_FAILED)
        rc, _, _ = _run(self.root, [], {"COVERAGE_THRESHOLD": "25"})
        self.assertEqual(rc, gch.EXIT_OK)

    def test_gate_compares_exactly(self):
        # 100/3 % against two thresholds that are the same double.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_workspace(Path(tmp), lcov="SF:a\nLF:3\nLH:1\nend_of_record\n")
            rc, _, _ = _run(root, [], {"COVERAGE_THRESHOLD": "33.33333333333333333"})
            self.assertEqual(rc, gch.EXIT_OK)
            rc, _, _ = _run(root, [], {"COVERAGE_THRESHOLD": "33.33333333333333334"})
            self.assertEqual(rc, gch.EXIT_GATE_FAILED)

    def test_messages_show_the_values_as_before(self):
        # Display only: the messages format coverage and threshold as doubles. Rounding the
        # exact values instead would print 2.68 for 2.675 % and 10.0002 for this threshold.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_workspace(Path(tmp), lcov="SF:a\nLF:4000\nLH:107\nend_of_record\n")
            rc, out, err = _run(root, [], {"COVERAGE_THRESHOLD": "10.00015"})
            self.assertEqual(rc, gch.EXIT_GATE_FAILED)
            self.assertIn("Raw line coverage: 2.67%", out)
            self.assertIn("ERROR: Raw coverage 2.67% is below threshold 10.0001%", err)

    def test_invalid_threshold_is_an_error_before_any_output(self):
        with self.assertRaises(gch.GenerateError):
            _run(self.root, [], {"COVERAGE_THRESHOLD": "high"})
        self.assertFalse((self.root / "coverage_linux").exists())

    def test_custom_output_dir_and_platform_default(self):
        rc, _, _ = _run(self.root, ["--platform", "qnx"], {"COVERAGE_THRESHOLD": "0"})
        self.assertEqual(rc, gch.EXIT_OK)
        self.assertTrue((self.root / "coverage_qnx" / "index.html").is_file())
        rc, _, _ = _run(self.root, ["custom_out"], {"COVERAGE_THRESHOLD": "0"})
        self.assertEqual(rc, gch.EXIT_OK)
        self.assertTrue((self.root / "custom_out" / "index.html").is_file())

    def test_stale_output_dir_is_replaced(self):
        _write(self.root / "coverage_linux" / "stale.html", "old")
        _run(self.root, [], {"COVERAGE_THRESHOLD": "0"})
        self.assertFalse((self.root / "coverage_linux" / "stale.html").exists())

    def test_summary_md_is_written_even_when_gate_fails(self):
        rc, out, _ = _run(self.root, ["--summary-md", "summary.md"], {})
        self.assertEqual(rc, gch.EXIT_GATE_FAILED)
        summary = (self.root / "summary.md").read_text(encoding="utf-8")
        self.assertIn("## Coverage summary", summary)
        self.assertIn("Coverage summary written to:", out)

    def test_github_step_summary_is_appended_not_overwritten(self):
        step = _write(self.root / "step.md", "# existing content\n")
        rc, out, _ = _run(self.root, [], {"COVERAGE_THRESHOLD": "0", "GITHUB_STEP_SUMMARY": str(step)})
        self.assertEqual(rc, gch.EXIT_OK)
        text = step.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# existing content\n"))
        self.assertIn("## Coverage summary", text)
        self.assertIn("appended to GITHUB_STEP_SUMMARY", out)

    def test_explicit_summary_md_wins_over_step_summary(self):
        step = _write(self.root / "step.md", "# existing content\n")
        _run(self.root, ["--summary-md", "s.md"], {"COVERAGE_THRESHOLD": "0", "GITHUB_STEP_SUMMARY": str(step)})
        self.assertEqual(step.read_text(encoding="utf-8"), "# existing content\n")
        self.assertTrue((self.root / "s.md").is_file())

    def test_unmapped_files_are_reported_summarised_and_archived(self):
        with tempfile.TemporaryDirectory() as tmp:
            listing = "declaration-only\tsrc/decl.h\nno-data\tsrc/api/tmpl.h\nno-data\tsrc/never.h\n"
            root = _make_workspace(Path(tmp), unmapped=listing)
            rc, _, err = _run(
                root,
                ["--summary-md", "summary.md", "--archive-dir", "artifacts_dir", "--testlogs-subdir", "pkg"],
                {"COVERAGE_THRESHOLD": "0"},
            )
            self.assertEqual(rc, gch.EXIT_OK)
            self.assertIn("WARNING: 2 in-scope files have no coverage data", err)
            self.assertIn("  - src/never.h", err)
            summary = (root / "summary.md").read_text(encoding="utf-8")
            self.assertIn("| In-scope files without coverage data | 2 | | | |", summary)
            self.assertIn("- `src/never.h`", summary)
            self.assertIn("Declaration-only headers (1)", summary)
            self.assertNotIn("  - src/decl.h", err)  # not a finding, not printed
            archived = (root / "artifacts_dir" / "unmapped_files.txt").read_text(encoding="utf-8")
            self.assertEqual(archived, listing)

    def test_missing_unmapped_list_is_tolerated(self):
        # Reports produced by an older reporter carry no list: no warning, no row.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_workspace(Path(tmp), unmapped=None)
            rc, _, err = _run(root, ["--summary-md", "summary.md"], {"COVERAGE_THRESHOLD": "0"})
            self.assertEqual(rc, gch.EXIT_OK)
            self.assertNotIn("no coverage data", err)
            self.assertNotIn("In-scope files without coverage data", (root / "summary.md").read_text(encoding="utf-8"))

    def test_archive_dir_layout(self):
        rc, out, _ = _run(
            self.root, ["--archive-dir", "artifacts_dir", "--testlogs-subdir", "pkg"], {"COVERAGE_THRESHOLD": "0"}
        )
        self.assertEqual(rc, gch.EXIT_OK)
        base = self.root / "artifacts_dir"
        for rel in [
            "coverage_linux/index.html",
            "coverage_report.dat",
            "coverage_report.xml",
            "bazel-testlogs/pkg/some_test/test.xml",
        ]:
            with self.subTest(rel=rel):
                self.assertTrue((base / rel).is_file())
        self.assertFalse((base / "bazel-testlogs/pkg/some_test/test.log").exists())
        self.assertEqual((base / "coverage_report.dat").read_text(encoding="utf-8"), LCOV_25_PERCENT)
        self.assertEqual((base / "coverage_report.xml").read_text(encoding="utf-8"), COBERTURA_STUB)
        self.assertIn("Coverage artifacts written to: artifacts_dir/", out)

    def test_archive_without_cobertura_from_an_older_reporter(self):
        # Reports produced by an older reporter carry no Cobertura XML: archived without it.
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_workspace(Path(tmp), with_cobertura=False)
            rc, _, _ = _run(root, ["--archive-dir", "artifacts_dir"], {"COVERAGE_THRESHOLD": "0"})
            self.assertEqual(rc, gch.EXIT_OK)
            self.assertTrue((root / "artifacts_dir/coverage_report.dat").is_file())
            self.assertFalse((root / "artifacts_dir/coverage_report.xml").exists())

    def test_archive_zip_layout(self):
        rc, _, _ = _run(self.root, ["--archive", "coverage_artifacts"], {"COVERAGE_THRESHOLD": "0"})
        self.assertEqual(rc, gch.EXIT_OK)
        with zipfile.ZipFile(self.root / "coverage_artifacts.zip") as zf:
            names = set(zf.namelist())
        self.assertIn("artifacts/coverage_report.dat", names)
        self.assertIn("artifacts/coverage_report.xml", names)
        self.assertIn("artifacts/coverage_linux/index.html", names)
        self.assertIn("artifacts/bazel-testlogs/pkg/some_test/test.xml", names)
        self.assertFalse((self.root / "artifacts").exists())

    def test_archive_is_still_produced_when_gate_fails(self):
        rc, _, _ = _run(self.root, ["--archive-dir", "out"], {})
        self.assertEqual(rc, gch.EXIT_GATE_FAILED)
        self.assertTrue((self.root / "out" / "coverage_report.dat").is_file())

    def test_missing_testlogs_when_archiving_is_an_error(self):
        with self.assertRaises(gch.GenerateError):
            _run(
                self.root, ["--archive-dir", "out", "--testlogs-subdir", "does_not_exist"], {"COVERAGE_THRESHOLD": "0"}
            )


@verifies("tool_req__coverage_no_verdict", test_type="fault-injection", derivation="error-guessing")
class RunInputValidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_report(self):
        with self.assertRaises(gch.GenerateError):
            _run(self.root, [], {"COVERAGE_THRESHOLD": "0"})

    def test_report_is_not_a_zip(self):
        _write(self.root / gch.COVERAGE_REPORT_REL, "TN:\nSF:foo\nend_of_record\n")
        with self.assertRaises(gch.GenerateError):
            _run(self.root, [], {"COVERAGE_THRESHOLD": "0"})

    def test_zip_without_html_report(self):
        _make_workspace(self.root, with_html=False)
        with self.assertRaises(gch.GenerateError):
            _run(self.root, [], {"COVERAGE_THRESHOLD": "0"})

    def test_lcov_with_no_instrumented_lines_yields_no_verdict(self):
        _make_workspace(self.root, lcov="SF:a\nLF:0\nLH:0\nend_of_record\n")
        with self.assertRaises(gch.GenerateError):
            _run(self.root, [], {"COVERAGE_THRESHOLD": "0"})


@verifies("tool_req__coverage_gate", "tool_req__coverage_no_verdict", "tool_req__coverage_archive")
class RunWithYamlTest(unittest.TestCase):
    """The justification layer is faked: these tests cover the orchestration around it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = _make_workspace(Path(self.tmp.name))
        _write(self.root / "tools" / "coverage" / "coverage_justifications.yaml", "version: 1\njustifications: []\n")
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def _fake_effective(self, pct):
        def fake(argv):
            self.calls.append(("effective_coverage", argv))
            output = Path(argv[argv.index("--output") + 1])
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(
                json.dumps(
                    {
                        "summary": {
                            "effective_line_coverage_pct": pct,
                            "raw_line_coverage_pct": 25.0,
                            "justified_lines": 3,
                        }
                    }
                ),
                encoding="utf-8",
            )
            (output.parent / "summary.txt").write_text(f"Effective line coverage:  {pct}%\n", encoding="utf-8")

        return fake

    def _fake_justify(self, argv):
        self.calls.append(("justify", argv))
        Path(argv[argv.index("--output") + 1]).parent.mkdir(parents=True, exist_ok=True)
        Path(argv[argv.index("--output") + 1]).write_text("{}", encoding="utf-8")

    def _run_yaml(self, extra, environ, pct=90.0):
        with (
            mock.patch.object(gch.justify, "main", side_effect=self._fake_justify),
            mock.patch.object(gch.effective_coverage, "main", side_effect=self._fake_effective(pct)),
        ):
            return _run(self.root, ["--yaml", "tools/coverage/coverage_justifications.yaml"] + extra, environ)

    def test_gates_on_effective_coverage(self):
        rc, out, _ = self._run_yaml([], {"COVERAGE_THRESHOLD": "85"})
        self.assertEqual(rc, gch.EXIT_OK)
        self.assertIn("Effective line coverage:  90.0%", out)
        rc, _, err = self._run_yaml([], {"COVERAGE_THRESHOLD": "95"})
        self.assertEqual(rc, gch.EXIT_GATE_FAILED)
        self.assertIn("Effective coverage 90.00% is below threshold 95%", err)

    def test_effective_gate_compares_exactly(self):
        # As doubles both thresholds are 99.99, and that double is a different number than 9999/100.
        rc, _, _ = self._run_yaml([], {"COVERAGE_THRESHOLD": "99.99"}, pct=99.99)
        self.assertEqual(rc, gch.EXIT_OK)
        rc, _, _ = self._run_yaml([], {"COVERAGE_THRESHOLD": "99.990000000000000001"}, pct=99.99)
        self.assertEqual(rc, gch.EXIT_GATE_FAILED)

    def test_effective_coverage_that_is_not_a_finite_number_is_an_error_not_a_verdict(self):
        for pct in [float("nan"), float("inf"), float("-inf")]:
            with self.subTest(pct=pct), self.assertRaises(gch.GenerateError):
                self._run_yaml([], {"COVERAGE_THRESHOLD": "0"}, pct=pct)

    def test_tools_receive_workspace_relative_inputs(self):
        self._run_yaml(["--platform", "qnx"], {"COVERAGE_THRESHOLD": "0"})
        names = [c[0] for c in self.calls]
        self.assertEqual(names, ["justify", "effective_coverage"])
        justify_argv = self.calls[0][1]
        self.assertEqual(justify_argv[justify_argv.index("--platform") + 1], "qnx")
        self.assertEqual(justify_argv[justify_argv.index("--source-root") + 1], str(self.root))
        self.assertTrue(justify_argv[justify_argv.index("--yaml") + 1].endswith("coverage_justifications.yaml"))
        eff_argv = self.calls[1][1]
        self.assertEqual(eff_argv[eff_argv.index("--html-dir") + 1], str(self.root / "coverage_qnx"))

    def test_missing_yaml_is_an_error(self):
        with mock.patch.object(gch.justify, "main") as justify_main:
            with self.assertRaises(gch.GenerateError):
                _run(self.root, ["--yaml", "nope.yaml"], {"COVERAGE_THRESHOLD": "0"})
            justify_main.assert_not_called()

    def test_justify_failure_is_an_error_not_a_verdict(self):
        def failing(argv):
            raise SystemExit(1)

        with mock.patch.object(gch.justify, "main", side_effect=failing), self.assertRaises(gch.GenerateError):
            _run(self.root, ["--yaml", "tools/coverage/coverage_justifications.yaml"], {"COVERAGE_THRESHOLD": "0"})

    def test_missing_summary_is_an_error(self):
        def no_summary(argv):
            output = Path(argv[argv.index("--output") + 1])
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps({"summary": {"effective_line_coverage_pct": 99.0}}), encoding="utf-8")

        with (
            mock.patch.object(gch.justify, "main", side_effect=self._fake_justify),
            mock.patch.object(gch.effective_coverage, "main", side_effect=no_summary),
            self.assertRaises(gch.GenerateError),
        ):
            _run(self.root, ["--yaml", "tools/coverage/coverage_justifications.yaml"], {"COVERAGE_THRESHOLD": "0"})

    def test_archive_includes_justification_report(self):
        rc, _, _ = self._run_yaml(["--archive-dir", "out"], {"COVERAGE_THRESHOLD": "0"})
        self.assertEqual(rc, gch.EXIT_OK)
        self.assertTrue((self.root / "out" / "justification_report" / "summary.txt").is_file())
        self.assertTrue((self.root / "out" / "justification_report" / "report.json").is_file())


@verifies("tool_req__coverage_gate")
class MainTest(unittest.TestCase):
    def test_requires_build_workspace_directory(self):
        with mock.patch.dict("os.environ", {}, clear=True), redirect_stderr(io.StringIO()):
            self.assertEqual(gch.main([]), gch.EXIT_ERROR)

    def test_generate_error_maps_to_exit_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"BUILD_WORKSPACE_DIRECTORY": tmp, "COVERAGE_THRESHOLD": "0"}
            with mock.patch.dict("os.environ", env, clear=True), redirect_stderr(io.StringIO()):
                self.assertEqual(gch.main([]), gch.EXIT_ERROR)  # no report in an empty workspace

    def test_end_to_end_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_workspace(Path(tmp))
            with (
                mock.patch.dict(
                    "os.environ", {"BUILD_WORKSPACE_DIRECTORY": tmp, "COVERAGE_THRESHOLD": "10"}, clear=True
                ),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(gch.main([]), gch.EXIT_OK)
            with (
                mock.patch.dict("os.environ", {"BUILD_WORKSPACE_DIRECTORY": tmp}, clear=True),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(gch.main([]), gch.EXIT_GATE_FAILED)


if __name__ == "__main__":
    unittest.main()
