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

Known problems
==============

Known problems of the current release, with detection and workaround. Entries
are removed when a release fixes them; problems in the underlying LLVM tools
stay listed with their upstream references.

.. list-table::
   :header-rows: 1
   :widths: 25 35 40

   * - Problem
     - Detection
     - Workaround / status
   * - **Per-instantiation counting in llvm-cov.** Template-heavy C++ files can
       show lower line coverage than under gcov; ``LF``/``LH`` totals may
       disagree with the file's own ``DA`` rows.
     - Compare the per-file summary with the ``DA`` rows of the LCOV.
     - Upstream behaviour (llvm-project #93843, #111743, #119299). The error is
       towards **under**-reporting; numbers are reported as llvm-cov produces
       them.
   * - **Rust branch coverage needs an unstable rustc flag.**
       ``-Zcoverage-options=branch`` works on rolling (nightly-based) Ferrocene
       builds only.
     - Rust rows show ``-`` in the branch columns.
     - On a stable-channel Ferrocene drop the flag; Rust branch coverage is then
       not available.
   * - **Clang warns where GCC does not.** Repositories with
       ``treat_warnings_as_errors`` fail to compile under the coverage config.
     - ``-Werror`` failures only under ``--config=llvm_cov``.
     - Add ``--features=-treat_warnings_as_errors`` and
       ``--host_features=-treat_warnings_as_errors`` to the coverage config.
   * - **Containerised tests produce no coverage.** Instrumented binaries inside
       stock containers lack runtime dependencies and profraw files never reach
       the host.
     - Exit 127 in the test log; no profraw.
     - Exclude containerised or system tests from the coverage run; they keep
       running in the regular test jobs.
   * - **A QNX report lists Linux variants at 0 % and misses the QNX variants.**
       The scope was declared without ``platform``: Bazel analyses it in the
       exec configuration and every ``select()`` on the platform resolves for
       the host.
     - Files such as ``score/os/linux/*`` at 0 % and no ``score/os/qnx/*`` in
       the QNX report; the allowlist of the QNX run equals the Linux run's.
     - Declare a scope per platform with ``platform = <the run's
       --platforms label>`` (user manual, step 3) and point the gcov reporter
       at it.
   * - **A coverage run executes no test and writes no report.** A root of
       the scope is incompatible with the scope's platform (on QNX typically
       a Rust root: crate_universe marks crates incompatible with platforms
       outside rules_rust's triple list). The scope becomes incompatible,
       the report generator with it, and every test, which depends on the
       generator, is skipped instead of failing.
     - ``Executed 0 out of N tests: N were skipped`` under
       ``bazel coverage``; ``generate_coverage_html`` exits 2 with
       ``Coverage report not found``.
     - ``bazel build --config=<QNX config> --collect_code_coverage
       //tools/coverage:coverage_scope_qnx`` prints the dependency chain to
       the offending constraint; put that root behind a ``select()``.
   * - **QNX on-target coverage covers C++ only.** rustc emits no gcov
       counters, and the LLVM profile transport from the QEMU guest is not
       established yet (tooling issue #427, track 2).
     - Rust sources listed as ``not-instrumented`` in ``unmapped_files.txt``
       of a QNX report.
     - Measure Rust with the Linux (LLVM) run of the same tree.
   * - **gcov discards test measurements when the instrumentation filter is
       too narrow.** This affects source files and headers, including headers
       imported from another repository. Bazel's gcov collector keeps only
       measurements for files declared by targets included in
       ``--instrumentation_filter``. Adding files to the coverage scope alone
       is not enough. The tool's LLVM collector does not apply this additional
       file filter, but both backends need instrumentation enabled at compile
       time to produce measurements.
     - Tests execute code in a file, but the gcov report shows no test data
       for it, or only zero counts from the baseline.
     - Make sure ``--instrumentation_filter`` includes the package of the
       target declaring the affected files. For example, if
       ``//third_party:headers`` declares imported
       headers, a filter of ``^//score[/:]`` misses it. Use
       ``--instrumentation_filter=^//`` to include all workspace packages,
       or extend the narrower filter to include ``//third_party``.
   * - **gcov and LLVM count different lines.** gcov reports only lines the
       compiler emitted code for: unused inline functions and closing braces
       have no line, while LLVM's mapping keeps unused functions at 0 %.
     - Different totals for the same file on QNX and Linux.
     - Expected; compare the two reports per file, do not merge them.
   * - **Excluding exception edges can hide an uncovered branch in a header.**
       With ``exclude_throw_branches = True`` the gcov reporter knows only the
       branch layouts of translation units in the scope. A test can compile
       the same header line to other branches, for example by instantiating a
       template with another type. The filter can then remove a real branch
       of the test's variant as an exception edge. Line coverage is not
       affected.
     - No message. The branch is uncovered in a report generated without the
       option and missing from the one generated with it.
     - To assess the branch coverage of headers, use a report generated
       without the option.
   * - **An archive is rejected by llvm-cov** because one member has no
       coverage mapping: the ``lib.rmeta`` of a Rust rlib, or the object of an
       empty translation unit.
     - ``no coverage data found`` on an archive; untested files of that library
       missing from the report.
     - Handled since the pipeline passes only members with a mapping to
       llvm-cov; if seen, the installed version predates the fix.
   * - **A header compiled under two different paths is reported once.** When
       a translation unit includes a header through its ``_virtual_includes/``
       path and another through the declared path, the compiler produces two
       coverage entries for one file; the reporter keeps the declared-path
       variant and drops the other.
     - ``WARNING: <file> is compiled under several paths`` in the reporter log.
     - Expected; hits recorded only through the dropped variant are not
       counted. Include the header consistently.
   * - **An in-scope header is absent from the report.** A header no
       translation unit includes, or one that contains only templates that are
       never instantiated, produces no code and therefore no coverage mapping;
       ``llvm-cov`` cannot show it, not even at 0 %.
     - The file is named in the job summary under "In-scope files without
       coverage data", in ``unmapped_files.txt`` of the archive and in a
       reporter ``WARNING``. Headers whose same-named source file has data
       (declaration-only) and placeholder sources that were compiled but hold
       no code of their own are listed in the same file under their own
       category and are not findings.
     - Decide per file: write a test that instantiates it (it is shipped API),
       or remove it from the target's ``hdrs`` (it is not needed).
   * - **A header reached through several targets is compiled under several
       names.** Virtual-include trees of targets outside the scope are
       resolved to the declared header by their path tail; if two in-scope
       files share that tail the header stays unresolved.
     - ``WARNING: ... matches several in-scope files`` in the reporter log; the
       header appears as ``no-data``.
     - Rename one of the files, or declare the header only once.
   * - **A source could not be staged for llvm-cov.** The reporter reads the
       sources from the scope's exported files; a file that is neither there
       nor in the workspace directory gets no HTML page (its numbers stay in
       the index and the LCOV).
     - ``WARNING: N in-scope sources were not found`` in the reporter log, an
       index row without a link.
     - Report it; every declared source is expected to be exported.
   * - **Headers published through** ``includes`` **show 0 % or no-data.**
       The directory is passed as ``-isystem`` and clang records no coverage
       for functions defined in system headers.
     - Inline and template functions of public headers are uncovered or
       ``no-data`` although their tests ran; ``unmapped_files.txt`` lists the
       ``include/`` headers of libraries with ``includes``.
     - Add ``--copt=-mllvm --copt=-system-headers-coverage`` to the coverage
       config (user manual, :ref:`system_headers`). Before 0.4.1 the flag made
       the reporter misread llvm-cov's file names and report every in-scope
       file as untested; fixed.
   * - **Libraries tested from a** ``test`` **subpackage show 0 % or no-data.**
       Bazel guesses ``--instrumentation_filter`` from the packages of the
       test targets and strips only a trailing ``/tests``; ``score/os`` tested
       from ``score/os/test`` is outside the guess. On the gcov backend Bazel's
       collector then drops the library's counters; on both backends a library
       without an instrumented direct dep is compiled without counters.
     - Whole directories at 0 % on QNX that are covered on Linux;
       ``WARNING: N in-scope files have no test data although their directory
       is tested from a test/ or tests/ subdirectory`` in the reporter log;
       ``Using default value for --instrumentation_filter`` in the Bazel
       output.
     - Set ``--instrumentation_filter=^//<root>[/:]`` in every coverage
       config (user manual, step 4).
   * - **Effective coverage can use function totals as line totals.** When
       the LLVM report holds no branch data, the totals of the HTML index page are
       read one column off.
     - The index page shows ``- (0/0)`` as branch total, and the effective line
       coverage equals the function coverage.
     - Without justification YAML the raw gate uses LCOV and is not affected.
       Compare the effective figures with the HTML index page.
       Tracked in `issue #95 <https://github.com/eclipse-score/coverage_tool/issues/95>`_.
   * - **A rejected nested region closes the enclosing region.** A
       ``COV_JUSTIFIED_START`` with an unknown id, or an id of another platform,
       inside another region lets its ``STOP`` end the outer region.
     - Warnings ``references unknown ID`` together with ``COV_JUSTIFIED_STOP
       without matching START`` for the same file.
     - Do not nest regions; resolve unknown-id warnings before relying on the
       effective figures.
       Tracked in `issue #96 <https://github.com/eclipse-score/coverage_tool/issues/96>`_.
   * - **The gcov backend counts justified branches differently.** An executed
       justified line adds one justified branch whatever the number of unexecuted
       directions; an unexecuted justified line adds none.
     - Effective branch coverage of a gcov report is lower than the
       justifications suggest.
     - The error is towards under-reporting. Compare effective branch coverage
       between the backends with that in mind.
       Tracked in `issue #97 <https://github.com/eclipse-score/coverage_tool/issues/97>`_.
   * - **Percentages can be one hundredth too low.** Rounding down to two
       decimals works on a binary fraction.
     - For example 29 of 10,000 lines prints as 0.28 % instead of 0.29 %.
     - The error is towards under-reporting.
       Tracked in `issue #98 <https://github.com/eclipse-score/coverage_tool/issues/98>`_.
   * - **Some malformed justification locations are accepted.** A location
       without a line selector, or with only ``line_start`` or only ``line_end``,
       passes the validation and justifies nothing. A boolean is accepted
       where an integer is required; as a line selector it ends the run with
       a traceback.
     - A justification with ``locations`` does not appear among the applied
       justifications of the justification report.
     - Give ``lines``, ``line``, or both ``line_start`` and ``line_end``, with
       integer values.
       Tracked in `issue #99 <https://github.com/eclipse-score/coverage_tool/issues/99>`_.
   * - **A file that lost its coverage data can be listed in a harmless
       category.** A header is listed as ``declaration-only`` when any file with
       the same path apart from the extension has data. On the gcov backend a
       source whose ``gcov`` call failed is listed as ``compiled-without-code``.
     - A ``gcov failed`` warning in the reporter log; two headers that differ only
       in their extension.
     - Review the ``gcov failed`` warnings, and review ``declaration-only``
       entries that have no source file of the same name.
       Tracked in `issue #100 <https://github.com/eclipse-score/coverage_tool/issues/100>`_.
   * - **Effective coverage can pass despite missing untested files.** If LLVM
       cannot render HTML with the baseline archives, the reporter retries
       using only test binaries. LCOV still includes baseline-only files, but
       effective coverage uses the reduced HTML totals.
     - Untested files appear in LCOV but are missing from HTML. Even an empty
       justification YAML can change a failing raw result into a passing
       effective result.
     - Check that HTML includes the untested files listed in LCOV before
       relying on the effective gate. Without justification YAML, the raw gate
       uses LCOV and includes baseline-only files.
       Tracked in `issue #14 <https://github.com/eclipse-score/coverage_tool/issues/14>`_.
   * - **Missing effective-coverage totals can be treated as 0 %.** Missing or
       unparseable HTML totals do not reliably produce an error.
     - The command returns exit 1 instead of exit 2, or even exit 0 when the
       threshold is 0, despite having no usable effective-coverage totals.
     - Check that the HTML contains usable totals. The raw LCOV path rejects
       zero measurable lines and more executed than instrumented lines; the
       effective path checks neither.
       Tracked in `issue #15 <https://github.com/eclipse-score/coverage_tool/issues/15>`_.
   * - **Malformed YAML can bypass the error-code handling.** A syntax error
       in the justification YAML can terminate the command before it reports
       the expected error status.
     - A traceback and exit 1 instead of exit 2.
     - Correct the YAML syntax; treat the traceback as a processing error,
       rather than a failed coverage threshold.
       Tracked in `issue #16 <https://github.com/eclipse-score/coverage_tool/issues/16>`_.
   * - **The effective gate uses a floored percentage.** It reads the value
       from ``report.json``, already floored to two decimal places. The raw
       gate compares without display rounding.
     - For example, effective coverage of 99.999 % becomes 99.99 % and fails
       a threshold of 99.995 %.
     - Account for the two-decimal precision when interpreting failures close
       to the threshold. Both paths are intended to compare unrounded values.
       Tracked in `issue #17 <https://github.com/eclipse-score/coverage_tool/issues/17>`_.
