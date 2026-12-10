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

The tool requirements derive from :need:`gd_req__verification_reporting`.
Tags identify the potential errors the requirements mitigate. The verification
report lists the tests that verify each requirement.

.. needtable:: Tool requirements overview
   :types: tool_req
   :columns: id;title;tags;implemented
   :style: table

Scope
-----

.. tool_req:: Transitive in-workspace sources define the scope
   :id: tool_req__coverage_scope_transitive
   :version: 1
   :implemented: YES
   :tags: scope, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   ``score_coverage_scope`` shall collect, for the listed targets and their
   transitive in-workspace dependencies reached through ``deps``,
   ``implementation_deps``, ``exported_deps``, ``components`` and
   ``implementation``, the checked-in source and header files of ``cc_library``
   and ``rust_library`` targets (``srcs``, ``hdrs``) and the ``CrateInfo``
   sources of ``rust_binary`` targets, and shall write them sorted and
   deduplicated, one canonical path per line, to the allowlist file: the
   workspace-relative path of a main-repository file, or
   ``external/<repo>/<path>`` for a header a workspace target declares from an
   external repository. For a header a workspace target exposes through
   ``strip_include_prefix`` or ``include_prefix`` it shall additionally record,
   in the path map, the generated ``<pkg>/_virtual_includes/<target>/...`` path
   the coverage mapping names together with the declared header it stands for,
   and it shall export the listed source files themselves (``source_files``
   output group) so the reporter can read them independently of the workspace
   directory.

.. tool_req:: External and generated sources are excluded from the scope
   :id: tool_req__coverage_scope_excludes
   :version: 1
   :implemented: YES
   :tags: scope
   :safety: QM
   :satisfies: gd_req__verification_reporting

   ``score_coverage_scope`` shall not list files of external targets and shall
   not list generated files, with one exception: headers a workspace target
   declares in its own ``hdrs`` from an external repository (see
   :need:`tool_req__coverage_scope_transitive`). In particular, the public
   headers a workspace target merely inherits by forwarding another target's
   ``CcInfo`` (a wrapper rule around a third-party library) shall not enter
   the scope, and a ``_virtual_includes/`` path shall be mapped only when the
   target itself generated it.

.. tool_req:: gcno notes files accompany the scope
   :id: tool_req__coverage_scope_gcno
   :version: 1
   :implemented: YES
   :tags: scope, gcov, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   ``score_coverage_scope`` shall list, in ``<name>_gcno.txt`` and the
   ``gcno`` / ``gcno_files`` output groups, the ``.gcno`` notes files the
   compiler wrote for the translation units of in-workspace targets (taken
   from ``InstrumentedFilesInfo``, restricted to files the target owns), so
   that the gcov backend can produce the zero-coverage baseline of every
   in-scope translation unit. Under a toolchain that emits no ``.gcno`` the
   manifest shall be present and empty.

.. tool_req:: Baseline objects accompany the scope
   :id: tool_req__coverage_scope_baseline_objects
   :version: 1
   :implemented: YES
   :tags: scope, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   ``score_coverage_scope`` shall list the static archives of in-workspace
   ``cc_library`` and ``rust_library`` targets and the coverage-built executable
   of ``rust_binary`` targets in the objects file, so the reporter can produce
   zero-coverage baselines for files no test links against.

Collection
----------

.. tool_req:: Per-test profiles are merged with llvm-profdata
   :id: tool_req__coverage_merge_profraw
   :version: 1
   :implemented: YES
   :tags: collection, ERR-02
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   For each test, the merger shall merge all ``*.profraw`` files of the test into
   one ``profdata`` file with ``llvm-profdata merge --sparse``, record the real
   paths of the instrumented objects of the test in ``meta/meta.json``, and
   package both into the test's coverage output. Object files come from the
   ``objects_list.txt`` entries of the coverage manifest (C++) or from ELF
   binaries listed in the manifest (Rust); entries under ``external/`` are
   skipped.

.. tool_req:: A test without instrumentation produces no coverage output
   :id: tool_req__coverage_merge_no_data
   :version: 1
   :implemented: YES
   :tags: collection
   :safety: QM
   :satisfies: gd_req__verification_reporting

   When a test has no instrumented objects or no ``profraw`` files, the merger
   shall exit 0 without writing an output file and shall say so on stderr, so
   non-instrumented tests (for example Python tests) do not fail the run.

.. tool_req:: A missing or failing llvm-profdata fails the test's collection
   :id: tool_req__coverage_merge_tool_error
   :version: 1
   :implemented: YES
   :tags: collection, ERR-02
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   When ``llvm-profdata`` cannot be located through ``LLVM_PROFDATA`` or
   ``RUST_LLVM_PROFDATA``, or exits non-zero, the merger shall exit 1 without
   writing an output file.

Report
------

.. tool_req:: One merged profile for all tests
   :id: tool_req__coverage_report_merged_profile
   :version: 2
   :implemented: YES
   :tags: report, ERR-02
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The reporter shall extract the ``profdata`` and object lists of all valid
   per-test outputs, skip invalid or empty ones with a warning, merge the
   profiles into one, and produce the HTML, LCOV and text reports from that
   merged profile and the union of the instrumented objects.

   For a mixed C++ and Rust scope, a single ``bazel coverage`` run with the LLVM
   backend shall produce one report with line and branch coverage for both languages.

.. tool_req:: The report is restricted to the scope allowlist
   :id: tool_req__coverage_report_allowlist
   :version: 1
   :implemented: YES
   :tags: report
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The reporter shall exclude every file with coverage data that is not in the
   allowlist from all three report formats, matching each excluded compiled
   file exactly (an excluded ``foo/bar.h`` shall not suppress an in-scope
   ``src/foo/bar.h``). An empty allowlist shall be an error (exit non-zero),
   not an empty report.

.. tool_req:: Untested in-scope files appear at exact 0 %
   :id: tool_req__coverage_report_baseline_zero
   :version: 1
   :implemented: YES
   :tags: report, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   For every allowlisted file that appears in the baseline objects but in no
   test binary, the reporter shall run ``llvm-cov`` with ``--empty-profile`` over
   the baseline objects and shall include the file in the HTML and LCOV output
   with all instrumented lines and branches at zero hits, so that the LCOV
   record shows ``LH:0``.

.. tool_req:: In-scope files without any coverage data are listed
   :id: tool_req__coverage_report_unmapped
   :version: 1
   :implemented: YES
   :tags: report, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   An allowlisted file for which neither a test binary nor a baseline object
   carries a coverage mapping (no translation unit includes it, or it holds
   only template code that is never instantiated) cannot be rendered by
   ``llvm-cov``, not even at 0 %. The reporter shall write every such file to
   ``text_report/unmapped_files.txt`` (always present, empty when there are
   none) as ``<category>\t<path>``, sorted, with one of three categories:
   ``declaration-only`` for a header whose same-named source file (same path
   without extension) has coverage data, ``compiled-without-code`` for a
   source whose object is a member of a baseline archive (it was compiled and
   holds no code of its own), and ``no-data`` for everything else. The reporter shall emit a warning naming the ``no-data``
   files; ``generate_coverage_html`` shall print them, copy the list into the
   archive as ``unmapped_files.txt`` and show the ``no-data`` count in the job
   summary table with one collapsible section per category. None of the
   categories contributes to any total.

.. tool_req:: Baseline archives are reduced to members with a coverage mapping
   :id: tool_req__coverage_report_rlib_expansion
   :version: 2
   :implemented: YES
   :tags: report, ERR-07
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   ``llvm-cov`` rejects an archive as a whole as soon as one member has no
   ``__llvm_covmap`` section: the ``lib.rmeta`` member of a Rust rlib, or the
   object of a translation unit without code (the placeholder source of a
   header-only library). Before passing baseline archives to ``llvm-cov``, the
   reporter shall inspect every member's ELF section table and replace such
   an archive by its members that carry a mapping, so that no library loses
   its zero-coverage baseline because of one member. The object members of
   the archives identify the sources that were compiled
   (:need:`tool_req__coverage_report_unmapped`).

.. tool_req:: A missing baseline object is an error
   :id: tool_req__coverage_report_missing_baseline
   :version: 1
   :implemented: YES
   :tags: report, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   When an entry of the baseline objects manifest cannot be resolved to an
   existing file, the reporter shall exit non-zero instead of silently dropping
   the object.

.. tool_req:: Report paths are workspace-relative
   :id: tool_req__coverage_report_relative_paths
   :version: 1
   :implemented: YES
   :tags: report, ERR-06
   :safety: QM
   :satisfies: gd_req__verification_reporting

   The reporter shall name every file by its canonical path in all three
   report formats: LCOV ``SF:`` records, the text summary, HTML page titles,
   the HTML page location below ``coverage/`` and the index links. The
   canonical path is the allowlist path; for a header compiled through a
   ``_virtual_includes/`` tree it is the declared header from the scope's
   path map, or, for the tree of a target outside the scope (a test-only twin
   of a library exposing the same headers), the single allowlisted file whose
   path ends with the header's path below the tree; a tail matching several
   allowlisted files shall stay unresolved and be reported. No absolute directory of the producing machine, no
   ``/proc/self/cwd/`` prefix and no configuration-specific
   ``bazel-out/<config>/bin/`` prefix shall remain, so that the archived report
   is portable and file identity depends neither on the machine nor on the
   build configuration. The reporter shall read the sources it renders from
   the scope's exported files, so that every index link points at a generated
   page; a file compiled under several paths (a declared header covered by a
   test binary and again by the baseline archive, or under two include paths)
   shall appear once.

.. tool_req:: Report contents
   :id: tool_req__coverage_report_outputs
   :version: 1
   :implemented: YES
   :tags: report
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The reporter's output shall be a zip containing ``html_report/`` (llvm-cov
   HTML with branch counts), ``lcov_report/lcov.dat`` (LCOV with line and
   branch records) and ``text_report/summary.txt`` (llvm-cov text summary), with
   ``llvm-cov`` warnings kept out of the LCOV data. When no valid per-test
   output exists, the output shall be an empty zip. The gcov backend shall
   produce the same layout (see :need:`tool_req__coverage_gcov_html`).

.. tool_req:: Backend selection
   :id: tool_req__coverage_backend_select
   :version: 1
   :implemented: YES
   :tags: report, gcov, ERR-08
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   ``score_coverage_reporter`` shall accept ``backend = "llvm"`` (default,
   requires ``llvm_cov`` and ``llvm_profdata``) or ``backend = "gcov"``
   (requires ``gcov``, the binary of the compiler that produced the counters)
   and shall fail at analysis time when the tools of the selected backend are
   missing, so that a coverage configuration can never silently run without a
   matching reporter.

.. tool_req:: gcov backend merges per-test LCOV records by summation
   :id: tool_req__coverage_gcov_merge
   :version: 1
   :implemented: YES
   :tags: report, gcov, ERR-02
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The gcov reporter shall read every per-test LCOV file Bazel's collector
   lists (ignoring ``baseline_coverage.dat``), shall normalise ``SF:`` paths
   as the LLVM reporter does (workspace root, ``/proc/self/cwd/``,
   configuration prefix, path map, virtual-include trees of targets outside
   the scope), and shall merge records of the same file by adding line,
   branch and function execution counts across tests; a branch recorded as
   never reached (``-``) in every test shall stay so. The scope allowlist
   shall be applied through the same selection as the LLVM backend.

.. tool_req:: gcov backend baseline from gcno notes
   :id: tool_req__coverage_gcov_baseline
   :version: 1
   :implemented: YES
   :tags: report, gcov, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   For every allowlisted file that has no per-test data, the gcov reporter
   shall run ``gcov --json-format --stdout --branch-probabilities`` over the
   ``.gcno`` files of the scope and include the file with every reported line,
   branch and function at zero, so that the LCOV record shows ``LH:0``.
   Baseline data shall never be added to a file that has test data. A
   ``.gcno`` listed in the manifest but missing shall be an error; a ``gcov``
   failure on one notes file shall be reported and shall not abort the run.
   A source whose ``.gcno`` exists but that yields no lines shall be
   categorised as compiled without code, and allowlisted Rust sources shall
   be categorised as not instrumentable
   (:need:`tool_req__coverage_report_unmapped`).

.. tool_req:: gcov backend excludes exception edges from branch coverage
   :id: tool_req__coverage_gcov_throw_branches
   :version: 1
   :implemented: YES
   :tags: report, gcov
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   When ``--exclude-throw-branches`` is given (``exclude_throw_branches`` on
   ``score_coverage_reporter``), the gcov reporter shall remove from the
   merged data every branch that gcov marks ``throw`` in the ``.gcno``
   baseline of the line (the exception edge GCC adds to a call that may
   throw), identified by the same per-line branch index as Bazel's collector
   writes to ``BRDA``, and shall recompute ``BRF`` and ``BRH`` from the
   remaining branches. A line with an exception edge shall be left unchanged
   when two translation units of the scope mark the same branch index
   differently, or when the merged data holds a branch index of the line that
   no translation unit of the scope reports. The number of removed branches,
   unreached ones included, and of lines with an exception edge left
   unchanged shall be logged. ``exclude_throw_branches`` shall be rejected for
   the LLVM backend. Without the option the exception edges shall be reported
   as branches.

.. tool_req:: gcov backend HTML and summary through gcovr
   :id: tool_req__coverage_gcov_html
   :version: 1
   :implemented: YES
   :tags: report, gcov
   :safety: QM
   :satisfies: gd_req__verification_reporting

   The gcov reporter shall render ``html_report/`` with gcovr from the merged
   data (``index.html`` plus one page per file with branch information, the
   sources staged under their canonical paths) and ``text_report/summary.txt``
   from the same data, and shall write ``lcov_report/lcov.dat`` and
   ``text_report/unmapped_files.txt`` in the same format as the LLVM backend,
   so that ``generate_coverage_html``, the justification layer and the archive
   need no backend-specific handling.

Justifications
--------------

.. tool_req:: Justification YAML is validated
   :id: tool_req__coverage_just_yaml
   :version: 1
   :implemented: YES
   :tags: justification, ERR-04
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The justification processor shall reject, with exit 1 and a message per
   finding, a YAML that is not a mapping with an integer ``version`` and a
   ``justifications`` list, or that contains an entry without a kebab-case
   string ``id``, a known ``category``, a non-empty list of known ``platforms``
   or a non-blank ``reason``, or with malformed ``locations``. Duplicate ids
   shall be rejected.

.. tool_req:: In-code markers
   :id: tool_req__coverage_just_markers
   :version: 1
   :implemented: YES
   :tags: justification, ERR-04
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The justification processor shall resolve ``COV_JUSTIFIED <id>`` to the
   marker's line and ``COV_JUSTIFIED_START <id>`` / ``COV_JUSTIFIED_STOP`` to the
   lines strictly between the markers, in checked-in sources with the
   configured extensions, skipping Bazel output directories, and shall combine
   them with the explicit ``locations`` of the YAML into a manifest keyed by
   workspace-relative file and line.

.. tool_req:: Unknown marker ids do not justify anything
   :id: tool_req__coverage_just_unknown_id
   :version: 1
   :implemented: YES
   :tags: justification, ERR-04
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   A marker whose id is not in the (platform-filtered) YAML, a ``STOP`` without
   ``START`` and a ``START`` without ``STOP`` shall be reported as warnings and
   shall justify no line.

.. tool_req:: Platform filter
   :id: tool_req__coverage_just_platform
   :version: 1
   :implemented: YES
   :tags: justification
   :safety: QM
   :satisfies: gd_req__verification_reporting

   When a platform is given, only justifications listing that platform shall
   apply.

.. tool_req:: Justified locations exist
   :id: tool_req__coverage_just_missing_file
   :version: 1
   :implemented: YES
   :tags: justification, ERR-04
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   A YAML location whose file does not exist shall be reported as an error and
   the processor shall exit 1 after writing the manifest.

Effective coverage
------------------

.. tool_req:: Effective coverage metric
   :id: tool_req__coverage_eff_metric
   :version: 1
   :implemented: YES
   :tags: effective, ERR-05
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   Effective line coverage shall be ``(covered + justified) / total`` and
   effective branch coverage ``(covered + justified branches) / total branches``,
   with the totals taken from the report's own totals (llvm-cov index page, or
   the LCOV for gcovr reports), both floored to two decimals, never rounded up.
   Raw figures shall be reported alongside.

.. tool_req:: Stale justifications are reported and not counted
   :id: tool_req__coverage_eff_stale
   :version: 1
   :implemented: YES
   :tags: effective, ERR-04
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   A justified line that is covered in any instantiation and has no uncovered
   branch shall be reported as stale and shall not increase the effective
   coverage.

.. tool_req:: Branch-only justifications
   :id: tool_req__coverage_eff_branch_only
   :version: 1
   :implemented: YES
   :tags: effective, ERR-05
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   A justified line that is covered but has a branch direction no instantiation
   covers shall count its truly uncovered directions once as justified branches
   and shall not count as a justified line.

.. tool_req:: Justifications match files at path-component boundaries
   :id: tool_req__coverage_eff_path_match
   :version: 1
   :implemented: YES
   :tags: effective, ERR-04, ERR-06
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   A justification for a file shall apply to a report page only when the page's
   source path equals the justified path or ends with it at a path-component
   boundary; ``bar.cpp`` shall not apply to ``foobar.cpp``.

.. tool_req:: Justified lines are visible in the HTML
   :id: tool_req__coverage_eff_html
   :version: 1
   :implemented: YES
   :tags: effective
   :safety: QM
   :satisfies: gd_req__verification_reporting

   Justified lines shall be restyled in the HTML report with a ``J`` marker, the
   justification id and reason as tooltip and a distinct colour, the index page
   shall show the effective figures, and stale justifications shall be listed in
   ``summary.txt``.

.. tool_req:: gcovr HTML reports are supported
   :id: tool_req__coverage_eff_gcovr
   :version: 1
   :implemented: YES
   :tags: effective
   :safety: QM
   :satisfies: gd_req__verification_reporting

   The post-processor shall detect gcovr ``--html-details`` reports and apply
   the same justification logic to them, reading totals from the LCOV file when
   given and from the summary rows of the index page otherwise.

Gate
----

.. tool_req:: Threshold from the environment
   :id: tool_req__coverage_gate_threshold
   :version: 1
   :implemented: YES
   :tags: gate, ERR-03
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The threshold shall be read from ``COVERAGE_THRESHOLD`` and default to 100 %.
   A value that is not a number in ``[0, 100]`` shall be rejected before any
   report is produced (exit 2).

.. tool_req:: Gated metric
   :id: tool_req__coverage_gate_metric
   :version: 1
   :implemented: YES
   :tags: gate, ERR-01
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   With ``--yaml`` the gate shall use the effective line coverage from the
   justification report; without it the raw line coverage summed over all
   ``LF``/``LH`` records of the LCOV data, so that baseline-only files count.
   The llvm-cov text summary, which omits baseline files, shall not be used.

.. tool_req:: Unrounded comparison
   :id: tool_req__coverage_gate_unrounded
   :version: 1
   :implemented: YES
   :tags: gate, ERR-03
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The gate shall compare the unrounded percentage with the threshold; a value
   that prints as 100.00 but is below 100 shall fail a threshold of 100.

.. tool_req:: Exit codes
   :id: tool_req__coverage_gate_exit_codes
   :version: 1
   :implemented: YES
   :tags: gate, ERR-03
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   ``generate_coverage_html`` shall exit 0 when the gate passes, 1 when it fails,
   and 2 when no verdict is possible. A tool failure shall never end in exit 0.

.. tool_req:: Broken input yields no verdict
   :id: tool_req__coverage_gate_no_verdict
   :version: 1
   :implemented: YES
   :tags: gate, ERR-03, ERR-08
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   A missing or non-zip coverage report, a report without ``html_report/``, LCOV
   data without instrumented lines, ``LH`` exceeding ``LF``, a missing
   justification YAML, a failing justification tool, or a missing
   ``summary.txt`` shall end the run with exit 2.

Summary and archive
-------------------

.. tool_req:: Summary is written before the verdict
   :id: tool_req__coverage_summary_first
   :version: 1
   :implemented: YES
   :tags: summary
   :safety: QM
   :satisfies: gd_req__verification_reporting

   The markdown summary (``--summary-md``, or appended to ``GITHUB_STEP_SUMMARY``
   when the flag is absent) shall be written before the gate decides, so a
   failing gate still leaves the summary; the explicit flag shall take
   precedence over the environment variable.

.. tool_req:: Artifacts tree
   :id: tool_req__coverage_artifacts
   :version: 1
   :implemented: YES
   :tags: archive, ERR-09
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting, gd_req__verification_report_archiving

   With ``--archive-dir`` the tool shall assemble the HTML report, the LCOV data
   as ``coverage_report.dat``, the justification report directory and the
   ``test.xml`` files of the selected ``bazel-testlogs`` subtree with their
   paths preserved, also when the gate fails; a missing test-logs directory
   shall be an error.

.. tool_req:: Instrumentation filter hint
   :id: tool_req__coverage_instrumentation_hint
   :version: 1
   :implemented: YES
   :tags: report, ERR-13
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   When an in-scope file has no test data, no file of its directory has test
   data, and a ``test`` or ``tests`` subdirectory of that directory has, both
   reporters shall warn that Bazel's default ``--instrumentation_filter``
   probably excluded the file and shall name the flag to set. The warning
   shall list the files and shall not change the report.

.. tool_req:: Scope evaluated for the run's platform
   :id: tool_req__coverage_scope_platform
   :version: 1
   :implemented: YES
   :tags: scope, ERR-14
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   ``score_coverage_scope`` shall accept a ``platform`` label and shall
   evaluate its dependency traversal, baseline objects and gcno notes for
   that platform (``--platforms``) although Bazel analyses the scope in the
   exec configuration: a source selected by a ``select()`` on that platform
   shall be in the allowlist and the host's alternative shall not. Without
   ``platform`` the scope shall be evaluated for the platform of the exec
   configuration.

Validation
----------

.. tool_req:: Ground-truth validation
   :id: tool_req__coverage_validation_ground_truth
   :version: 1
   :implemented: YES
   :tags: validation, ERR-02, ERR-07
   :safety: ASIL_B
   :satisfies: gd_req__verification_reporting

   The pipeline shall be validated end to end against a fixture workspace with
   C++ and Rust units whose line and branch counts are derived by hand: the
   produced LCOV shall match the expected records exactly (``DA``, ``BRDA``,
   ``LF``, ``LH``, ``BRF``, ``BRH`` per file), including exact-0 % records for an
   untested C++ library and an untested Rust binary. The fixture shall contain
   a library in a package without tests that is exercised from a ``test``
   subpackage, measured on both backends with the explicit instrumentation
   filter, and the gcov run shall be repeated with Bazel's guessed filter to
   show the warning of :need:`tool_req__coverage_instrumentation_hint`. The
   fixture shall contain a library whose source is selected on the platform,
   measured as the host variant by the LLVM run and as the target variant by
   the gcov run, which targets a platform distinct from the host.
