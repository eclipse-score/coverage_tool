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
"""Archived coverage outputs and justification results from the public CLI."""

from pathlib import Path
from zipfile import ZipFile

import pytest
from _blackbox_support import (
    EXAMPLE_JUSTIFICATION_ID,
    EXAMPLE_SOURCE,
    EXPECTED_CPP_UNMAPPED,
    effective_report,
    floored_percent,
    lcov_records,
    lcov_totals,
    line_hits,
    summary_metric,
    verifies,
)


@verifies("tool_req__coverage_artifacts", "tool_req__coverage_gate_threshold", "tool_req__coverage_gate_exit_codes")
def test_archive_directory_contains_coverage_reports(llvm_artifacts: Path) -> None:
    """The effective gate passes at 10% and archives HTML, LCOV and the justification summary."""
    archive = llvm_artifacts / "artifacts"
    for relative_path in ("coverage_linux/index.html", "coverage_report.dat", "justification_report/summary.txt"):
        assert (archive / relative_path).is_file(), f"Missing archived report: {relative_path}"


@verifies("tool_req__coverage_artifacts")
def test_zip_archive_contains_coverage_reports(llvm_artifacts: Path) -> None:
    """The zip includes the reports below its portable artifacts/ root."""
    with ZipFile(llvm_artifacts / "coverage_artifacts.zip") as archive:
        for relative_path in ("coverage_linux/index.html", "coverage_report.dat", "justification_report/summary.txt"):
            assert f"artifacts/{relative_path}" in archive.namelist()


@verifies("tool_req__coverage_artifacts")
@pytest.mark.parametrize("archive_format", ["directory", "zip"])
def test_archived_lcov_preserves_collected_coverage(
    llvm_artifacts: Path, llvm_lcov: dict[str, list[str]], archive_format: str
) -> None:
    """Archiving preserves the measured line and branch records in either output format."""
    if archive_format == "directory":
        content = (llvm_artifacts / "artifacts/coverage_report.dat").read_text(encoding="utf-8")
    else:
        with ZipFile(llvm_artifacts / "coverage_artifacts.zip") as archive:
            content = archive.read("artifacts/coverage_report.dat").decode("utf-8")
    assert lcov_records(content) == llvm_lcov


@verifies("tool_req__coverage_report_unmapped", "tool_req__coverage_artifacts")
def test_archived_unmapped_sources_have_expected_categories(llvm_artifacts: Path) -> None:
    """The LLVM archive lists each unmapped finding once with its category."""
    records = (llvm_artifacts / "artifacts/unmapped_files.txt").read_text(encoding="utf-8").splitlines()
    assert sorted(records) == sorted(EXPECTED_CPP_UNMAPPED)


def _uncovered_lines(records: list[str]) -> list[int]:
    return sorted(line for line, count in line_hits(records).items() if count == 0)


@verifies("tool_req__coverage_eff_metric", "tool_req__coverage_gate_metric", "tool_req__coverage_artifacts")
def test_archived_justification_report_agrees_with_the_lcov_totals(
    llvm_artifacts: Path, llvm_lcov: dict[str, list[str]]
) -> None:
    """The effective metric is the LCOV totals plus the one justified line, floored to two decimals."""
    report = effective_report(llvm_artifacts / "artifacts")
    summary = report["summary"]
    totals = lcov_totals(llvm_lcov)
    hit, found = totals["lines"]
    branch_hit, branch_found = totals["branches"]
    assert (summary["covered_lines"], summary["total_instrumented_lines"]) == (hit, found)
    assert (summary["covered_branches"], summary["total_branches"]) == (branch_hit, branch_found)
    assert summary["justified_lines"] == 1
    assert summary["justified_branches"] == 0
    assert summary["stale_justifications"] == 0
    assert summary["unjustified_uncovered_lines"] == found - hit - 1
    assert summary["raw_line_coverage_pct"] == floored_percent(hit, found)
    assert summary["effective_line_coverage_pct"] == floored_percent(hit + 1, found)
    assert summary["raw_branch_coverage_pct"] == floored_percent(branch_hit, branch_found)
    assert summary["effective_branch_coverage_pct"] == summary["raw_branch_coverage_pct"]
    # Only line and id: the LLVM path records the page's basename in "file",
    # the gcovr path the source path, so the field is not comparable yet.
    applied = [(entry["line"], entry["id"]) for entry in report["applied_justifications"]]
    assert applied == [(line, EXAMPLE_JUSTIFICATION_ID) for line in _uncovered_lines(llvm_lcov[str(EXAMPLE_SOURCE)])]
    assert report["stale_justifications"] == []


@verifies("tool_req__coverage_eff_metric", "tool_req__coverage_artifacts")
def test_archived_justification_summary_text_repeats_the_report(llvm_artifacts: Path) -> None:
    """summary.txt, the human-readable copy, carries the same figures as report.json."""
    summary = effective_report(llvm_artifacts / "artifacts")["summary"]
    text = (llvm_artifacts / "artifacts/justification_report/summary.txt").read_text(encoding="utf-8")
    assert summary_metric(text, "Total instrumented lines") == summary["total_instrumented_lines"]
    assert summary_metric(text, "Covered lines") == summary["covered_lines"]
    assert summary_metric(text, "Justified lines") == summary["justified_lines"]
    assert summary_metric(text, "Unjustified uncovered") == summary["unjustified_uncovered_lines"]
    assert summary_metric(text, "Raw line coverage", "%") == summary["raw_line_coverage_pct"]
    assert summary_metric(text, "Effective line coverage", "%") == summary["effective_line_coverage_pct"]
    assert summary_metric(text, "Total branches") == summary["total_branches"]
    assert summary_metric(text, "Raw branch coverage", "%") == summary["raw_branch_coverage_pct"]
    assert "Stale justifications" not in text
