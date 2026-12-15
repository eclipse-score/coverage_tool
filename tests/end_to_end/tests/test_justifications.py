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
"""Justification resolution and the effective metric through the public CLI.

Each case places the shared LLVM report into an isolated consumer workspace
with its own copy of ``src/coverable.cpp`` and its own YAML. The lines used
for the scenarios are derived from the report's LCOV records: one uncovered
line, one covered line without branches, and one covered line with an
uncovered branch direction. Expected figures are computed from the LCOV
totals, independently of how the tool derives them.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent

import pytest
from _blackbox_support import (
    EXAMPLE_JUSTIFICATION_ID,
    EXAMPLE_MARKER,
    EXAMPLE_SOURCE,
    effective_report,
    floored_percent,
    lcov_totals,
    line_hits,
    lines_with_uncovered_branches,
    require_symptom,
    run_cli,
    summary_metric,
    verifies,
)

_SOURCE = EXAMPLE_SOURCE
_MARKER = EXAMPLE_MARKER
_ID = EXAMPLE_JUSTIFICATION_ID
_YAML = "justifications.yaml"
_ARCHIVE = "artifacts"


@dataclass(frozen=True)
class ScenarioLines:
    """Line numbers of ``src/coverable.cpp`` with the coverage states the scenarios need."""

    uncovered: int
    covered: int
    covered_with_uncovered_branch: int


@pytest.fixture(scope="module", name="lines")
def _lines(llvm_lcov: dict[str, list[str]]) -> ScenarioLines:
    """Pick the scenario lines from the measured record instead of hard-coding them."""
    records = llvm_lcov[str(_SOURCE)]
    hits = line_hits(records)
    branch_lines = lines_with_uncovered_branches(records)
    uncovered = [line for line, count in hits.items() if count == 0]
    plain_covered = [line for line, count in hits.items() if count > 0 and line not in branch_lines]
    partially_branched = [line for line in branch_lines if hits.get(line, 0) > 0]
    assert len(uncovered) == 1, f"the scenarios need exactly one uncovered line, got {uncovered}"
    assert plain_covered and partially_branched
    return ScenarioLines(uncovered[0], min(plain_covered), min(partially_branched))


@pytest.fixture(scope="module", name="totals")
def _totals(llvm_lcov: dict[str, list[str]]) -> dict[str, tuple[int, int]]:
    return lcov_totals(llvm_lcov)


@pytest.fixture(name="consumer")
def _consumer(raw_consumer: Path, example_project_with_llvm_coverage: Path) -> Path:
    """The raw consumer plus a marker-free copy of the example's justified source."""
    _write_source(raw_consumer, _annotated_source(example_project_with_llvm_coverage, {}))
    return raw_consumer


def _annotated_source(example_project: Path, comments: dict[int, str]) -> str:
    """The checked-in source with its marker removed and the given trailing comments added.

    Comments are appended to existing lines so that line numbers keep
    matching the report that was collected from the unmodified source.
    """
    lines = (example_project / _SOURCE).read_text(encoding="utf-8").split("\n")
    assert any(_MARKER in line for line in lines), f"{_SOURCE} no longer carries the expected marker"
    lines = [line.replace(_MARKER, "") for line in lines]
    for number, comment in comments.items():
        lines[number - 1] += f"  // {comment}"
    return "\n".join(lines)


def _write_source(workspace: Path, content: str, relative: Path = _SOURCE) -> None:
    (workspace / relative).parent.mkdir(parents=True, exist_ok=True)
    (workspace / relative).write_text(content, encoding="utf-8")


def _write_yaml(workspace: Path, entries: str) -> None:
    (workspace / _YAML).write_text(f"version: 1\njustifications:\n{dedent(entries)}", encoding="utf-8")


def _entry(platforms: str = "[linux]", locations: str = "") -> str:
    return f"""\
    - id: {_ID}
      category: other
      platforms: {platforms}
      reason: end-to-end scenario
{locations}"""


def _location(file: str, selector: str) -> str:
    return f"      locations:\n        - file: {file}\n          {selector}"


def _evaluate(workspace: Path, *args: str) -> dict:
    result = run_cli(workspace, "--yaml", _YAML, "--archive-dir", _ARCHIVE, *args)
    assert result.returncode == 0, result.stderr
    return effective_report(workspace / _ARCHIVE)


def _summary(workspace: Path) -> dict:
    return effective_report(workspace / _ARCHIVE)["summary"]


def _applied(report: dict) -> list[tuple[int, str]]:
    return sorted((entry["line"], entry["id"]) for entry in report["applied_justifications"])


def _with_region(workspace: Path, lines: ScenarioLines, *, closed: bool) -> None:
    """Surround the uncovered line of the marker-free source with START and, optionally, STOP markers."""
    source = (workspace / _SOURCE).read_text(encoding="utf-8").split("\n")
    source[lines.uncovered - 2] += f"  // COV_JUSTIFIED_START {_ID}"
    if closed:
        source[lines.uncovered] += "  // COV_JUSTIFIED_STOP"
    _write_source(workspace, "\n".join(source))


@verifies("tool_req__coverage_just_markers", "tool_req__coverage_eff_metric")
@pytest.mark.parametrize(
    "location",
    ["line: {line}", "lines: [{line}]", "line_start: {line}\n          line_end: {line}"],
    ids=["line", "lines", "range"],
)
def test_yaml_location_justifies_the_uncovered_line(
    consumer: Path, lines: ScenarioLines, totals: dict[str, tuple[int, int]], location: str
) -> None:
    """Each YAML location form justifies the line without an in-code marker and raises the effective metric."""
    _write_yaml(consumer, _entry(locations=_location(str(_SOURCE), location.format(line=lines.uncovered))))
    report = _evaluate(consumer)
    hit, found = totals["lines"]
    assert _applied(report) == [(lines.uncovered, _ID)]
    assert report["summary"]["justified_lines"] == 1
    assert report["summary"]["effective_line_coverage_pct"] == floored_percent(hit + 1, found)


@verifies("tool_req__coverage_just_markers")
def test_start_stop_markers_justify_the_lines_strictly_between(consumer: Path, lines: ScenarioLines) -> None:
    """A START/STOP region around the uncovered line justifies it, not the marker lines themselves."""
    _with_region(consumer, lines, closed=True)
    _write_yaml(consumer, _entry())
    report = _evaluate(consumer)
    assert _applied(report) == [(lines.uncovered, _ID)]
    assert report["summary"]["justified_lines"] == 1
    # The marker lines are covered: including one would show up as a stale
    # justification, not in the applied list. The manifest names every resolved line.
    assert report["summary"]["stale_justifications"] == 0
    with open(consumer / _ARCHIVE / "justification_report/manifest.json", encoding="utf-8") as manifest:
        resolved = json.load(manifest)["justified_files"]
    assert {path: sorted(int(line) for line in entries) for path, entries in resolved.items()} == {
        str(_SOURCE): [lines.uncovered]
    }


@verifies("tool_req__coverage_just_unknown_id")
def test_start_without_stop_justifies_nothing(consumer: Path, lines: ScenarioLines) -> None:
    """An unclosed region is a warning and leaves the effective metric at the raw value."""
    _with_region(consumer, lines, closed=False)
    _write_yaml(consumer, _entry())
    result = run_cli(consumer, "--yaml", _YAML, "--archive-dir", _ARCHIVE)
    assert result.returncode == 0, result.stderr
    assert "without matching STOP" in result.stderr
    summary = _summary(consumer)
    assert summary["justified_lines"] == 0
    assert summary["effective_line_coverage_pct"] == summary["raw_line_coverage_pct"]


@verifies("tool_req__coverage_eff_stale", "tool_req__coverage_eff_html")
def test_marker_on_a_covered_line_is_stale_and_not_counted(
    consumer: Path, example_project_with_llvm_coverage: Path, lines: ScenarioLines
) -> None:
    """A justification of a covered line is reported as stale and does not change the effective metric."""
    _write_source(
        consumer, _annotated_source(example_project_with_llvm_coverage, {lines.covered: f"COV_JUSTIFIED {_ID}"})
    )
    _write_yaml(consumer, _entry())
    result = run_cli(consumer, "--yaml", _YAML, "--archive-dir", _ARCHIVE)
    assert result.returncode == 0, result.stderr
    assert "1 stale justifications" in result.stderr
    report = effective_report(consumer / _ARCHIVE)
    assert report["summary"]["justified_lines"] == 0
    assert report["summary"]["stale_justifications"] == 1
    assert report["summary"]["effective_line_coverage_pct"] == report["summary"]["raw_line_coverage_pct"]
    assert [(entry["line"], entry["id"]) for entry in report["stale_justifications"]] == [(lines.covered, _ID)]
    summary = (consumer / _ARCHIVE / "justification_report/summary.txt").read_text(encoding="utf-8")
    assert "Stale justifications (1):" in summary
    assert f":{lines.covered} [{_ID}]" in summary


@verifies("tool_req__coverage_eff_branch_only", "tool_req__coverage_eff_metric")
def test_marker_on_a_covered_line_with_an_uncovered_branch_justifies_the_branch_only(
    consumer: Path,
    example_project_with_llvm_coverage: Path,
    lines: ScenarioLines,
    totals: dict[str, tuple[int, int]],
) -> None:
    """The uncovered direction counts as a justified branch; the line itself is neither justified nor stale."""
    line = lines.covered_with_uncovered_branch
    _write_source(consumer, _annotated_source(example_project_with_llvm_coverage, {line: f"COV_JUSTIFIED {_ID}"}))
    _write_yaml(consumer, _entry())
    report = _evaluate(consumer)
    summary = report["summary"]
    branch_hit, branch_found = totals["branches"]
    assert summary["justified_lines"] == 0
    assert summary["stale_justifications"] == 0
    assert summary["justified_branches"] == 1
    assert summary["effective_line_coverage_pct"] == summary["raw_line_coverage_pct"]
    assert summary["raw_branch_coverage_pct"] == floored_percent(branch_hit, branch_found)
    assert summary["effective_branch_coverage_pct"] == floored_percent(branch_hit + 1, branch_found)
    text = (consumer / _ARCHIVE / "justification_report/summary.txt").read_text(encoding="utf-8")
    assert summary_metric(text, "Justified branches") == 1
    assert summary_metric(text, "Effective branch coverage", "%") == summary["effective_branch_coverage_pct"]


@verifies("tool_req__coverage_just_platform")
def test_platform_filter_applies_only_the_selected_platforms_justifications(
    consumer: Path, example_project_with_llvm_coverage: Path, lines: ScenarioLines
) -> None:
    """A QNX-only justification is unknown on the default platform and applies with --platform qnx."""
    _write_source(
        consumer, _annotated_source(example_project_with_llvm_coverage, {lines.uncovered: f"COV_JUSTIFIED {_ID}"})
    )
    _write_yaml(consumer, _entry(platforms="[qnx]"))

    linux = run_cli(consumer, "--yaml", _YAML, "--archive-dir", _ARCHIVE)
    assert linux.returncode == 0, linux.stderr
    assert f"references unknown ID '{_ID}'" in linux.stderr
    assert _summary(consumer)["justified_lines"] == 0
    assert (consumer / "coverage_linux/index.html").is_file()

    qnx = run_cli(consumer, "--yaml", _YAML, "--archive-dir", _ARCHIVE, "--platform", "qnx")
    assert qnx.returncode == 0, qnx.stderr
    assert "unknown ID" not in qnx.stderr
    assert _summary(consumer)["justified_lines"] == 1
    assert (consumer / "coverage_qnx/index.html").is_file()


@verifies("tool_req__coverage_eff_path_match")
@pytest.mark.parametrize(
    "justified_path, applies", [("coverable.cpp", True), ("rable.cpp", False)], ids=["component", "suffix-only"]
)
def test_justified_paths_match_report_pages_at_path_component_boundaries(
    consumer: Path, lines: ScenarioLines, justified_path: str, applies: bool
) -> None:
    """A justification for a shorter path applies to src/coverable.cpp only when it ends at a path component."""
    # Known deviation: a justification should apply only to the file it names. The "component" case
    # pins today's behaviour until https://github.com/eclipse-score/coverage_tool/issues/113 is fixed.
    # The location's file must exist; an identical copy outside src/ serves as the justified path.
    _write_source(consumer, (consumer / _SOURCE).read_text(encoding="utf-8"), Path(justified_path))
    _write_yaml(consumer, _entry(locations=_location(justified_path, f"line: {lines.uncovered}")))
    report = _evaluate(consumer)
    assert report["summary"]["justified_lines"] == (1 if applies else 0)


@verifies("tool_req__coverage_eff_html")
def test_justified_line_is_marked_in_the_html_report(
    consumer: Path, example_project_with_llvm_coverage: Path, lines: ScenarioLines, llvm_lcov: dict[str, list[str]]
) -> None:
    """The index shows effective figures, the file row its adjusted count, and the justified line the J marker."""
    _write_source(
        consumer, _annotated_source(example_project_with_llvm_coverage, {lines.uncovered: f"COV_JUSTIFIED {_ID}"})
    )
    _write_yaml(consumer, _entry())
    summary = _evaluate(consumer, "coverage")["summary"]
    index = (consumer / "coverage/index.html").read_text(encoding="utf-8")
    assert f"Effective Line Coverage: {summary['effective_line_coverage_pct']}%" in index
    assert f"Raw: {summary['raw_line_coverage_pct']}%" in index
    file_hits = line_hits(llvm_lcov[str(_SOURCE)])
    covered = sum(1 for count in file_hits.values() if count > 0)
    assert f"({covered + 1}/{len(file_hits)})" in index, "file row does not show the justified line as covered"
    page = (consumer / "coverage/coverage" / f"{_SOURCE}.html").read_text(encoding="utf-8")
    row = re.search(rf"<a name='L{lines.uncovered}'.*?</tr>", page, re.DOTALL)
    assert row, f"no row for line {lines.uncovered} on the source page"
    assert f"title='Justified [{_ID}]: end-to-end scenario'" in row.group(0)
    assert "<pre>J</pre>" in row.group(0)
    assert page.count("<pre>J</pre>") == 1, "the J marker appears on lines without a justification"


@verifies("tool_req__coverage_just_yaml", "tool_req__coverage_gate_no_verdict", "tool_req__coverage_gate_exit_codes")
@pytest.mark.parametrize(
    "entries, finding",
    [
        ("    - id: {id}\n      category: other\n      reason: r\n", "missing 'platforms'"),
        ("    - id: {id}\n      category: made-up\n      platforms: [linux]\n      reason: r\n", "invalid category"),
        ("    - id: {id}\n      category: other\n      platforms: []\n      reason: r\n", "must not be empty"),
        ("    - id: Not_Kebab\n      category: other\n      platforms: [linux]\n      reason: r\n", "kebab-case"),
        (
            "    - id: {id}\n      category: other\n      platforms: [linux]\n      reason: r\n"
            "    - id: {id}\n      category: other\n      platforms: [linux]\n      reason: r\n",
            "duplicate ID",
        ),
        (
            "    - id: {id}\n      category: other\n      platforms: [linux]\n      reason: r\n      locations: 3\n",
            "'locations' must be a list",
        ),
    ],
    ids=["no-platforms", "bad-category", "empty-platforms", "bad-id", "duplicate-id", "bad-locations"],
)
def test_invalid_yaml_yields_no_verdict(consumer: Path, entries: str, finding: str) -> None:
    """A YAML that fails validation ends the run with exit 2 and the finding, even at a zero threshold."""
    (consumer / _YAML).write_text(f"version: 1\njustifications:\n{entries.format(id=_ID)}", encoding="utf-8")
    result = run_cli(consumer, "--yaml", _YAML)
    assert result.returncode == 2, result.stderr
    assert "YAML validation" in result.stderr
    assert finding in result.stderr
    assert "justify failed" in result.stderr


@verifies("tool_req__coverage_just_missing_file", "tool_req__coverage_gate_no_verdict")
def test_location_in_a_missing_file_yields_no_verdict(consumer: Path, lines: ScenarioLines) -> None:
    """A YAML location whose file does not exist is an error, not a silently skipped justification."""
    _write_yaml(consumer, _entry(locations=_location("src/gone.cpp", f"line: {lines.uncovered}")))
    result = run_cli(consumer, "--yaml", _YAML)
    assert result.returncode == 2, result.stderr
    assert "File not found for justification" in result.stderr
    assert "src/gone.cpp" in result.stderr


@verifies("tool_req__coverage_gate_no_verdict")
def test_missing_yaml_file_yields_no_verdict(consumer: Path) -> None:
    """A --yaml path that does not exist cannot produce a verdict."""
    result = run_cli(consumer, "--yaml", "nowhere.yaml")
    assert result.returncode == 2, result.stderr
    assert "nowhere.yaml not found" in result.stderr


@verifies("tool_req__coverage_just_yaml", "tool_req__coverage_gate_exit_codes")
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="A YAML syntax error escapes as a traceback with exit 1: "
    "https://github.com/eclipse-score/coverage_tool/issues/16",
)
def test_unparseable_yaml_yields_no_verdict(consumer: Path) -> None:
    """A YAML syntax error must end with exit 2 like every other broken input."""
    (consumer / _YAML).write_text("version: [1\njustifications: ]\n", encoding="utf-8")
    result = run_cli(consumer, "--yaml", _YAML)
    if result.returncode != 2:
        # Documented symptom: the YAML parser's exception escapes as a traceback with exit 1.
        require_symptom(result, 1, "yaml.parser.ParserError: while parsing a flow sequence")
    assert result.returncode == 2, result.stderr
