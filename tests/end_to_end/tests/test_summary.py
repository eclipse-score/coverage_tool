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
"""Markdown summaries produced by the public CLI against LLVM consumer coverage."""

import json
import re
from pathlib import Path
from subprocess import CompletedProcess
from zipfile import ZipFile

from _blackbox_support import EXAMPLE_JUSTIFICATIONS, lcov_records, lcov_totals, run_bazel, summary_metric, verifies

_JUSTIFICATIONS = EXAMPLE_JUSTIFICATIONS


@verifies("tool_req__coverage_summary_first")
def test_markdown_summary_contains_coverage_and_source_categories(
    example_project_with_llvm_coverage: Path, tmp_path: Path
) -> None:
    """The LLVM summary includes metrics, progress bars and each unmapped-source category."""
    summary = tmp_path / "summary.md"
    run_bazel(
        example_project_with_llvm_coverage,
        [
            "run",
            "@score_coverage//:generate_coverage_html",
            "--",
            "--yaml",
            _JUSTIFICATIONS,
            "--summary-md",
            str(summary),
        ],
        env={"COVERAGE_THRESHOLD": "10"},
    )
    content = summary.read_text(encoding="utf-8")
    markers = (
        "## Coverage summary",
        "| Lines |",
        "Raw vs effective",
        "Coverage by directory",
        "Files at exact 0% (4)",  # uncovered.cpp, host_root.cpp, main.cpp, rust/main.rs
        "- `src/main.cpp`",
        "| In-scope files without coverage data | 2 |",
        "In-scope files without coverage data (2)",
        "- `src/unused_api.h`",
        "- `src/platform_dep.h`",
        "Declaration-only headers (3)",
        "Compiled sources without code of their own (1)",
        "- `src/empty_unit.cpp`",
        "█",
    )
    for marker in markers:
        assert marker in content, f"Summary is missing {marker!r}"


@verifies(
    "tool_req__coverage_summary_first",
    "tool_req__coverage_gate_threshold",
    "tool_req__coverage_gate_exit_codes",
    "tool_req__coverage_artifacts",
    "tool_req__coverage_eff_metric",
)
def test_markdown_summary_and_zip_are_written_when_gate_fails(
    llvm_rejected_run: tuple[Path, CompletedProcess[str]], llvm_lcov: dict[str, list[str]]
) -> None:
    """The 100% gate rejects the coverage and still leaves a summary and a usable ZIP."""
    output, result = llvm_rejected_run
    gate_failure = re.search(r"ERROR: Effective coverage (\d+(?:\.\d+)?)% is below threshold 100%", result.stderr)
    assert gate_failure is not None, result.stderr
    assert 0 < float(gate_failure.group(1)) < 100
    content = (output / "summary.md").read_text(encoding="utf-8")
    assert "## Coverage summary" in content
    assert "| Lines |" in content
    assert "Raw vs effective" in content
    with ZipFile(output / "coverage_artifacts.zip") as report:
        assert report.testzip() is None
        assert "artifacts/coverage_linux/index.html" in report.namelist()
        assert lcov_records(report.read("artifacts/coverage_report.dat").decode("utf-8")) == llvm_lcov
        justification = report.read("artifacts/justification_report/summary.txt").decode("utf-8")
    assert summary_metric(justification, "Justified lines") > 0
    assert summary_metric(justification, "Effective line coverage", "%") > summary_metric(
        justification, "Raw line coverage", "%"
    )


@verifies("tool_req__coverage_summary_first")
def test_github_step_summary_appends_without_explicit_flag(
    example_project_with_llvm_coverage: Path, tmp_path: Path
) -> None:
    """The environment-selected summary retains content from an earlier CI step."""
    summary = tmp_path / "step_summary.md"
    earlier_content = "# existing content\n"
    summary.write_text(earlier_content, encoding="utf-8")
    run_bazel(
        example_project_with_llvm_coverage,
        ["run", "@score_coverage//:generate_coverage_html", "--", "--yaml", _JUSTIFICATIONS],
        env={"COVERAGE_THRESHOLD": "10", "GITHUB_STEP_SUMMARY": str(summary)},
    )
    content = summary.read_text(encoding="utf-8")
    assert content.startswith(earlier_content)
    assert "## Coverage summary" in content


@verifies("tool_req__coverage_summary_first", "tool_req__coverage_eff_metric")
def test_markdown_summary_figures_agree_with_lcov_and_the_justification_report(
    llvm_rejected_run: tuple[Path, CompletedProcess[str]], llvm_lcov: dict[str, list[str]]
) -> None:
    """The totals table repeats the LCOV sums and the raw/effective table the justification report."""
    output, _ = llvm_rejected_run
    content = (output / "summary.md").read_text(encoding="utf-8")
    totals = lcov_totals(llvm_lcov)
    hit, found = totals["lines"]
    branch_hit, branch_found = totals["branches"]
    # Known deviation: this table rounds to nearest and can show more than the exact coverage;
    # the raw/effective table below rounds down.
    assert f"| Lines | {hit} | {found} | {100.0 * hit / found:.2f}% |" in content
    assert f"| Branches | {branch_hit} | {branch_found} | {100.0 * branch_hit / branch_found:.2f}% |" in content
    with ZipFile(output / "coverage_artifacts.zip") as archive:
        summary = json.loads(archive.read("artifacts/justification_report/report.json"))["summary"]
    assert (
        f"| Line coverage | {summary['raw_line_coverage_pct']}% | {summary['effective_line_coverage_pct']}% |"
        in content
    )
    assert (
        f"| Branch coverage | {summary['raw_branch_coverage_pct']}% | {summary['effective_branch_coverage_pct']}% |"
        in content
    )
