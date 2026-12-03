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
"""Convert an LCOV trace into Cobertura XML.

Both reporters (LLVM and gcov) write ``lcov_report/lcov.dat``; this module
renders the same data as ``cobertura_report/cobertura.xml`` so downstream tools
need not care which backend produced it. Stdlib only.

Mapping: one ``<package>`` per source directory, one ``<class>`` per source
file. ``DA`` becomes ``<line>``, ``BRDA`` the branches of that line
(``condition-coverage``), ``FN``/``FNDA`` a ``<method>`` (its start line).
Records of the same ``SF`` path are summed. The ``timestamp`` is fixed at 0 so
the output is reproducible.

Usage:
    cobertura.py --lcov <lcov.dat> --output <cobertura.xml>
"""

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

COBERTURA_VERSION = "1.0"


@dataclass
class _File:
    """Coverage of one source file as read from LCOV."""

    lines: dict[int, int] = field(default_factory=dict)
    """line -> execution count."""
    branches: dict[int, dict[tuple[str, str], int]] = field(default_factory=dict)
    """line -> {(block, branch): taken count}; never-evaluated ('-') counts as 0."""
    functions: dict[str, tuple[int, int]] = field(default_factory=dict)
    """function name -> (start line, execution count)."""


def parse_lcov(content: str) -> dict[str, _File]:
    """Parse LCOV text into ``{SF path: _File}``; records of one path are summed."""
    files: dict[str, _File] = {}
    current: _File | None = None
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("SF:"):
            current = files.setdefault(line[3:], _File())
        elif line == "end_of_record":
            current = None
        elif current is None:
            continue
        elif line.startswith("DA:"):
            number, hits = line[3:].split(",")[:2]
            current.lines[int(number)] = current.lines.get(int(number), 0) + max(0, int(hits))
        elif line.startswith("BRDA:"):
            number, block, branch, taken = line[5:].split(",", 3)
            per_line = current.branches.setdefault(int(number), {})
            per_line[(block, branch)] = per_line.get((block, branch), 0) + (0 if taken == "-" else max(0, int(taken)))
        elif line.startswith("FN:"):
            start, name = line[3:].split(",", 1)
            _, hits = current.functions.get(name, (0, 0))
            current.functions[name] = (int(start), hits)
        elif line.startswith("FNDA:"):
            hits, name = line[5:].split(",", 1)
            start, total = current.functions.get(name, (0, 0))
            current.functions[name] = (start, total + int(hits))
    return files


def _rate(covered: int, valid: int) -> str:
    """Cobertura rate attribute: fraction in [0, 1]; 0 when nothing is valid."""
    return f"{covered / valid:.6g}" if valid else "0"


def _line_branches(branches: dict[tuple[str, str], int]) -> tuple[int, int]:
    return sum(1 for hits in branches.values() if hits > 0), len(branches)


def _class_element(name: str, file: _File) -> tuple[ET.Element, int, int, int, int]:
    """``<class>`` element plus (lines covered, lines valid, branches covered, branches valid)."""
    lines_valid = len(file.lines)
    lines_covered = sum(1 for hits in file.lines.values() if hits > 0)
    branches_covered = sum(_line_branches(b)[0] for b in file.branches.values())
    branches_valid = sum(len(b) for b in file.branches.values())
    cls = ET.Element(
        "class",
        name=name.replace("/", "."),
        filename=name,
        **{
            "line-rate": _rate(lines_covered, lines_valid),
            "branch-rate": _rate(branches_covered, branches_valid),
        },
        complexity="0",
    )
    methods = ET.SubElement(cls, "methods")
    for fname, (start, hits) in sorted(file.functions.items(), key=lambda item: (item[1][0], item[0])):
        method = ET.SubElement(
            methods,
            "method",
            name=fname,
            signature="",
            **{"line-rate": "1" if hits > 0 else "0", "branch-rate": "0"},
        )
        lines = ET.SubElement(method, "lines")
        ET.SubElement(lines, "line", number=str(start), hits=str(hits), branch="false")
    lines_el = ET.SubElement(cls, "lines")
    # Branch data on a line without DA still belongs in the report.
    for number in sorted(set(file.lines) | set(file.branches)):
        attrs = {"number": str(number), "hits": str(file.lines.get(number, 0)), "branch": "false"}
        per_line = file.branches.get(number)
        if per_line:
            covered, total = _line_branches(per_line)
            attrs["branch"] = "true"
            attrs["condition-coverage"] = f"{100 * covered // total}% ({covered}/{total})"
        line_el = ET.SubElement(lines_el, "line", attrs)
        if per_line:
            conditions = ET.SubElement(line_el, "conditions")
            for index, key in enumerate(sorted(per_line)):
                ET.SubElement(
                    conditions,
                    "condition",
                    number=str(index),
                    type="jump",
                    coverage="100%" if per_line[key] > 0 else "0%",
                )
    return cls, lines_covered, lines_valid, branches_covered, branches_valid


def lcov_to_cobertura(content: str) -> str:
    """Render LCOV text as a Cobertura XML document."""
    files = parse_lcov(content)
    packages: dict[str, list[tuple[ET.Element, int, int, int, int]]] = {}
    for name in sorted(files):
        directory = name.rpartition("/")[0] or "."
        packages.setdefault(directory, []).append(_class_element(name, files[name]))

    root = ET.Element("coverage", version=COBERTURA_VERSION, timestamp="0")
    totals = [0, 0, 0, 0]
    ET.SubElement(ET.SubElement(root, "sources"), "source").text = "."
    packages_el = ET.SubElement(root, "packages")
    for directory in sorted(packages):
        entries = packages[directory]
        sums = [sum(entry[i] for entry in entries) for i in (1, 2, 3, 4)]
        totals = [a + b for a, b in zip(totals, sums, strict=True)]
        package = ET.SubElement(
            packages_el,
            "package",
            name=directory.replace("/", "."),
            **{"line-rate": _rate(sums[0], sums[1]), "branch-rate": _rate(sums[2], sums[3])},
            complexity="0",
        )
        classes = ET.SubElement(package, "classes")
        for entry in entries:
            classes.append(entry[0])
    root.set("line-rate", _rate(totals[0], totals[1]))
    root.set("branch-rate", _rate(totals[2], totals[3]))
    root.set("lines-covered", str(totals[0]))
    root.set("lines-valid", str(totals[1]))
    root.set("branches-covered", str(totals[2]))
    root.set("branches-valid", str(totals[3]))
    root.set("complexity", "0")
    ET.indent(root)
    return '<?xml version="1.0" ?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def write_cobertura(lcov: Path, output: Path) -> None:
    """Write ``output`` (parent directories are created) from the LCOV file ``lcov``."""
    output.parent.mkdir(parents=True, exist_ok=True)
    text = lcov.read_text(encoding="utf-8", errors="replace")
    output.write_text(lcov_to_cobertura(text), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Convert LCOV to Cobertura XML")
    parser.add_argument("--lcov", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.lcov.is_file():
        print(f"ERROR: LCOV file not found: {args.lcov}", file=sys.stderr)
        return 1
    write_cobertura(args.lcov, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
