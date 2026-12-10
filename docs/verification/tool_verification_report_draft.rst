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

New Tool Verification Report (Draft)
====================================

This draft is being developed alongside the :doc:`existing verification report
<verification_report>`, which records the validation environment and test
evidence.

The draft uses the existing security classification provisionally. The
evaluation will confirm security relevance and record the exact tool release
or source revision.

.. doc_tool:: score_coverage (new draft)
   :id: doc_tool__score_coverage
   :version: 1
   :status: draft
   :security_affected: NO
   :realizes: wp__tool_verification_report[version==1]
   :tool_version: check bazel dependency graph for currently used tool version
   :post_template: tool_qualification_report

   S-CORE modules use ``score_coverage`` to produce line and branch coverage
   evidence for module verification reports and to enforce coverage thresholds.
   The scope covers the LLVM backend for C++ and Rust and the gcov backend for C++.

   The tool consumes the declared Bazel coverage scope, coverage data collected
   by Bazel, and optional coverage justifications and a gate threshold. It
   produces LCOV and HTML reports, raw and effective coverage summaries,
   archivable evidence, and a gate exit code.

Intended use
------------

Malfunctions are evaluated per use case (:need:`wf__tool_evaluate_tool`).

A malfunction is an erroneous output as the use case observes it, not its
cause. Causes can lie anywhere in the coverage chain, including the
compiler's instrumentation, and are named only as examples. The malfunctions
follow from asking, for every output a use case relies on:

- Can it show more than the run measured?
- Can it show less?
- Can a part of it be absent?
- Can it describe something other than the revision under verification?
- Can a failure go unreported?

Each malfunction states the erroneous output, possible causes, the effect on
the use case and, where safety is affected, whether the intended use detects
it.

A malfunction affects safety when it can hide a missing test, a failed test
or unintended functionality in code for safety-related use. Only the coverage
evidence for safety-related use can do that: by overstating coverage, by
lacking a part, or by describing another build or run. Understated coverage
costs effort; justifications it prompts go through review. The other use
cases guide development.

A faulty input is not a malfunction of the tool; accepting an input the tool
has to reject is. A run that ends without a verdict is not listed, because its
output is not used.

Detection credits only measures outside the tool; the tool's own checks are
tool requirements. Uncertain detection counts as insufficient.

.. tool_usecase:: Find gaps in test coverage
   :id: tool_usecase__score_coverage__coverage_review
   :version: 1
   :belongs_to: doc_tool__score_coverage

   Contributors use line and branch coverage to find test gaps while
   writing code. Committers use the results when reviewing changes or
   improving a module's test coverage. The results help them decide
   where to add tests or justify remaining gaps.

   Both usually inspect the HTML report, with justification
   annotations when enabled. An IDE can also import the tool's LCOV
   report and display the raw coverage data.

   .. potential_tool_malfunction:: The report hides a coverage gap
      :id: potential_tool_malfunction__coverage__hidden
      :version: 1
      :safety_affected: NO
      :violates:
         tool_req__coverage_report_outputs,
         tool_req__coverage_just_markers,
         tool_req__coverage_eff_html

      The HTML or LCOV report shows a line or branch direction as executed
      although no test executed it, or does not show it at all, or the HTML
      report marks it as justified although no justification applies.

      **Possible causes:** Counts are attributed to the wrong location, a
      justification marker takes effect on more lines than it encloses, or a
      file is absent from the report.

      **Effect:** Contributors and committers do not see the gap and add
      neither a test nor a justification. The results only guide development
      here; a gap that remains is evaluated on the archived evidence in
      :need:`tool_usecase__score_coverage__module_evidence`. Safety is not
      affected.

   .. potential_tool_malfunction:: The report shows a gap that does not exist
      :id: potential_tool_malfunction__coverage__phantom
      :version: 1
      :safety_affected: NO
      :violates:
         tool_req__coverage_report_outputs,
         tool_req__coverage_eff_html,
         tool_req__coverage_just_markers,
         tool_req__coverage_instrumentation_hint

      The HTML or LCOV report shows a line or branch direction as unexecuted
      although a test executed it, or the HTML report does not mark it as
      justified although a justification applies.

      **Possible causes:** A test's counters are lost, or the HTML report does
      not mark a justified line.

      **Effect:** Contributors look for a missing test that is not missing.
      Safety is not affected.

.. tool_usecase:: Enforce a line coverage threshold in CI
   :id: tool_usecase__score_coverage__ci_gate
   :version: 1
   :belongs_to: doc_tool__score_coverage

   The CI job sets the minimum line coverage and uses the tool's exit
   status as the result of the coverage check. The threshold applies to
   raw line coverage, or to effective line coverage when the job supplies
   justifications. The check fails if coverage is below the threshold or
   the run produces no verdict.

   For example, the `Lifecycle coverage workflow <https://github.com/eclipse-score/lifecycle/blob/7d7f67d364e5999ca8665bf35fe98098f12a0208/.github/workflows/code_coverage.yml#L49-L53>`__
   sets ``COVERAGE_THRESHOLD`` when it runs coverage in CI.

   .. potential_tool_malfunction:: The gate passes a revision below the threshold
      :id: potential_tool_malfunction__coverage__passes
      :version: 1
      :safety_affected: NO
      :violates:
         tool_req__coverage_gate_threshold,
         tool_req__coverage_gate_metric,
         tool_req__coverage_gate_unrounded,
         tool_req__coverage_gate_exit_codes,
         tool_req__coverage_gate_no_verdict

      The tool exits 0 although line coverage is below the threshold or no
      verdict was possible.

      **Possible causes:** The gate compares a rounded figure, uses another
      metric or threshold than configured, or maps a failure to exit 0.

      **Effect:** A revision with a coverage deficit is merged. Suitability
      for safety-related use is decided on the coverage evidence, not on the
      gate. Safety is not affected.

   .. potential_tool_malfunction:: The gate fails a revision that meets the threshold
      :id: potential_tool_malfunction__coverage__fails
      :version: 1
      :safety_affected: NO
      :violates:
         tool_req__coverage_gate_threshold,
         tool_req__coverage_gate_metric,
         tool_req__coverage_gate_exit_codes,
         tool_req__coverage_gate_unrounded,
         tool_req__coverage_gate_no_verdict

      The tool exits non-zero although line coverage meets the threshold.

      **Possible causes:** The gate uses another metric or threshold than
      configured, compares a figure that is rounded down, or rejects valid
      input as broken.

      **Effect:** A sufficient revision is blocked until the cause is found.
      Safety is not affected.

.. tool_usecase:: Provide structural coverage evidence for safety-related use
   :id: tool_usecase__score_coverage__module_evidence
   :version: 1
   :belongs_to: doc_tool__score_coverage

   Module verification uses line and branch coverage to find code that the
   requirements-based tests do not exercise. Remaining gaps need additional
   tests or a justification.

   ``score_coverage`` supplies the archived coverage data and, where
   applicable, the justification report. The module's reporting
   automation generates the module verification report
   (:need:`wp__verification_module_ver_report`). That report records the
   coverage for the revision under verification and cites the archived
   artifacts. The LCOV data provides the raw figures; the justification
   report provides the effective figures, with totals taken from the HTML
   report (LLVM backend) or the LCOV data (gcov backend). The inspection of
   the module verification report also reviews the in-scope files without
   coverage data. Only runs that reach a verdict provide evidence, together
   with the warnings they report. The coverage evidence helps assess whether
   the revision is suitable for safety-related use.

   Line coverage is not statement coverage: a line counts as executed
   when any code on it ran. Branch coverage shows the untaken path of a
   condition on such a line.

   .. potential_tool_malfunction:: Unexecuted code is shown as executed
      :id: potential_tool_malfunction__coverage__hits
      :version: 1
      :safety_affected: YES
      :detection_sufficient: NO
      :violates:
         tool_req__coverage_merge_profraw,
         tool_req__coverage_report_merged_profile,
         tool_req__coverage_report_relative_paths,
         tool_req__coverage_gcov_merge,
         tool_req__coverage_validation_ground_truth

      The archived coverage data shows a positive hit count for a line or
      branch direction that no test of the run executed.

      **Possible causes:** The instrumentation counts the wrong location, data
      from outside the run is merged in, or counts are attributed to another
      file.

      **Effect:** The evidence counts the location as tested. A missing test
      or unintended functionality there stays undetected.

      **Detection:** Nothing in the intended use compares a hit count with
      what the tests executed. Detection is insufficient.

   .. potential_tool_malfunction:: Unexecuted code is missing from the coverage data
      :id: potential_tool_malfunction__coverage__missing
      :version: 1
      :safety_affected: YES
      :detection_sufficient: NO
      :violates:
         tool_req__coverage_scope_transitive,
         tool_req__coverage_scope_gcno,
         tool_req__coverage_scope_baseline_objects,
         tool_req__coverage_scope_platform,
         tool_req__coverage_report_allowlist,
         tool_req__coverage_report_baseline_zero,
         tool_req__coverage_report_unmapped,
         tool_req__coverage_report_rlib_expansion,
         tool_req__coverage_report_missing_baseline,
         tool_req__coverage_report_relative_paths,
         tool_req__coverage_gcov_merge,
         tool_req__coverage_gcov_baseline,
         tool_req__coverage_gcov_throw_branches,
         tool_req__coverage_validation_ground_truth

      Unexecuted in-scope code is absent from the archived coverage data
      instead of showing zero hits. Either a whole file is absent, and the
      list of files without coverage data omits it or puts it in a harmless
      category, or lines or branch directions of a reported file are absent.

      **Possible causes:** The scope misses a dependency or a
      platform-specific source, an untested library is dropped, two files
      merge into one record, or the gcov reporter removes a branch direction
      of a source-level decision as an exception edge.

      **Effect:** The absent code shows no gap and counts in no figure. A
      missing test or unintended functionality there stays undetected.

      **Detection:** The inspection sees the files the list names. It has no
      independent inventory of the in-scope code to notice an omitted file,
      line or branch direction. Detection is insufficient.

   .. potential_tool_malfunction:: Unexecuted code is counted as justified without a justification
      :id: potential_tool_malfunction__coverage__justify
      :version: 1
      :safety_affected: YES
      :detection_sufficient: NO
      :violates:
         tool_req__coverage_just_yaml,
         tool_req__coverage_just_markers,
         tool_req__coverage_just_unknown_id,
         tool_req__coverage_just_platform,
         tool_req__coverage_eff_path_match,
         tool_req__coverage_eff_gcovr

      The justification report counts an unexecuted line or branch direction
      as justified although no reviewed justification applies to it.

      **Possible causes:** A justification takes effect on more lines, on
      another platform or in another file than it names.

      **Effect:** Effective coverage includes a location that neither a test
      nor a reviewed argument covers. A missing test or unintended
      functionality there stays undetected.

      **Detection:** Code review sees what a justification states, not where
      the tool applies it. Detection is insufficient.

   .. potential_tool_malfunction:: Coverage totals are higher than the coverage data supports
      :id: potential_tool_malfunction__coverage__figures
      :version: 1
      :safety_affected: YES
      :detection_sufficient: NO
      :violates:
         tool_req__coverage_eff_metric,
         tool_req__coverage_eff_stale,
         tool_req__coverage_eff_branch_only,
         tool_req__coverage_eff_gcovr,
         tool_req__coverage_gcov_html,
         tool_req__coverage_report_allowlist,
         tool_req__coverage_scope_excludes,
         tool_req__coverage_validation_ground_truth

      The archived reports state a raw or effective line or branch coverage
      total higher than their in-scope records support, although the
      individual records are correct.

      **Possible causes:** The total counts code outside the scope, leaves
      out files that the records show with zero hits, counts a location both
      as executed and as justified, or is rounded up.

      **Effect:** The module verification report records the total. The
      revision is assessed against the coverage target with a figure it did
      not reach, and the remaining gaps are not followed up.

      **Detection:** The inspection checks that the totals meet the targets,
      not how they were computed. Detection is insufficient.

   .. potential_tool_malfunction:: The evidence stems from another build or run
      :id: potential_tool_malfunction__coverage__origin
      :version: 1
      :safety_affected: YES
      :detection_sufficient: NO
      :violates:
         tool_req__coverage_scope_platform,
         tool_req__coverage_artifacts,
         tool_req__coverage_validation_ground_truth

      Some or all of the archived coverage data, justification report and
      test results describe a build or run other than the one under
      verification.

      **Possible causes:** Artifacts of an earlier run remain in the archive
      or replace those of the current run, the test results come from another
      test log directory, or the report covers the host's variant of a
      platform-specific source.

      **Effect:** The evidence is attributed to the revision under
      verification. Gaps and test failures specific to that revision do not
      appear.

      **Detection:** The inspection has nothing to compare the sources and
      the run behind the artifacts with the verified build. Detection is
      insufficient.

   .. potential_tool_malfunction:: An artifact is missing from the archive
      :id: potential_tool_malfunction__coverage__archive
      :version: 1
      :safety_affected: YES
      :detection_sufficient: NO
      :violates:
         tool_req__coverage_artifacts,
         tool_req__coverage_report_outputs,
         tool_req__coverage_report_unmapped

      The run reaches a verdict, but the archive lacks an artifact a complete
      archive contains: the HTML report, the LCOV data, the list of files
      without coverage data, test results or, where justifications are used,
      the justification report.

      **Possible causes:** The tool does not copy an artifact, or accepts a
      run that did not produce it.

      **Effect:** What the absent artifact would show does not reach the
      inspection, for example a failed test or a file without coverage data.

      **Detection:** The inspection works with the artifacts that are present
      and does not check the archive for completeness. Detection is
      insufficient.

   .. potential_tool_malfunction:: A run without a valid result reaches a verdict
      :id: potential_tool_malfunction__coverage__invalid
      :version: 1
      :safety_affected: YES
      :detection_sufficient: NO
      :violates:
         tool_req__coverage_gate_exit_codes,
         tool_req__coverage_gate_no_verdict,
         tool_req__coverage_backend_select,
         tool_req__coverage_merge_tool_error,
         tool_req__coverage_report_missing_baseline,
         tool_req__coverage_report_allowlist,
         tool_req__coverage_just_yaml,
         tool_req__coverage_just_missing_file

      The tool reaches a verdict, pass or fail, and archives its reports
      although a step of the run failed or the tool had to reject an input.

      **Possible causes:** The tool does not notice incomplete or
      inconsistent coverage data or an invalid justification file, ignores
      the failure of a tool in the chain, or runs a reporter that does not
      match the compiler that wrote the counters.

      **Effect:** The archive is used as evidence although its content can be
      incomplete or wrong in any of the ways the other malfunctions describe.

      **Detection:** The inspection relies on the run's verdict to tell valid
      evidence from invalid. Detection is insufficient.

   .. potential_tool_malfunction:: Coverage is reported lower than achieved
      :id: potential_tool_malfunction__coverage__under
      :version: 1
      :safety_affected: NO
      :violates:
         tool_req__coverage_eff_metric,
         tool_req__coverage_scope_excludes,
         tool_req__coverage_merge_profraw,
         tool_req__coverage_gcov_merge,
         tool_req__coverage_report_allowlist,
         tool_req__coverage_report_merged_profile,
         tool_req__coverage_instrumentation_hint,
         tool_req__coverage_just_markers,
         tool_req__coverage_just_platform,
         tool_req__coverage_eff_path_match

      The archived reports show an executed or justified location as a gap,
      or state a coverage total lower than tests and applicable
      justifications provide.

      **Possible causes:** A test's counters are lost, a justification is not
      applied, or the total counts code outside the scope.

      **Effect:** The module adds tests or justifications it does not need. A
      justification prompted this way goes through review. Safety is not
      affected.
