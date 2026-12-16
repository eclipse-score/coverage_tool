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
"""CLI verdicts, diagnostics, output locations and archives with isolated report inputs."""

import re
from collections.abc import Callable
from pathlib import Path
from shutil import copyfile

import pytest
from _blackbox_support import (
    EXAMPLE_JUSTIFICATION_ID,
    EXAMPLE_JUSTIFICATIONS,
    EXAMPLE_SOURCE,
    REPORT_PATH,
    add_test_properties,
    consumer_workspace,
    rewrite_report,
    run_cli,
    summary_metric,
    verifies,
)


@verifies("tool_req__coverage_no_verdict")
def test_missing_report_returns_no_verdict(tmp_path: Path) -> None:
    """An empty workspace gets exit 2 and instructions for collecting coverage."""
    result = run_cli(tmp_path)
    assert result.returncode == 2, result.stderr
    assert "Coverage report not found" in result.stderr
    assert "Run 'bazel coverage" in result.stderr


@verifies("tool_req__coverage_no_verdict", "tool_req__coverage_gate")
def test_corrupt_report_returns_no_verdict(tmp_path: Path) -> None:
    """A corrupt report cannot yield a passing verdict even at a zero threshold."""
    report = tmp_path / REPORT_PATH
    report.parent.mkdir(parents=True)
    report.write_text("not a zip archive", encoding="utf-8")

    result = run_cli(tmp_path)
    assert result.returncode == 2, result.stderr
    assert "not a score_coverage report zip" in result.stderr


@verifies("tool_req__coverage_no_verdict")
def test_invalid_threshold_returns_no_verdict(tmp_path: Path) -> None:
    """A nonnumeric threshold is diagnosed before the CLI looks for coverage data."""
    result = run_cli(tmp_path, threshold="lenient")
    assert result.returncode == 2, result.stderr
    assert "COVERAGE_THRESHOLD must be a number" in result.stderr


def _drop_html(name: str, data: bytes) -> bytes | None:
    return None if name.startswith("html_report/") else data


def _inflate_hits(name: str, data: bytes) -> bytes:
    """Raise every LH summary above its LF."""
    if name != "lcov_report/lcov.dat":
        return data
    return re.sub(rb"^LH:(\d+)$", lambda m: b"LH:" + str(int(m.group(1)) + 1000).encode(), data, flags=re.MULTILINE)


def _zero_lines(name: str, data: bytes) -> bytes:
    """Declare every record without instrumented lines."""
    if name != "lcov_report/lcov.dat":
        return data
    return re.sub(rb"^(LF|LH):\d+$", rb"\1:0", data, flags=re.MULTILINE)


@verifies("tool_req__coverage_no_verdict")
@pytest.mark.parametrize(
    "transform, message",
    [
        (_drop_html, "html_report/ not found"),
        (_inflate_hits, "corrupt LCOV data"),
        (_zero_lines, "no instrumented lines"),
    ],
    ids=["no-html", "hits-exceed-lines", "no-instrumented-lines"],
)
def test_inconsistent_report_returns_no_verdict(
    raw_consumer: Path,
    example_project_with_llvm_coverage: Path,
    transform: Callable[[str, bytes], bytes | None],
    message: str,
) -> None:
    """A report that is missing a part or contradicts itself yields exit 2, never a verdict."""
    rewrite_report(example_project_with_llvm_coverage / REPORT_PATH, raw_consumer / REPORT_PATH, transform)
    result = run_cli(raw_consumer)
    assert result.returncode == 2, result.stderr
    assert message in result.stderr


@add_test_properties(partially_verifies=[], test_type="interface-test", derivation_technique="design-analysis")
@pytest.mark.parametrize(
    "arguments, directory", [((), "coverage_linux"), (("--platform", "qnx"), "coverage_qnx")], ids=["default", "qnx"]
)
def test_html_output_directory_defaults_to_the_platform_name(
    raw_consumer: Path, arguments: tuple[str, ...], directory: str
) -> None:
    """Without an output directory the HTML report lands in coverage_<platform> of the workspace."""
    result = run_cli(raw_consumer, *arguments)
    assert result.returncode == 0, result.stderr
    assert (raw_consumer / directory / "index.html").is_file()
    assert f"Coverage report written to: {raw_consumer / directory}" in result.stdout


@add_test_properties(partially_verifies=[], test_type="interface-test", derivation_technique="design-analysis")
def test_existing_html_output_directory_is_replaced(raw_consumer: Path) -> None:
    """Stale files of an earlier run do not survive in the HTML output directory."""
    output = raw_consumer / "coverage"
    output.mkdir()
    (output / "stale.html").write_text("old", encoding="utf-8")
    result = run_cli(raw_consumer, "coverage")
    assert result.returncode == 0, result.stderr
    assert (output / "index.html").is_file()
    assert not (output / "stale.html").exists()


@verifies("tool_req__coverage_completeness")
def test_in_scope_files_without_data_are_reported_on_stderr(raw_consumer: Path) -> None:
    """The no-data findings of the report are repeated as a warning; benign categories are not."""
    result = run_cli(raw_consumer)
    assert result.returncode == 0, result.stderr
    assert "WARNING: 2 in-scope files have no coverage data" in result.stderr
    assert "  - src/platform_dep.h" in result.stderr
    assert "  - src/unused_api.h" in result.stderr
    assert "empty_unit.cpp" not in result.stderr
    assert "coverable.h" not in result.stderr


def _write_junit(raw_consumer: Path, test_label: str) -> Path:
    xml = raw_consumer / "bazel-testlogs" / test_label / "test.xml"
    xml.parent.mkdir(parents=True)
    xml.write_text("<testsuites/>", encoding="utf-8")
    return xml


@verifies("tool_req__coverage_archive")
def test_archive_copies_junit_results_with_their_tree(raw_consumer: Path) -> None:
    """Every test.xml below bazel-testlogs is archived under its workspace-relative path."""
    _write_junit(raw_consumer, "src/coverable_test")
    _write_junit(raw_consumer, "lib/test/cross_pkg_test")
    result = run_cli(raw_consumer, "--archive-dir", "artifacts")
    assert result.returncode == 0, result.stderr
    assert (raw_consumer / "artifacts/bazel-testlogs/src/coverable_test/test.xml").is_file()
    assert (raw_consumer / "artifacts/bazel-testlogs/lib/test/cross_pkg_test/test.xml").is_file()


@verifies("tool_req__coverage_archive")
def test_testlogs_subdirectory_limits_the_archived_junit_results(raw_consumer: Path) -> None:
    """--testlogs-subdir archives only the results below that subdirectory."""
    _write_junit(raw_consumer, "src/coverable_test")
    _write_junit(raw_consumer, "lib/test/cross_pkg_test")
    result = run_cli(raw_consumer, "--archive-dir", "artifacts", "--testlogs-subdir", "lib")
    assert result.returncode == 0, result.stderr
    assert (raw_consumer / "artifacts/bazel-testlogs/lib/test/cross_pkg_test/test.xml").is_file()
    assert not (raw_consumer / "artifacts/bazel-testlogs/src").exists()


@verifies("tool_req__coverage_archive", "tool_req__coverage_no_verdict")
def test_archive_without_test_logs_yields_no_verdict(tmp_path: Path, example_project_with_llvm_coverage: Path) -> None:
    """Archiving needs the test logs; a passing gate does not hide their absence."""
    consumer = consumer_workspace(tmp_path, example_project_with_llvm_coverage / REPORT_PATH, test_logs=False)
    result = run_cli(consumer, "--archive-dir", "artifacts")
    assert result.returncode == 2, result.stderr
    assert "test logs directory not found" in result.stderr


@verifies("tool_req__coverage_justifications", "tool_req__coverage_warnings")
def test_unknown_marker_warns_without_increasing_coverage(
    raw_consumer: Path, example_project_with_llvm_coverage: Path
) -> None:
    """A typo in an uncovered line's marker prevents the configured justification from applying."""
    (raw_consumer / EXAMPLE_SOURCE.parent).mkdir()
    content = (example_project_with_llvm_coverage / EXAMPLE_SOURCE).read_text(encoding="utf-8")
    (raw_consumer / EXAMPLE_SOURCE).write_text(
        content.replace(EXAMPLE_JUSTIFICATION_ID, "itest-typo-branch"), encoding="utf-8"
    )
    copyfile(example_project_with_llvm_coverage / EXAMPLE_JUSTIFICATIONS, raw_consumer / "justifications.yaml")

    result = run_cli(raw_consumer, "--yaml", "justifications.yaml", "--archive-dir", "artifacts", threshold="10")
    assert result.returncode == 0, result.stderr
    assert "references unknown ID 'itest-typo-branch'" in result.stderr
    summary = (raw_consumer / "artifacts/justification_report/summary.txt").read_text(encoding="utf-8")
    assert summary_metric(summary, "Effective line coverage", "%") == summary_metric(summary, "Raw line coverage", "%")
