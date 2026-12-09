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
for the known-problem cases, the report's own consistency. Preconditions of
the expected failures are checked with ``pytest.fail``: an assertion would be
swallowed by ``raises=AssertionError`` and disguise a broken fixture as the
known problem.
"""

import math
import re
from collections.abc import Callable
from pathlib import Path
from shutil import copyfile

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


def _exact_percent(hit: int, found: int) -> float:
    """The gate's percentage in the gate's own evaluation order (``100.0 * hit / found``), bit for bit."""
    return 100.0 * hit / found


@verifies("tool_req__coverage_gate_unrounded", "tool_req__coverage_gate_metric", "tool_req__coverage_gate_exit_codes")
def test_raw_gate_compares_the_unrounded_lcov_percentage(raw_consumer: Path, line_totals: tuple[int, int]) -> None:
    """The exact raw percentage passes as threshold; the next representable value above it fails."""
    hit, found = line_totals
    exact = _exact_percent(hit, found)
    if exact == round(exact, 2):
        pytest.fail("the fixture's raw coverage must not be a two-decimal value")
    passing = run_cli(raw_consumer, threshold=repr(exact))
    assert passing.returncode == 0, passing.stderr
    failing = run_cli(raw_consumer, threshold=repr(math.nextafter(exact, 100.0)))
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
    """The exact effective percentage (one justified line) must pass as threshold like the raw gate does."""
    hit, found = line_totals
    exact = _exact_percent(hit + 1, found)
    if floored_percent(hit + 1, found) >= exact:
        pytest.fail("the fixture's effective coverage must not be a two-decimal value")
    result = run_cli(justified_consumer, "--yaml", EXAMPLE_JUSTIFICATIONS, threshold=repr(exact))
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


def _index_line_cell(data: bytes, line_totals: tuple[int, int]) -> re.Match[bytes]:
    """The line cell of the TOTALS row, verified against the LCOV totals before anyone relies on it.

    The TOTALS row ends the page with its function, line and branch cells;
    a page that does not end this way is a changed llvm-cov layout, which
    must fail loudly instead of ending up as the known problem.
    """
    cells = list(_INDEX_CELL.finditer(data))
    if len(cells) < 3:
        pytest.fail("the index page has no TOTALS row")
    line_cell = cells[-2]
    hit, found = line_totals
    if (int(line_cell.group(2)), int(line_cell.group(3))) != (hit, found):
        pytest.fail(f"the index page's line totals {line_cell.group(0)!r} do not match the LCOV totals {hit}/{found}")
    return line_cell


def _inflating_line_totals(line_totals: tuple[int, int]) -> Callable[[str, bytes], bytes]:
    """A report rewrite that makes the index page claim full line coverage while the LCOV data stays unchanged."""

    def transform(name: str, data: bytes) -> bytes:
        if name != "html_report/index.html":
            return data
        line_cell = _index_line_cell(data, line_totals)
        found = line_cell.group(3)
        return data[: line_cell.start()] + b"100.00% (" + found + b"/" + found + b")" + data[line_cell.end() :]

    return transform


def _strip_totals(name: str, data: bytes) -> bytes:
    """Remove every coverage cell from the index page so that no totals can be read."""
    return _INDEX_CELL.sub(b"", data) if name == "html_report/index.html" else data


@verifies("tool_req__coverage_gate_metric", "tool_req__coverage_gate_exit_codes")
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Effective coverage trusts HTML totals that disagree with the LCOV data: "
    "https://github.com/eclipse-score/coverage_tool/issues/14",
)
def test_effective_gate_does_not_pass_on_html_totals_that_disagree_with_lcov(
    justified_consumer: Path, example_project_with_llvm_coverage: Path, line_totals: tuple[int, int]
) -> None:
    """An index page claiming 100% while LCOV shows uncovered lines must not yield a passing verdict."""
    rewrite_report(
        example_project_with_llvm_coverage / REPORT_PATH,
        justified_consumer / REPORT_PATH,
        _inflating_line_totals(line_totals),
    )
    result = run_cli(justified_consumer, "--yaml", EXAMPLE_JUSTIFICATIONS, threshold="100")
    assert result.returncode in (1, 2), result.stderr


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
    assert result.returncode == 2, result.stderr
