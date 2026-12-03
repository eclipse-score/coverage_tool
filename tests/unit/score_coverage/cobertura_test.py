#!/usr/bin/env python3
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
"""Unit tests for the LCOV to Cobertura conversion."""
# pylint: disable=missing-function-docstring,missing-class-docstring,consider-using-with

import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from score_coverage import cobertura
from score_coverage.cobertura import lcov_to_cobertura, parse_lcov, write_cobertura
from tests.unit.score_coverage.traceability import verifies

LCOV = (
    "SF:src/foo/a.cpp\n"
    "FN:3,_Z1fv\nFNDA:2,_Z1fv\nFN:9,_Z1gv\nFNDA:0,_Z1gv\n"
    "DA:3,2\nDA:4,2\nDA:9,0\n"
    "BRDA:4,0,0,2\nBRDA:4,0,1,0\nBRDA:9,0,0,-\n"
    "end_of_record\n"
    "SF:rust/main.rs\n"
    "DA:1,0\n"
    "end_of_record\n"
    "SF:src/foo/a.cpp\n"
    "DA:9,1\n"
    "end_of_record\n"
)


def _convert(lcov: str = LCOV) -> ET.Element:
    return ET.fromstring(lcov_to_cobertura(lcov))


@verifies("tool_req__coverage_report_outputs")
class ParseTest(unittest.TestCase):
    def test_records_of_the_same_file_are_summed(self):
        files = parse_lcov(LCOV)
        self.assertEqual(sorted(files), ["rust/main.rs", "src/foo/a.cpp"])
        self.assertEqual(files["src/foo/a.cpp"].lines, {3: 2, 4: 2, 9: 1})

    def test_never_evaluated_branch_counts_as_zero(self):
        self.assertEqual(parse_lcov(LCOV)["src/foo/a.cpp"].branches[9], {("0", "0"): 0})

    def test_function_start_and_hits(self):
        self.assertEqual(parse_lcov(LCOV)["src/foo/a.cpp"].functions, {"_Z1fv": (3, 2), "_Z1gv": (9, 0)})

    def test_negative_counts_are_clamped_and_stray_lines_ignored(self):
        files = parse_lcov("DA:1,1\nSF:x\nDA:1,-1\nend_of_record\nDA:2,2\n")
        self.assertEqual(files["x"].lines, {1: 0})


@verifies("tool_req__coverage_report_outputs")
class ConvertTest(unittest.TestCase):
    def test_totals(self):
        root = _convert()
        self.assertEqual(root.tag, "coverage")
        self.assertEqual(root.get("lines-valid"), "4")
        self.assertEqual(root.get("lines-covered"), "3")
        self.assertEqual(root.get("branches-valid"), "3")
        self.assertEqual(root.get("branches-covered"), "1")
        self.assertEqual(root.get("line-rate"), "0.75")

    def test_one_package_per_directory_one_class_per_file(self):
        root = _convert()
        packages = {p.get("name", ""): p for p in root.iter("package")}
        self.assertEqual(sorted(packages), ["rust", "src.foo"])
        cls = packages["src.foo"].find("classes/class")
        self.assertIsNotNone(cls)
        self.assertEqual(cls.get("filename") if cls is not None else None, "src/foo/a.cpp")

    def test_branch_line_has_condition_coverage(self):
        root = _convert()
        line = next(el for el in root.iter("line") if el.get("number") == "4" and el.get("branch") == "true")
        self.assertEqual(line.get("condition-coverage"), "50% (1/2)")
        self.assertEqual([c.get("coverage") for c in line.iter("condition")], ["100%", "0%"])

    def test_methods(self):
        root = _convert()
        methods = {m.get("name"): m for m in root.iter("method")}
        self.assertEqual(methods["_Z1fv"].get("line-rate"), "1")
        self.assertEqual(methods["_Z1gv"].get("line-rate"), "0")

    def test_branch_without_line_record_is_kept(self):
        root = _convert("SF:a.c\nBRDA:5,0,0,1\nend_of_record\n")
        line = next(root.iter("line"))
        self.assertEqual((line.get("number"), line.get("hits"), line.get("branch")), ("5", "0", "true"))

    def test_empty_input_gives_empty_report(self):
        root = _convert("")
        self.assertEqual((root.get("lines-valid"), root.get("line-rate")), ("0", "0"))
        self.assertEqual(list(root.iter("package")), [])

    def test_output_is_reproducible(self):
        self.assertEqual(lcov_to_cobertura(LCOV), lcov_to_cobertura(LCOV))


@verifies("tool_req__coverage_report_outputs")
class WriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_write_creates_parent_directory(self):
        lcov = self.root / "lcov.dat"
        lcov.write_text(LCOV, encoding="utf-8")
        out = self.root / "cobertura_report" / "cobertura.xml"
        write_cobertura(lcov, out)
        self.assertEqual(ET.parse(out).getroot().tag, "coverage")

    def test_main_ok_and_missing_input(self):
        lcov = self.root / "lcov.dat"
        lcov.write_text(LCOV, encoding="utf-8")
        out = self.root / "c.xml"
        self.assertEqual(cobertura.main(["--lcov", str(lcov), "--output", str(out)]), 0)
        self.assertTrue(out.is_file())
        self.assertEqual(cobertura.main(["--lcov", str(self.root / "nope"), "--output", str(out)]), 1)


if __name__ == "__main__":
    unittest.main()
