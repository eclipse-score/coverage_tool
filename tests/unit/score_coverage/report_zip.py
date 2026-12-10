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
"""Checks on the report zip shared by the llvm-cov and gcov reporter tests."""

import xml.etree.ElementTree as ET
import zipfile


def cobertura_line_hits(report: zipfile.ZipFile) -> dict[str, dict[int, int]]:
    """Line hits per file of the zip's ``cobertura_report/cobertura.xml`` (class lines, not method lines)."""
    root = ET.fromstring(report.read("cobertura_report/cobertura.xml"))
    return {
        cls.attrib["filename"]: {
            int(line.attrib["number"]): int(line.attrib["hits"]) for line in cls.findall("lines/line")
        }
        for cls in root.iter("class")
    }


def lcov_line_hits(lcov: str) -> dict[str, dict[int, int]]:
    """``DA`` line hits per ``SF`` file of an LCOV tracefile, read independently of the converter."""
    files: dict[str, dict[int, int]] = {}
    current: dict[int, int] = {}
    for record in lcov.splitlines():
        if record.startswith("SF:"):
            current = files.setdefault(record[3:], {})
        elif record.startswith("DA:"):
            number, hits = record[3:].split(",")[:2]
            current[int(number)] = current.get(int(number), 0) + int(hits)
    return files


def assert_cobertura_matches_lcov(report: zipfile.ZipFile) -> None:
    """The zip's Cobertura XML covers the same files as its LCOV and carries the same line hits."""
    cobertura = cobertura_line_hits(report)
    lcov = lcov_line_hits(report.read("lcov_report/lcov.dat").decode())
    assert set(cobertura) == set(lcov), f"Cobertura files {sorted(cobertura)} != LCOV files {sorted(lcov)}"
    for source, lines in lcov.items():
        # Cobertura may add branch-only lines; every LCOV line must keep its count.
        mismatched = {
            number: (hits, cobertura[source].get(number))
            for number, hits in lines.items()
            if cobertura[source].get(number) != hits
        }
        assert not mismatched, f"{source}: (LCOV, Cobertura) hits differ on lines {mismatched}"
