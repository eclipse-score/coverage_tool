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
"""Unit tests for the LCOV records, parser and renderer shared by the gcov reporter and the Cobertura conversion."""

# pylint: disable=missing-function-docstring,missing-class-docstring

import unittest

from score_coverage.lcov import FileRecord, parse_lcov, render_lcov
from tests.unit.score_coverage.traceability import add_test_properties, verifies

LCOV_A = """SF:src/a.cpp
FN:3,_Z1ai
FNDA:2,_Z1ai
FNF:1
FNH:1
DA:3,2
DA:4,1
DA:5,0
BRDA:4,0,0,1
BRDA:4,0,1,0
BRDA:6,0,0,-
BRF:3
BRH:1
LF:3
LH:2
end_of_record
"""

LCOV_A_AGAIN = """SF:src/a.cpp
FN:3,_Z1ai
FNDA:1,_Z1ai
DA:3,1
DA:4,0
DA:5,1
BRDA:4,0,0,0
BRDA:4,0,1,1
BRDA:6,0,0,-
LF:3
LH:2
end_of_record
"""

# One tracefile that holds src/foo/a.cpp in two records, with another file in between.
LCOV_TWO_RECORDS = (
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


@verifies("tool_req__coverage_hit_counts")
class ParseAndRenderLcovTest(unittest.TestCase):
    def test_parse_records_lines_branches_functions(self):
        rec = parse_lcov(LCOV_A)["src/a.cpp"]
        self.assertEqual(rec.lines, {3: 2, 4: 1, 5: 0})
        self.assertEqual(rec.branches, {(4, "0", "0"): 1, (4, "0", "1"): 0, (6, "0", "0"): None})
        self.assertEqual(rec.functions, {"_Z1ai": (3, 2)})

    def test_records_of_two_tests_are_summed(self):
        merged = FileRecord()
        merged.add(parse_lcov(LCOV_A)["src/a.cpp"])
        merged.add(parse_lcov(LCOV_A_AGAIN)["src/a.cpp"])
        self.assertEqual(merged.lines, {3: 3, 4: 1, 5: 1})
        # a branch taken in either run is taken; a block never reached in both stays '-'
        self.assertEqual(merged.branches, {(4, "0", "0"): 1, (4, "0", "1"): 1, (6, "0", "0"): None})
        self.assertEqual(merged.functions, {"_Z1ai": (3, 3)})

    def test_never_reached_plus_count_is_count(self):
        rec = FileRecord(branches={(1, "0", "0"): None})
        rec.add(FileRecord(branches={(1, "0", "0"): 2}))
        self.assertEqual(rec.branches, {(1, "0", "0"): 2})

    def test_render_round_trip_and_totals(self):
        rec = parse_lcov(LCOV_A)["src/a.cpp"]
        text = render_lcov({"src/a.cpp": rec})
        self.assertEqual(parse_lcov(text)["src/a.cpp"], rec)
        self.assertIn("LF:3\nLH:2\n", text)
        self.assertIn("BRF:3\nBRH:1\n", text)
        self.assertIn("BRDA:6,0,0,-\n", text)
        self.assertIn("FNF:1\nFNH:1\n", text)

    def test_zeroed_keeps_structure(self):
        zero = parse_lcov(LCOV_A)["src/a.cpp"].zeroed()
        self.assertEqual(zero.lines, {3: 0, 4: 0, 5: 0})
        self.assertEqual(zero.branches, {(4, "0", "0"): 0, (4, "0", "1"): 0, (6, "0", "0"): None})
        self.assertEqual(zero.functions, {"_Z1ai": (3, 0)})

    def test_negative_counts_are_clamped(self):
        rec = parse_lcov("SF:x\nDA:1,-1\nBRDA:1,0,0,-3\nend_of_record\n")["x"]
        self.assertEqual(rec.lines, {1: 0})
        self.assertEqual(rec.branches, {(1, "0", "0"): 0})


@verifies("tool_req__coverage_reports")
class ParseForCoberturaTest(unittest.TestCase):
    def test_records_of_the_same_file_are_summed(self):
        files = parse_lcov(LCOV_TWO_RECORDS)
        self.assertEqual(sorted(files), ["rust/main.rs", "src/foo/a.cpp"])
        self.assertEqual(files["src/foo/a.cpp"].lines, {3: 2, 4: 2, 9: 1})

    def test_negative_counts_are_clamped_and_stray_lines_ignored(self):
        files = parse_lcov("DA:1,1\nSF:x\nDA:1,-1\nend_of_record\nDA:2,2\n")
        self.assertEqual(files["x"].lines, {1: 0})


@verifies("tool_req__coverage_hit_counts", derivation="error-guessing")
class RecordFramingTest(unittest.TestCase):
    """How the parser frames and sums the records and counters of a valid tracefile."""

    def test_same_file_twice_sums_lines_branches_and_functions(self):
        records = parse_lcov(
            "SF:a.c\nFN:1,f\nFNDA:2,f\nDA:1,2\nDA:2,0\nBRDA:2,0,0,1\nBRDA:2,0,1,-\nBRDA:3,0,0,-\nend_of_record\n"
            "SF:b.c\nDA:7,1\nend_of_record\n"
            "SF:a.c\nFN:1,f\nFNDA:3,f\nDA:1,1\nDA:5,4\nBRDA:2,0,0,-\nBRDA:2,0,1,2\nBRDA:3,0,0,-\nend_of_record\n"
        )
        self.assertEqual(sorted(records), ["a.c", "b.c"])
        self.assertEqual(records["a.c"].lines, {1: 3, 2: 0, 5: 4})
        # a count wins over '-' whichever record comes first; '-' in every record stays '-'
        self.assertEqual(records["a.c"].branches, {(2, "0", "0"): 1, (2, "0", "1"): 2, (3, "0", "0"): None})
        self.assertEqual(records["a.c"].functions, {"f": (1, 5)})
        self.assertEqual(records["b.c"], FileRecord(lines={7: 1}))

    def test_repeated_counters_within_a_record_add_up(self):
        rec = parse_lcov(
            "SF:a.c\nFN:1,f\nFNDA:2,f\nFNDA:3,f\nDA:1,2\nDA:1,3\nBRDA:1,0,0,1\nBRDA:1,0,0,4\nend_of_record\n"
        )["a.c"]
        self.assertEqual(rec.lines, {1: 5})
        self.assertEqual(rec.branches, {(1, "0", "0"): 5})
        self.assertEqual(rec.functions, {"f": (1, 5)})

    def test_never_evaluated_branch_repeated_within_a_record(self):
        rec = parse_lcov(
            "SF:a.c\nBRDA:1,0,0,-\nBRDA:1,0,0,-\nBRDA:2,0,0,-\nBRDA:2,0,0,3\nBRDA:3,0,0,3\nBRDA:3,0,0,-\nend_of_record\n"
        )["a.c"]
        self.assertEqual(rec.branches, {(1, "0", "0"): None, (2, "0", "0"): 3, (3, "0", "0"): 3})

    def test_checksum_field_of_a_line_record_is_ignored(self):
        self.assertEqual(parse_lcov("SF:a.c\nDA:1,2,7fGk3w==\nend_of_record\n")["a.c"].lines, {1: 2})

    def test_function_name_keeps_its_commas(self):
        rec = parse_lcov("SF:a.cpp\nFN:3,f(int, int)\nFNDA:2,f(int, int)\nend_of_record\n")["a.cpp"]
        self.assertEqual(rec.functions, {"f(int, int)": (3, 2)})

    def test_function_count_before_or_without_its_start_line(self):
        rec = parse_lcov("SF:a.c\nFNDA:2,early\nFN:3,early\nFNDA:4,unlisted\nend_of_record\n")["a.c"]
        self.assertEqual(rec.functions, {"early": (3, 2), "unlisted": (0, 4)})

    def test_declared_totals_and_unknown_records_are_not_read(self):
        records = parse_lcov("TN:t\nSF:a.c\nDA:1,2\nLF:9\nLH:9\nBRF:4\nBRH:4\nVER:1\nend_of_record\n")
        self.assertEqual(records, {"a.c": FileRecord(lines={1: 2})})
        # the renderer derives the totals from the records
        self.assertEqual(render_lcov(records), "SF:a.c\nDA:1,2\nLF:1\nLH:1\nend_of_record\n")

    def test_line_ends_and_surrounding_whitespace_are_stripped(self):
        records = parse_lcov("SF:a.c\r\n  DA:1,2  \r\n\r\nend_of_record\r\n")
        self.assertEqual(records, {"a.c": FileRecord(lines={1: 2})})

    def test_record_without_counters_is_kept(self):
        records = parse_lcov("SF:a.c\nend_of_record\n")
        self.assertEqual(records, {"a.c": FileRecord()})
        self.assertEqual(render_lcov(records), "SF:a.c\nLF:0\nLH:0\nend_of_record\n")

    def test_render_sorts_files_functions_lines_and_branches(self):
        records = {
            "b.c": FileRecord(lines={2: 0}),
            "a.c": FileRecord(
                lines={9: 1, 2: 0},
                branches={(9, "0", "1"): 0, (9, "0", "0"): 3, (2, "1", "0"): None},
                functions={"g": (9, 0), "f": (2, 4), "e": (9, 1)},
            ),
        }
        self.assertEqual(
            render_lcov(records),
            "SF:a.c\nFN:2,f\nFN:9,e\nFN:9,g\nFNDA:4,f\nFNDA:1,e\nFNDA:0,g\nFNF:3\nFNH:2\n"
            "DA:2,0\nDA:9,1\nBRDA:2,1,0,-\nBRDA:9,0,0,3\nBRDA:9,0,1,0\nBRF:3\nBRH:1\nLF:2\nLH:1\nend_of_record\n"
            "SF:b.c\nDA:2,0\nLF:1\nLH:0\nend_of_record\n",
        )


class MalformedInputTest(unittest.TestCase):
    """Input that no LCOV writer produces.

    No requirement asks for what the parser does with it, so these cases link to
    none. They pin the current behaviour: changing it is a decision, because
    both the gcov reporter and the Cobertura conversion inherit it.
    """

    @add_test_properties(partially_verifies=[], test_type="fault-injection", derivation_technique="error-guessing")
    def test_unterminated_last_record_is_dropped(self):
        """A record that is not closed by end_of_record is dropped without an error."""
        records = parse_lcov("SF:a.c\nDA:1,1\nend_of_record\nSF:b.c\nDA:1,1\n")
        self.assertEqual(records, {"a.c": FileRecord(lines={1: 1})})

    @add_test_properties(partially_verifies=[], test_type="fault-injection", derivation_technique="error-guessing")
    def test_sf_inside_an_open_record_drops_that_record(self):
        """An SF line without a preceding end_of_record starts a new record; the open one is dropped."""
        records = parse_lcov("SF:a.c\nDA:1,1\nSF:b.c\nDA:2,1\nend_of_record\n")
        self.assertEqual(records, {"b.c": FileRecord(lines={2: 1})})

    @add_test_properties(partially_verifies=[], test_type="fault-injection", derivation_technique="error-guessing")
    def test_end_of_record_without_sf_is_ignored(self):
        """An end_of_record line outside a record is ignored."""
        records = parse_lcov("end_of_record\nSF:a.c\nDA:1,1\nend_of_record\nend_of_record\n")
        self.assertEqual(records, {"a.c": FileRecord(lines={1: 1})})

    @add_test_properties(partially_verifies=[], test_type="fault-injection", derivation_technique="error-guessing")
    def test_malformed_counter_line_in_a_record_raises(self):
        """A line, branch or function record that cannot be split or converted raises; it is not skipped."""
        for line in ("DA:1", "DA:x,1", "DA:1,x", "BRDA:1,0,0", "BRDA:1,0,0,x", "FN:3", "FN:x,f", "FNDA:3", "FNDA:x,f"):
            with self.subTest(line=line), self.assertRaises((ValueError, IndexError)):
                parse_lcov(f"SF:a.c\n{line}\nend_of_record\n")


if __name__ == "__main__":
    unittest.main()
