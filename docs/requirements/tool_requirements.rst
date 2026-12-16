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

Each requirement states a guarantee needed by an intended use, rather than a
complete specification of the interface or the steps used to produce an
output. The verification report links test cases to the guarantees they
exercise; individual examples do not define additional requirements.

.. needtable:: Tool requirements overview
   :types: tool_req
   :columns: id;title;implemented
   :style: table

Known deviations and open questions
-----------------------------------

A requirement is marked ``PARTIAL`` or ``NO`` when the implementation
violates it in the cases below. The table also includes known issues whose
relationship to a requirement is still being assessed; these are identified
as open questions. For the cases they list, the
:doc:`known problems <../manual/known_problems>` describe detection and
workaround.

.. list-table::
   :header-rows: 1
   :widths: 25 55 20

   * - Requirement
     - Deviation or open question
     - Tracking
   * - :need:`tool_req__coverage_completeness`
     - LLVM reports the test driver of a scope root although it is outside
       the scope. A file whose data was lost can be listed in a harmless
       category of the list of files without coverage data. A header whose
       include path matches several files in scope is left out. With
       ``exclude_throw_branches`` the gcov backend can drop a branch direction
       of a source-level decision in a header.
     - `#70 <https://github.com/eclipse-score/coverage_tool/issues/70>`_,
       `#100 <https://github.com/eclipse-score/coverage_tool/issues/100>`_;
       known problem
   * - :need:`tool_req__coverage_hit_counts`
     - LLVM counts a call after a throwing call as executed. Of a header
       compiled under two paths only one variant is kept; hits recorded
       through the other are lost.
     - strict expected failure in ``cpp_semantics_test``; known problem
   * - :need:`tool_req__coverage_hit_counts`
     - **Open question:** LLVM can show unexecuted template instantiations
       even when the corresponding source line was executed in another
       instantiation. Whether any line records violate the requirement's
       source-line semantics remains to be assessed.
     - `#8 <https://github.com/eclipse-score/coverage_tool/issues/8>`_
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
       line totals. Floating-point arithmetic can lower a total by one
       hundredth. The LLVM HTML report, the markdown summary, the gate's
       messages about raw coverage and the rates in the Cobertura XML can round
       totals up. The raw totals sum llvm-cov's ``LF``/``LH`` records, which can disagree
       with the file's line records. Template instantiations can therefore
       lower the line total even when the source lines were executed.
     - `#14 <https://github.com/eclipse-score/coverage_tool/issues/14>`_,
       `#95 <https://github.com/eclipse-score/coverage_tool/issues/95>`_,
       `#98 <https://github.com/eclipse-score/coverage_tool/issues/98>`_,
       `#112 <https://github.com/eclipse-score/coverage_tool/issues/112>`_,
       `#8 <https://github.com/eclipse-score/coverage_tool/issues/8>`_
   * - :need:`tool_req__coverage_completeness`,
       :need:`tool_req__coverage_totals`
     - **Open question:** gcov includes compiler-generated exception edges in
       branch coverage; with ``exclude_throw_branches`` the gcov backend
       removes them. Whether the qualification's branch metric includes these
       edges, and therefore which of the two settings deviates, is undecided.
     - `#91 <https://github.com/eclipse-score/coverage_tool/issues/91>`_
   * - :need:`tool_req__coverage_no_verdict`
     - Missing or unparseable effective totals, malformed justification YAML
       and a boolean line selector do not reliably end without a verdict. A
       failing ``gcov`` call only drops the file with a warning; LLVM skips
       an invalid per-test report. The raw path does not check the LCOV
       totals against the line records; the effective path does not require
       the LCOV data. A scope analysed for the host can be used in a run
       targeting another platform without rejecting the mismatch.
     - `#15 <https://github.com/eclipse-score/coverage_tool/issues/15>`_,
       `#16 <https://github.com/eclipse-score/coverage_tool/issues/16>`_,
       `#99 <https://github.com/eclipse-score/coverage_tool/issues/99>`_,
       `#100 <https://github.com/eclipse-score/coverage_tool/issues/100>`_,
       `#112 <https://github.com/eclipse-score/coverage_tool/issues/112>`_; known problem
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

   For the scope's platform, the coverage scope shall contain exactly the
   checked-in sources declared by the scope targets and the in-workspace
   targets transitively reached through ``deps``, ``implementation_deps``,
   ``exported_deps``, ``components`` and ``implementation``. Sources are the
   files in ``srcs`` and ``hdrs`` of targets providing C++ compilation
   information and the crate sources of ``rust_binary`` targets, including
   files these workspace targets explicitly declare from another repository.
   Generated files and files belonging only to external targets shall be
   excluded. If no platform is declared for the scope, the host platform
   shall be used.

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
   ones. A displayed total shall not exceed the corresponding unrounded
   coverage.

.. tool_req:: No verdict without a valid run
   :id: tool_req__coverage_no_verdict
   :version: 1
   :implemented: NO
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The tool shall reach a verdict only when the inputs and results needed for
   that verdict are valid and consistent and every required step succeeded.
   Coverage data needed for the verdict shall be present and consistent; the
   threshold shall be a number from 0 to 100; and applicable justifications
   shall be valid and refer to existing files. The scope shall match the run's
   target platform, and the tools producing and processing the coverage data
   shall be compatible. A violation of these conditions shall prevent a verdict.
   A failing collection or report step shall fail the Bazel invocation; the
   gate command shall exit with status 2.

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

   The tool shall provide the coverage data in LCOV format and as Cobertura
   XML, and an HTML report that shows, for every line and branch direction in
   the coverage data, whether it is executed, unexecuted or justified, together
   with the raw and effective totals.

.. tool_req:: Warnings
   :id: tool_req__coverage_warnings
   :version: 1
   :implemented: PARTIAL
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The tool shall warn when a justification applies to no unexecuted
   location, when a marker has no matching justification, and when the
   instrumentation filter is likely to exclude a file in scope.
