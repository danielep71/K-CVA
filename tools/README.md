# Repository tooling

> Prototype port (#180): sources, template and tooling are now present. Earlier
> setup-only absence statements below describe the v0.1.0 baseline. This port
> provides no numerical or Excel acceptance. See the [porting record](../docs/prototype/PORTING.md).

Run `python tools/check_repository.py` for portable repository validation.
See [CI and dependency updates](../docs/CI.md) for pinned prerequisites, coverage,
local/hosted evidence and dependency review rules. The workflow's stable check
name is Repository integrity; required-check and strict up-to-date enforcement
are configured under #12 and were demonstrated under #13.

check_issues.py audits issue metadata and configuration; test_check_issues.py
exercises that policy. Live issue auditing remains a separate read-only workflow.
check_vba_*.py and vba_lexer.py are the static VBA checks, with fixtures in
test_check_vba.py; see docs/CI.md for their rules and limits.
check_test_cases.py checks the numerical test-case files against
docs/methodology/TEST_CASES.md, with fixtures in test_check_test_cases.py;
test_vba_harness.py checks what the VBA harness source can show without Excel.
check_changelog.py checks CHANGELOG.md and VERSION against RELEASING.md, with
fixtures in test_check_changelog.py; it never tags or publishes.
check_excel_run.py checks the evidence folder of an Excel run against its
commit (INSTALLATION.md, Recording an Excel run), with fixtures in
test_check_excel_run.py; it is not a gate, since it needs a host run.
Record-KCVA-ExcelRun.ps1, started by Record-KCVA-ExcelRun.cmd, records that
run on a Windows host with Excel and ends with the same check; it cannot run
in CI.
Compare-KCVA-BACVALookups.ps1 runs CORE_BACVA.Calculate at two commits in
Excel and compares their results, errors and timing for #223
(tests/README.md, Identifier lookups); it also needs a Windows host.
Build-CVA.ps1, started by Build-CVA.cmd, builds the prototype workbook from
the components that vba-projects.json lists and records every step beside it
(docs/prototype/PORTING.md, Running and acceptance limits); it needs a
Windows host with Excel. check_build_evidence.py checks that record against
the commit without Excel, with fixtures in test_check_build_evidence.py.
Export-KCVA-VBA.ps1 and Sync-KCVA-VBA.ps1, started by their .cmd launchers,
export a workbook's VBA and report its drift from the commit, or bring a
workbook to the source of a clean checkout (docs/prototype/PORTING.md,
Synchronising VBA with a workbook); they share KCVA-Vba.psm1 and need a
Windows host with Excel. Test-KCVA-VbaSync.ps1 runs their acceptance
scenarios there. vba_sync.py holds their comparison, planning, verification
and write-back rules without Excel, with fixtures in test_vba_sync.py.
check_prototype.py (gate prototype-layout) checks the port record of the
prototype, the VBA project manifest and the paths of the Windows tooling,
with fixtures in test_check_prototype.py (docs/CI.md, Prototype layout).
check_links.py checks relative Markdown links and their anchors by GitHub's
slug rule; check_external_links.py, run weekly by the External links
workflow, reports broken http(s) links; both have fixtures in
test_check_links.py (docs/CI.md, Markdown links).
repository_settings.py compares the live repository settings with
.github/repository-settings.json (preview, --check, --apply, --report), with
offline tests in test_repository_settings.py (docs/REPOSITORY_SETTINGS.md).
check_workflows.py parses the workflows as YAML and checks their permissions,
timeouts, pins, checkout credentials and the required check
(docs/CI.md, Workflow rules), with fixtures in test_check_workflows.py.
requirements.txt locks the Python packages the checks use (PyYAML,
markdown-it-py, Ruff, mypy and their dependencies) with the hash of every wheel; pyproject.toml
configures Ruff and strict mypy (docs/CI.md, Python quality gates).
traffic_history.py merges traffic API responses into the traffic-history
branch (docs/TRAFFIC.md), with fixtures in test_traffic_history.py. Build and
evidence scripts may be added here with their own contracts. Regulatory
reference derivations belong in tests/derivations, never in repository policy
checks. Python tooling is not shipped as part of the workbook runtime; no
numerical engine is validated here.
