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

from score_coverage.cobertura import lcov_to_cobertura, write_cobertura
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


@verifies("tool_req__coverage_reports")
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

    def test_records_of_the_same_file_are_summed_into_one_class(self):
        root = _convert()
        classes = {cls.get("filename", ""): cls for cls in root.iter("class")}
        self.assertEqual(sorted(classes), ["rust/main.rs", "src/foo/a.cpp"])
        hits = {line.get("number"): line.get("hits") for line in classes["src/foo/a.cpp"].iter("line")}
        self.assertEqual(hits, {"3": "2", "4": "2", "9": "1"})

    def test_branch_line_has_condition_coverage(self):
        root = _convert()
        line = next(el for el in root.iter("line") if el.get("number") == "4" and el.get("branch") == "true")
        self.assertEqual(line.get("condition-coverage"), "50% (1/2)")
        self.assertEqual([c.get("coverage") for c in line.iter("condition")], ["100%", "0%"])

    def test_never_evaluated_branch_is_an_uncovered_condition(self):
        root = _convert()
        line = next(el for el in root.iter("line") if el.get("number") == "9")
        self.assertEqual((line.get("hits"), line.get("condition-coverage")), ("1", "0% (0/1)"))
        self.assertEqual([c.get("coverage") for c in line.iter("condition")], ["0%"])

    def test_condition_numbers_do_not_depend_on_the_order_of_the_brda_lines(self):
        # Conditions are numbered by sorted (block, branch) id, whatever the order in the LCOV data.
        root = _convert("SF:a.c\nDA:5,1\nBRDA:5,1,0,0\nBRDA:5,0,0,4\nBRDA:5,0,1,2\nend_of_record\n")
        conditions = root.findall("packages/package/classes/class/lines/line/conditions/condition")
        self.assertEqual(
            [(c.get("number"), c.get("coverage")) for c in conditions], [("0", "100%"), ("1", "100%"), ("2", "0%")]
        )

    def test_functions_give_no_methods(self):
        # FNDA counts function entries, not lines; a method line-rate derived from it would be invented.
        root = _convert()
        self.assertEqual([len(methods) for methods in root.iter("methods")], [0, 0])

    def test_required_attributes_of_the_dtd_are_present(self):
        # #REQUIRED attributes of cobertura.coverage-04.dtd, the format named in #88.
        required = {
            "coverage": {
                "line-rate",
                "branch-rate",
                "lines-covered",
                "lines-valid",
                "branches-covered",
                "branches-valid",
                "complexity",
                "version",
                "timestamp",
            },
            "package": {"name", "line-rate", "branch-rate", "complexity"},
            "class": {"name", "filename", "line-rate", "branch-rate", "complexity"},
            "line": {"number", "hits"},
            "condition": {"number", "type", "coverage"},
        }
        root = _convert()
        for tag, attributes in required.items():
            elements = list(root.iter(tag))
            self.assertTrue(elements, tag)
            for element in elements:
                self.assertLessEqual(attributes, set(element.keys()), tag)

    def test_branch_without_line_record_counts_as_executed_line(self):
        root = _convert("SF:a.c\nFN:5,f\nFNDA:3,f\nBRDA:5,0,0,1\nBRDA:5,0,1,3\nBRDA:7,0,0,-\nend_of_record\n")
        lines = root.findall("packages/package/classes/class/lines/line")
        self.assertEqual(
            [(el.get("number"), el.get("hits"), el.get("branch")) for el in lines],
            [("5", "3", "true"), ("7", "0", "true")],
        )
        self.assertEqual((root.get("lines-valid"), root.get("lines-covered")), (str(len(lines)), "1"))

    def test_empty_input_gives_empty_report(self):
        root = _convert("")
        self.assertEqual((root.get("lines-valid"), root.get("line-rate")), ("0", "0"))
        self.assertEqual(list(root.iter("package")), [])

    def test_output_is_reproducible(self):
        self.assertEqual(lcov_to_cobertura(LCOV), lcov_to_cobertura(LCOV))


@verifies("tool_req__coverage_reports")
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


if __name__ == "__main__":
    unittest.main()
