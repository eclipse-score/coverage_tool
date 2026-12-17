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
"""LCOV records of a source file: the model, the parser and the renderer.

Shared by the gcov reporter, which sums the per-test LCOV files and writes
``lcov_report/lcov.dat``, and by the Cobertura conversion, which reads the
``lcov.dat`` of either reporter. Stdlib only, so that a module using it needs
neither gcovr nor runfiles.

The parser reads the line, branch and function records (``DA``, ``BRDA``,
``FN``, ``FNDA``). It does not read the totals an LCOV file declares
(``LF``/``LH``, ``BRF``/``BRH``, ``FNF``/``FNH``); the renderer derives them
from the records.
"""

from dataclasses import dataclass, field


@dataclass
class FileRecord:
    """Coverage of one source file: line hits, branch hits and functions."""

    lines: dict[int, int] = field(default_factory=dict)
    """line number -> execution count."""
    branches: dict[tuple[int, str, str], int | None] = field(default_factory=dict)
    """(line, block, branch) -> taken count, or None when the block was never reached ('-')."""
    functions: dict[str, tuple[int, int]] = field(default_factory=dict)
    """function name -> (start line, execution count)."""
    layouts: dict[int, set[tuple[bool, ...]]] = field(default_factory=dict)
    """Not LCOV data: line -> the branch layouts gcov reported for it (one ``throw`` flag per
    branch, in branch order), one layout per translation unit that compiled the line. The gcov
    reporter fills it for its baseline records only; ``parse_lcov`` leaves it empty and
    ``render_lcov`` does not write it, because LCOV carries no such mark."""

    def add(self, other: "FileRecord") -> None:
        """Accumulate another record of the same file (another test's run): counts add up."""
        for line, count in other.lines.items():
            self.lines[line] = self.lines.get(line, 0) + count
        for key, count in other.branches.items():
            current = self.branches.get(key)
            if count is None:
                self.branches.setdefault(key, None)
            else:
                self.branches[key] = (current or 0) + count
        for name, (line, count) in other.functions.items():
            _, current = self.functions.get(name, (line, 0))
            self.functions[name] = (line, current + count)
        for line, layouts in other.layouts.items():
            self.layouts.setdefault(line, set()).update(layouts)

    def zeroed(self) -> "FileRecord":
        """The same structure with every count at zero (a baseline entry)."""
        return FileRecord(
            lines=dict.fromkeys(self.lines, 0),
            branches={key: (None if count is None else 0) for key, count in self.branches.items()},
            functions={name: (line, 0) for name, (line, _) in self.functions.items()},
            layouts={line: set(layouts) for line, layouts in self.layouts.items()},
        )


def parse_lcov(content: str) -> dict[str, FileRecord]:
    """Parse LCOV text into ``{SF path: FileRecord}``; records of the same file are summed.

    A record runs from ``SF`` to ``end_of_record``. Lines outside a record are
    ignored, and a record that is not closed by ``end_of_record`` is dropped.
    """
    records: dict[str, FileRecord] = {}
    current: FileRecord | None = None
    name = ""
    for line in content.splitlines():
        line = line.strip()
        if line.startswith("SF:"):
            name, current = line[3:], FileRecord()
        elif current is None:
            continue
        elif line.startswith("DA:"):
            parts = line[3:].split(",")
            current.lines[int(parts[0])] = current.lines.get(int(parts[0]), 0) + max(0, int(parts[1]))
        elif line.startswith("BRDA:"):
            ln, block, branch, taken = line[5:].split(",", 3)
            key = (int(ln), block, branch)
            count = None if taken == "-" else max(0, int(taken))
            if count is None:
                current.branches.setdefault(key, None)
            else:
                current.branches[key] = (current.branches.get(key) or 0) + count
        elif line.startswith("FN:"):
            start, fname = line[3:].split(",", 1)
            _, count = current.functions.get(fname, (0, 0))
            current.functions[fname] = (int(start), count)
        elif line.startswith("FNDA:"):
            hits, fname = line[5:].split(",", 1)
            start, count = current.functions.get(fname, (0, 0))
            current.functions[fname] = (start, count + int(hits))
        elif line == "end_of_record":
            records.setdefault(name, FileRecord()).add(current)
            current = None
    return records


def render_lcov(records: dict[str, FileRecord]) -> str:
    """LCOV text for the records, one ``SF:`` block per file in sorted order."""
    out: list[str] = []
    for name in sorted(records):
        rec = records[name]
        out.append(f"SF:{name}")
        for fname, (start, _) in sorted(rec.functions.items(), key=lambda item: (item[1][0], item[0])):
            out.append(f"FN:{start},{fname}")
        for fname, (_, count) in sorted(rec.functions.items(), key=lambda item: (item[1][0], item[0])):
            out.append(f"FNDA:{count},{fname}")
        if rec.functions:
            out.append(f"FNF:{len(rec.functions)}")
            out.append(f"FNH:{sum(1 for _, count in rec.functions.values() if count > 0)}")
        for line in sorted(rec.lines):
            out.append(f"DA:{line},{rec.lines[line]}")
        for (line, block, branch), count in sorted(
            rec.branches.items(), key=lambda item: (item[0][0], item[0][1], item[0][2])
        ):
            out.append(f"BRDA:{line},{block},{branch},{'-' if count is None else count}")
        if rec.branches:
            out.append(f"BRF:{len(rec.branches)}")
            out.append(f"BRH:{sum(1 for count in rec.branches.values() if count)}")
        out.append(f"LF:{len(rec.lines)}")
        out.append(f"LH:{sum(1 for count in rec.lines.values() if count > 0)}")
        out.append("end_of_record")
    return "".join(line + "\n" for line in out)
