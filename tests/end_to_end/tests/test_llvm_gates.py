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
"""Coverage gate decisions through the public CLI against LLVM consumer coverage.

The threshold cases run the packaged CLI on isolated copies of the shared
report so that each case controls the threshold, the justification YAML and,
for the known-problem cases, the report's own consistency.

Each expected failure first checks the symptom its issue documents and
reports any other outcome with ``pytest.fail``: an assertion would be taken
for the known problem by ``raises=AssertionError`` and hide an unrelated
error or a broken fixture.
"""

import re
from collections.abc import Callable
from pathlib import Path
from shutil import copyfile
from subprocess import CompletedProcess

import pytest
from _blackbox_support import (
    EXAMPLE_JUSTIFICATIONS,
    EXAMPLE_SOURCE,
    REPORT_PATH,
    floored_percent,
    lcov_totals,
    rewrite_report,
    run_bazel,
    run_cli,
    verifies,
)

# One coverage cell of the llvm-cov index page: "93.55% (17565/18777)".
_INDEX_CELL = re.compile(rb"(\d+\.\d+)%\s*\((\d+)/(\d+)\)")
# Wide enough to absorb floating-point evaluation (an ulp near 50 % is 1e-14),
# narrow enough to expose a gate that compares values rounded to two decimals.
# Replace by the exact boundary once the gate compares rationally (issue #108).
_FLOAT_MARGIN = 1e-9


@verifies("tool_req__coverage_gate_threshold", "tool_req__coverage_gate_exit_codes")
def test_raw_llvm_gate_rejects_high_threshold(example_project_with_llvm_coverage: Path, tmp_path: Path) -> None:
    """The raw gate rejects the partly covered consumer at 100%."""
    result = run_bazel(
        example_project_with_llvm_coverage,
        ["run", "@score_coverage//:generate_coverage_html", "--", str(tmp_path / "coverage")],
        expected_exit_code=1,
        env={"COVERAGE_THRESHOLD": "100"},
    )
    assert "Raw coverage" in result.stderr
    assert "below threshold 100%" in result.stderr


@pytest.fixture(name="justified_consumer")
def _justified_consumer(raw_consumer: Path, example_project_with_llvm_coverage: Path) -> Path:
    """The raw consumer plus the example's marked source and justification YAML."""
    for relative in (EXAMPLE_SOURCE, Path(EXAMPLE_JUSTIFICATIONS)):
        (raw_consumer / relative).parent.mkdir(parents=True, exist_ok=True)
        copyfile(example_project_with_llvm_coverage / relative, raw_consumer / relative)
    return raw_consumer


@pytest.fixture(name="line_totals")
def _line_totals(llvm_lcov: dict[str, list[str]]) -> tuple[int, int]:
    """(hit, found) line totals of the shared report, the raw gate's own input."""
    return lcov_totals(llvm_lcov)["lines"]


def _symptom(result: CompletedProcess[str], exit_code: int, diagnostic: str) -> None:
    """Accept only the documented symptom of a known problem; anything else is not that problem."""
    if result.returncode != exit_code or diagnostic not in result.stderr:
        pytest.fail(
            f"expected the known problem's symptom (exit {exit_code}, {diagnostic!r}), "
            f"got exit {result.returncode}:\n{result.stderr}"
        )


@verifies("tool_req__coverage_gate_unrounded", "tool_req__coverage_gate_metric", "tool_req__coverage_gate_exit_codes")
def test_raw_gate_compares_the_unrounded_lcov_percentage(raw_consumer: Path, line_totals: tuple[int, int]) -> None:
    """A threshold just below the exact raw percentage passes, one just above it fails."""
    hit, found = line_totals
    exact = 100 * hit / found
    if abs(exact - round(exact, 2)) <= _FLOAT_MARGIN:
        pytest.fail("the fixture's raw coverage must not be a two-decimal value")
    passing = run_cli(raw_consumer, threshold=repr(exact - _FLOAT_MARGIN))
    assert passing.returncode == 0, passing.stderr
    failing = run_cli(raw_consumer, threshold=repr(exact + _FLOAT_MARGIN))
    assert failing.returncode == 1, failing.stderr
    assert f"Raw coverage {exact:.2f}% is below threshold" in failing.stderr


@verifies("tool_req__coverage_gate_unrounded", "tool_req__coverage_gate_metric")
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="The effective gate compares the floored two-decimal value: "
    "https://github.com/eclipse-score/coverage_tool/issues/17",
)
def test_effective_gate_compares_the_unrounded_percentage(
    justified_consumer: Path, line_totals: tuple[int, int]
) -> None:
    """A threshold just below the exact effective percentage (one justified line) must pass like the raw gate."""
    hit, found = line_totals
    exact = 100 * (hit + 1) / found
    floored = floored_percent(hit + 1, found)
    if not floored < exact - _FLOAT_MARGIN:
        pytest.fail("the fixture's effective coverage must lie clearly above its two-decimal floor")
    result = run_cli(justified_consumer, "--yaml", EXAMPLE_JUSTIFICATIONS, threshold=repr(exact - _FLOAT_MARGIN))
    _symptom(result, 1, f"Effective coverage {floored:.2f}% is below threshold")
    assert result.returncode == 0, result.stderr


@verifies("tool_req__coverage_gate_threshold", "tool_req__coverage_gate_no_verdict")
@pytest.mark.parametrize("threshold", ["-1", "100.5", "nan", "inf"], ids=["negative", "above-100", "nan", "inf"])
def test_threshold_outside_the_percent_range_yields_no_verdict(raw_consumer: Path, threshold: str) -> None:
    """A threshold that is not a percentage is rejected before any report is produced."""
    result = run_cli(raw_consumer, "coverage", threshold=threshold)
    assert result.returncode == 2, result.stderr
    assert "COVERAGE_THRESHOLD must be within [0, 100]" in result.stderr
    assert not (raw_consumer / "coverage").exists()


@verifies("tool_req__coverage_gate_threshold")
@pytest.mark.parametrize("threshold", [None, ""], ids=["unset", "empty"])
def test_missing_threshold_defaults_to_100_percent(raw_consumer: Path, threshold: str | None) -> None:
    """Without a configured threshold the gate demands full coverage."""
    result = run_cli(raw_consumer, threshold=threshold)
    assert result.returncode == 1, result.stderr
    assert "below threshold 100%" in result.stderr


def _totals_cells(data: bytes, totals: dict[str, tuple[int, int]]) -> tuple[re.Match[bytes], re.Match[bytes]]:
    """The line and branch cells of the TOTALS row, verified against the LCOV totals before anyone relies on them.

    The TOTALS row ends the page with its function, line and branch cells; a
    page that does not end this way is a changed llvm-cov layout, which must
    fail loudly instead of ending up as the known problem.
    """
    cells = list(_INDEX_CELL.finditer(data))
    if len(cells) < 3:
        pytest.fail("the index page has no TOTALS row")
    line_cell, branch_cell = cells[-2], cells[-1]
    for cell, (hit, found) in ((line_cell, totals["lines"]), (branch_cell, totals["branches"])):
        if (int(cell.group(2)), int(cell.group(3))) != (hit, found):
            pytest.fail(f"the index page's totals {cell.group(0)!r} do not match the LCOV totals {hit}/{found}")
    return line_cell, branch_cell


def _cell(hit: int, found: int) -> bytes:
    return f"{100 * hit / found:.2f}% ({hit}/{found})".encode()


def _without_baseline_files(
    llvm_lcov: dict[str, list[str]], baseline_files: list[str]
) -> Callable[[str, bytes], bytes | None]:
    """A report rewrite that reproduces the reporter's fallback to test binaries only (issue #14).

    The baseline-only files vanish from the HTML report, pages and index rows
    alike, and the index totals are those of the remaining files, while the
    LCOV data still carries the baseline-only records at 0 %.
    """
    full = lcov_totals(llvm_lcov)
    reduced = lcov_totals({source: records for source, records in llvm_lcov.items() if source not in baseline_files})

    def transform(name: str, data: bytes) -> bytes | None:
        if name in {f"html_report/coverage/{source}.html" for source in baseline_files}:
            return None
        if name != "html_report/index.html":
            return data
        line_cell, branch_cell = _totals_cells(data, full)
        data = (
            data[: line_cell.start()]
            + _cell(*reduced["lines"])
            + data[line_cell.end() : branch_cell.start()]
            + _cell(*reduced["branches"])
            + data[branch_cell.end() :]
        )
        rows = re.compile(rb"<tr[^>]*>(?:(?!</tr>).)*?href='coverage/(?P<source>[^']+)\.html'.*?</tr>", re.DOTALL)
        return rows.sub(lambda row: b"" if row.group("source").decode() in baseline_files else row.group(0), data)

    return transform


def _strip_totals(name: str, data: bytes) -> bytes:
    """Remove every coverage cell from the index page so that no totals can be read."""
    return _INDEX_CELL.sub(b"", data) if name == "html_report/index.html" else data


@verifies("tool_req__coverage_gate_metric", "tool_req__coverage_gate_exit_codes")
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Effective coverage uses the HTML totals, which omit baseline-only files after the reporter's fallback: "
    "https://github.com/eclipse-score/coverage_tool/issues/14",
)
def test_effective_gate_does_not_pass_on_html_totals_that_omit_baseline_files(
    justified_consumer: Path, example_project_with_llvm_coverage: Path, llvm_lcov: dict[str, list[str]]
) -> None:
    """A threshold the LCOV data misses must fail, even if the HTML, missing the untested files, reaches it."""
    # In this fixture every file without a hit is a baseline-only file: no test links against it.
    baseline_files = sorted(source for source, records in llvm_lcov.items() if "LH:0" in records)
    if not baseline_files:
        pytest.fail("the fixture has no baseline-only files to omit")
    rewrite_report(
        example_project_with_llvm_coverage / REPORT_PATH,
        justified_consumer / REPORT_PATH,
        _without_baseline_files(llvm_lcov, baseline_files),
    )
    hit, found = lcov_totals(llvm_lcov)["lines"]
    baseline_found = sum(lcov_totals({source: llvm_lcov[source]})["lines"][1] for source in baseline_files)
    with_baseline = floored_percent(hit + 1, found)
    without_baseline = floored_percent(hit + 1, found - baseline_found)
    threshold = f"{(with_baseline + without_baseline) / 2:.2f}"

    result = run_cli(justified_consumer, "--yaml", EXAMPLE_JUSTIFICATIONS, threshold=threshold)
    _symptom(result, 0, f"Effective line coverage: {without_baseline}%")
    assert result.returncode == 1, f"effective coverage {with_baseline}% passed the threshold {threshold}%"


@verifies("tool_req__coverage_gate_no_verdict", "tool_req__coverage_gate_exit_codes")
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Missing HTML totals are treated as 0% instead of as a missing verdict: "
    "https://github.com/eclipse-score/coverage_tool/issues/15",
)
def test_effective_gate_without_html_totals_yields_no_verdict(
    justified_consumer: Path, example_project_with_llvm_coverage: Path
) -> None:
    """A report whose index page carries no totals cannot be evaluated, not even at a zero threshold."""
    rewrite_report(example_project_with_llvm_coverage / REPORT_PATH, justified_consumer / REPORT_PATH, _strip_totals)
    result = run_cli(justified_consumer, "--yaml", EXAMPLE_JUSTIFICATIONS, threshold="0")
    _symptom(result, 0, "Could not parse coverage totals from index.html")
    assert result.returncode == 2, result.stderr
