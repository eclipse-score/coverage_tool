..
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

Tool requirements
=================

The tool requirements derive from :need:`gd_req__verification_reporting`. Each
one states what the use cases of the
:doc:`Tool Verification Report <../verification/tool_verification_report_draft>`
rely on, independent of how the tool achieves it. They apply to every
supported backend: LLVM for C++ and Rust, gcov for C++. The
:doc:`architecture <../architecture/index>` describes the implementation, the
:doc:`user manual <../manual/user_manual>` the interface.

.. needtable:: Tool requirements overview
   :types: tool_req
   :columns: id;title;implemented
   :style: table

Known deviations
----------------

A requirement is marked ``PARTIAL`` or ``NO`` when the implementation
violates it in the cases below. For the cases they list, the
:doc:`known problems <../manual/known_problems>` describe detection and
workaround.

.. list-table::
   :header-rows: 1
   :widths: 25 55 20

   * - Requirement
     - Deviation
     - Tracking
   * - :need:`tool_req__coverage_completeness`
     - LLVM reports the test driver of a scope root although it is outside
       the scope. A file whose data was lost can be listed in a harmless
       category of the list of files without coverage data. A header whose
       include path matches several files in scope is left out.
     - `#70 <https://github.com/eclipse-score/coverage_tool/issues/70>`_,
       `#100 <https://github.com/eclipse-score/coverage_tool/issues/100>`_
   * - :need:`tool_req__coverage_hit_counts`
     - LLVM counts a call after a throwing call as executed. Of a header
       compiled under two paths only one variant is kept; hits recorded
       through the other are lost.
     - strict expected failure in ``cpp_semantics_test``; known problem
   * - :need:`tool_req__coverage_justifications`
     - A rejected nested marker region closes the enclosing region. The gcov
       backend counts justified branch directions per line, not per
       direction. A justification also applies to a file whose path ends with
       the justified path, or the reverse.
     - `#113 <https://github.com/eclipse-score/coverage_tool/issues/113>`_,
       `#96 <https://github.com/eclipse-score/coverage_tool/issues/96>`_,
       `#97 <https://github.com/eclipse-score/coverage_tool/issues/97>`_
   * - :need:`tool_req__coverage_totals`
     - Effective totals can omit untested files or read function totals as
       line totals. Rounding down can lose one hundredth. The LLVM HTML
       report and the markdown summary round to the nearest hundredth. The
       raw totals sum llvm-cov's ``LF``/``LH`` records, which can disagree
       with the file's line records.
     - `#14 <https://github.com/eclipse-score/coverage_tool/issues/14>`_,
       `#95 <https://github.com/eclipse-score/coverage_tool/issues/95>`_,
       `#98 <https://github.com/eclipse-score/coverage_tool/issues/98>`_,
       `#112 <https://github.com/eclipse-score/coverage_tool/issues/112>`_
   * - :need:`tool_req__coverage_no_verdict`
     - Missing or unparseable effective totals, malformed justification YAML
       and a boolean line selector do not reliably end without a verdict. A
       failing ``gcov`` call only drops the file with a warning; LLVM skips
       an invalid per-test report. The raw path does not check the LCOV
       totals against the line records; the effective path does not require
       the LCOV data.
     - `#15 <https://github.com/eclipse-score/coverage_tool/issues/15>`_,
       `#16 <https://github.com/eclipse-score/coverage_tool/issues/16>`_,
       `#99 <https://github.com/eclipse-score/coverage_tool/issues/99>`_,
       `#100 <https://github.com/eclipse-score/coverage_tool/issues/100>`_,
       `#112 <https://github.com/eclipse-score/coverage_tool/issues/112>`_
   * - :need:`tool_req__coverage_archive`
     - The archive takes every ``test.xml`` below the test-logs directory,
       including results of earlier runs that Bazel kept. A test-logs
       directory without any ``test.xml`` is accepted. The list of files
       without coverage data can be missing, and with justifications the
       LCOV data as well.
     - `#111 <https://github.com/eclipse-score/coverage_tool/issues/111>`_,
       `#112 <https://github.com/eclipse-score/coverage_tool/issues/112>`_
   * - :need:`tool_req__coverage_gate`
     - The effective gate compares a percentage floored to two decimals.
       Coverage and threshold are compared as binary floating-point numbers.
     - `#17 <https://github.com/eclipse-score/coverage_tool/issues/17>`_,
       `#108 <https://github.com/eclipse-score/coverage_tool/issues/108>`_
   * - :need:`tool_req__coverage_reports`
     - The gcov HTML report does not mark justified branch directions. A
       source that cannot be staged gets no HTML page.
     - `#101 <https://github.com/eclipse-score/coverage_tool/issues/101>`_; known problem
   * - :need:`tool_req__coverage_warnings`
     - A justification that names a line without coverage data is ignored
       without a warning.
     - `#114 <https://github.com/eclipse-score/coverage_tool/issues/114>`_

.. tool_req:: Coverage scope
   :id: tool_req__coverage_scope
   :version: 1
   :implemented: YES
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The coverage scope shall consist of exactly the checked-in source files
   that the declared targets and their transitive workspace dependencies
   list, including files they list from another repository, following the
   dependency and source attributes the user manual names, as built for the
   platform declared for the scope, or for the host platform if the scope
   declares none.

.. tool_req:: Complete coverage data
   :id: tool_req__coverage_completeness
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   Every file in scope for which the build produced instrumented code shall
   appear in the coverage data once, under its workspace-relative path
   (``external/<repo>/<path>`` for a file from another repository), with
   all its instrumented lines and branch directions, also when no test
   executed it. Every other file in scope shall appear in the list of files
   without coverage data, classified as holding no code only where the build
   shows that it holds none. A file outside the scope shall appear in
   neither.

.. tool_req:: Hit counts
   :id: tool_req__coverage_hit_counts
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The coverage data shall show a positive hit count for a line or branch
   direction if and only if a test of the run executed it.

.. tool_req:: Justifications
   :id: tool_req__coverage_justifications
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   An unexecuted line or branch direction shall count as justified if and only
   if a justification that is valid for the platform of the run names it or
   encloses it with markers. An executed line or branch direction shall not
   count as justified.

.. tool_req:: Coverage totals
   :id: tool_req__coverage_totals
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The raw line and branch coverage totals shall be the share of executed
   lines and branch directions among all lines and branch directions in the
   coverage data. The effective totals shall additionally count the justified
   ones. Totals shall be stated with two decimals, rounded down.

.. tool_req:: No verdict without a valid run
   :id: tool_req__coverage_no_verdict
   :version: 1
   :implemented: NO
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The tool shall reach a verdict only when every step of the run succeeded
   and every input is valid. It shall end without a verdict when coverage
   data is missing or inconsistent, a tool of the selected backend is missing
   or fails, or the justification file is invalid or a justification for the
   platform of the run names a file that does not exist. A failing collection
   or report step shall fail the Bazel invocation; the gate command shall
   exit with status 2.

.. tool_req:: Archive
   :id: tool_req__coverage_archive
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting, gd_req__verification_report_archiving

   On request the tool shall archive the HTML report, the coverage data, the
   list of files without coverage data, the test results and, where
   justifications are used, the justification report. The archive shall
   contain these artifacts from the current run only, also when the gate
   fails.

.. tool_req:: Coverage gate
   :id: tool_req__coverage_gate
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   In a run that reaches a verdict, the tool shall pass the gate if and only
   if the unrounded line coverage is at or above the configured threshold,
   which defaults to 100 %. It shall use effective line coverage when
   justifications are supplied and raw line coverage otherwise. It shall exit
   with status 0 when the gate passes and 1 when it fails.

.. tool_req:: Reports
   :id: tool_req__coverage_reports
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The tool shall provide the coverage data in LCOV format and an HTML report
   that shows, for every line and branch direction in the coverage data,
   whether it is executed, unexecuted or justified, together with the raw and
   effective totals.

.. tool_req:: Warnings
   :id: tool_req__coverage_warnings
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The tool shall warn when a justification applies to no unexecuted
   location, when a marker has no matching justification, and when the
   instrumentation filter is likely to exclude a file in scope.
