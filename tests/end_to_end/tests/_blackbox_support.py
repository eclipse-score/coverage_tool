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
"""Local Bazel execution and requirement metadata for end-to-end pytest cases."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from attribute_plugin import Decorator, DerivationTechnique, add_test_properties

# Where `bazel coverage` leaves the reporter's zip inside a consumer workspace.
REPORT_PATH = Path("bazel-out/_coverage/_coverage_report.dat")

# The example project's justified source: one uncovered line carries the marker
# of the one entry in its justification YAML.
EXAMPLE_SOURCE = Path("src/coverable.cpp")
EXAMPLE_JUSTIFICATIONS = "tools/coverage/coverage_justifications.yaml"
EXAMPLE_JUSTIFICATION_ID = "itest-positive-branch"
EXAMPLE_MARKER = f"  // COV_JUSTIFIED {EXAMPLE_JUSTIFICATION_ID}"

EXPECTED_CPP_UNMAPPED = (
    "compiled-without-code\tsrc/empty_unit.cpp",
    "declaration-only\tlib/cross_pkg.h",
    "declaration-only\tsrc/coverable.h",
    "declaration-only\tsrc/uncovered.h",
    "no-data\tsrc/platform_dep.h",
    "no-data\tsrc/unused_api.h",
)


class HtmlPage(HTMLParser):
    """Read links, stylesheets and table cells without depending on HTML formatting or CSS classes."""

    def __init__(self, content: str) -> None:
        super().__init__()
        self.anchors: list[tuple[str, str]] = []
        self.stylesheets: list[str] = []
        self.rows: list[list[str]] = []
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self.feed(content)

    @property
    def links(self) -> list[str]:
        """Return the destinations of the page's anchors."""
        return [href for _, href in self.anchors]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        href = attributes.get("href")
        if tag == "a" and href:
            self._anchor_href = href
            self._anchor_text = []
        if tag == "link" and href and "stylesheet" in (attributes.get("rel") or "").split():
            self.stylesheets.append(href)
        if tag == "tr":
            self._row = []
        if tag in ("td", "th"):
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._anchor_href is not None:
            self._anchor_text.append(data)
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor_href is not None:
            text = " ".join("".join(self._anchor_text).split())
            self.anchors.append((text, self._anchor_href))
            self._anchor_href = None
        if tag in ("td", "th") and self._cell is not None:
            if self._row is not None:
                self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        if tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None


def run_bazel(
    workspace: Path,
    args: list[str],
    *,
    expected_exit_code: int = 0,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a consumer-facing Bazel command, check its exit code and capture its output.

    ``env`` overrides selected inherited variables for a single invocation,
    while preserving the rest of the host environment.
    """
    command = shutil.which("bazel")
    assert command, "Bazel must be available on PATH to run the integration scenarios"
    process_env = os.environ.copy()
    # A nested coverage command must not append its output to the enclosing CI
    # step's summary; only the outer workflow owns that summary file.
    process_env.pop("GITHUB_STEP_SUMMARY", None)
    if env:
        process_env.update(env)
    # Bazel uses TEST_TMPDIR as the nested command's default output root. Remove
    # the outer test's disposable value so nested Bazel can reuse the consumer's
    # normal output base, extracted toolchains and the host download cache.
    process_env.pop("TEST_TMPDIR", None)
    result = subprocess.run(
        [command, *args],
        cwd=workspace,
        env=process_env,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == expected_exit_code, (
        f"command: {' '.join(result.args)}\n"
        f"expected exit code {expected_exit_code}, got {result.returncode}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    return result


def run_cli(
    workspace: Path, *args: str, threshold: str | None = "0", env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Launch the Bazel-built CLI with the workspace environment normally set by bazel run.

    The exit code is returned, not checked: the CLI's verdict is what these
    tests observe. ``threshold`` is the COVERAGE_THRESHOLD value, ``None``
    leaves the variable unset.
    """
    # Keep the runfiles path intact so the launcher can find its packaged dependencies.
    executable = Path(__file__).absolute().parents[3] / "score_coverage/generate_coverage_html"
    process_env = os.environ.copy()
    process_env.pop("GITHUB_STEP_SUMMARY", None)
    process_env.pop("COVERAGE_THRESHOLD", None)
    process_env["BUILD_WORKSPACE_DIRECTORY"] = str(workspace)
    if threshold is not None:
        process_env["COVERAGE_THRESHOLD"] = threshold
    if env:
        process_env.update(env)
    return subprocess.run(
        [executable, *args], cwd=workspace, env=process_env, capture_output=True, text=True, check=False
    )


def require_symptom(result: subprocess.CompletedProcess[str], exit_code: int, diagnostic: str) -> None:
    """Accept only the documented symptom of a known problem; anything else is not that problem.

    Call it only once the intended outcome is missed, so that a fixed problem
    still reaches the intended assertion and strict mode reports XPASS.
    """
    if result.returncode != exit_code or diagnostic not in result.stderr:
        pytest.fail(
            f"expected the known problem's symptom (exit {exit_code}, {diagnostic!r}), "
            f"got exit {result.returncode}:\n{result.stderr}"
        )


def consumer_workspace(root: Path, report: Path, *, test_logs: bool = True) -> Path:
    """Lay out the minimum the CLI needs from a consumer checkout: the report zip and a test logs directory."""
    target = root / REPORT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(report, target)
    if test_logs:
        (root / "bazel-testlogs").mkdir(exist_ok=True)
    return root


def rewrite_report(source: Path, target: Path, transform: Callable[[str, bytes], bytes | None]) -> None:
    """Copy a report zip while ``transform`` replaces each member's bytes, or drops the member with ``None``."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(source) as original, ZipFile(target, "w", ZIP_DEFLATED) as rewritten:
        for info in original.infolist():
            data = transform(info.filename, original.read(info.filename))
            if data is not None:
                rewritten.writestr(info.filename, data)


def effective_report(archive_dir: Path) -> dict[str, Any]:
    """Read the archived justification report (report.json) produced with --yaml."""
    with open(archive_dir / "justification_report/report.json", encoding="utf-8") as report:
        return json.load(report)


def lcov_records(content: str) -> dict[str, list[str]]:
    """Index LCOV records by source path, ignoring comments and function metadata.

    The hand-derived reference validates line and branch data, independently
    of entry order and compiler-generated function names. Reject duplicate or
    incomplete records rather than hiding them during normalization.
    """
    records: dict[str, list[str]] = {}
    source: str | None = None
    entries: list[str] = []
    for line in content.splitlines():
        if not line or line.startswith(("#", "FN")):
            continue
        if line.startswith("SF:"):
            assert source is None, f"Unterminated LCOV record for {source}"
            source, entries = line[3:], []
        elif line == "end_of_record":
            assert source is not None, "LCOV record has no source path"
            assert source not in records, f"Duplicate LCOV record for {source}"
            records[source] = sorted(entries)
            source = None
        else:
            assert source is not None, f"LCOV entry outside a source record: {line}"
            entries.append(line)
    assert source is None, f"Unterminated LCOV record for {source}"
    return records


def lcov_totals(records: dict[str, list[str]]) -> dict[str, tuple[int, int]]:
    """Sum the LH/LF and BRH/BRF summaries of all records into (hit, found) pairs."""
    sums = {"LH": 0, "LF": 0, "BRH": 0, "BRF": 0}
    for entries in records.values():
        for entry in entries:
            key, _, value = entry.partition(":")
            if key in sums:
                sums[key] += int(value)
    return {"lines": (sums["LH"], sums["LF"]), "branches": (sums["BRH"], sums["BRF"])}


def line_hits(records: list[str]) -> dict[int, int]:
    """Execution count per instrumented line of one LCOV record (``DA:<line>,<count>[,<checksum>]``)."""
    hits = {}
    for entry in records:
        if entry.startswith("DA:"):
            line, count = entry[3:].split(",")[:2]
            hits[int(line)] = int(count)
    return hits


def lines_with_uncovered_branches(records: list[str]) -> set[int]:
    """Lines of one LCOV record with a measured branch that was never taken.

    The scenarios built on this need measured counters; a branch gcov never
    evaluated (``BRDA:<line>,<block>,<branch>,-``) is reported as an error
    instead of being silently classified either way.
    """
    lines = set()
    for entry in records:
        if entry.startswith("BRDA:"):
            line, _, _, taken = entry[5:].split(",")
            if taken == "-":
                raise ValueError(f"branch without measurement, scenario selection needs measured branches: {entry}")
            if taken == "0":
                lines.add(int(line))
    return lines


def floored_percent(hit: int, found: int) -> float:
    """The two-decimal floor the effective metric reports, computed exactly in integers."""
    return (10000 * hit // found) / 100 if found else 0.0


def summary_metric(content: str, label: str, unit: str = "") -> float:
    """Read a named number from the human-readable justification summary."""
    metric = re.search(rf"^{re.escape(label)}:[ \t]+(\d+(?:\.\d+)?){re.escape(unit)}$", content, re.MULTILINE)
    assert metric is not None, f"Missing or invalid {label!r} in justification summary:\n{content}"
    return float(metric.group(1))


def verifies(*requirements: str, derivation: DerivationTechnique = "requirements-analysis") -> Decorator:
    """Attach requirement metadata to a plain pytest interface scenario."""
    # Keep this adapter temporary until the project settles how score_pytest
    # and sphinx-needs-test-reports should provide metadata for pytest functions.
    return add_test_properties(
        partially_verifies=list(requirements),
        test_type="interface-test",
        derivation_technique=derivation,
    )
