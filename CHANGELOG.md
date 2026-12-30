# Changelog

All notable changes to K-CVA are recorded here, from the user's point of
view. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). It is not a commit
log or a substitute for release evidence. **No version has been released**:
everything below is under `[Unreleased]`.

## Maintenance policy

- Add a material change under `[Unreleased]` in the same pull request as the
  change it describes. A change with nothing for a user to notice (a typo, a
  refactor with no effect) needs no entry.
- Describe the observable result: what exists, what a user or contributor
  can now do, what changed in a contract, and what to do about it.
- Link the issue or pull request that holds the detail.
- Record only evidence that was produced. A static check is not an Excel run:
  say what was and was not run in Excel.
- Until a version is released, edit an existing entry rather than adding one
  that describes a change to an unreleased state: an entry describes what the
  release contains.
- Entries move into a dated section only when a release is prepared
  ([RELEASING.md](RELEASING.md)). A published section is not rewritten; a
  demonstrable error is corrected with a note.

<a id="date-and-version-rules"></a>

### Date and version rules

`python tools/check_repository.py` (gate `changelog`) checks the headings,
dates, order, link references and `VERSION`. What a version number means
(`0.y.z`, patch, minor, major) is checked in review.

| Rule | Standard |
| --- | --- |
| Version | `MAJOR.MINOR.PATCH`, without a leading `v` in headings |
| Release heading | `## [X.Y.Z] - YYYY-MM-DD`, a real calendar date |
| Ordering | `[Unreleased]` first; releases newest to oldest, by version and date |
| Link references | `[Unreleased]` and every release; a release's points to `.../releases/tag/vX.Y.Z` |
| `0.y.z` | Initial development: no compatibility is promised between versions |
| Patch, minor, major | From `1.0.0`: a compatible correction, a compatible capability, an incompatible change to the public contract |

| Category | Use for |
| --- | --- |
| **Added** | New capabilities, files, checks or tests |
| **Changed** | Changes to existing behaviour, contracts, tooling or documentation |
| **Fixed** | Corrected defects |
| **Security** | Safely disclosed security corrections |
| **Validation** | Evidence actually produced |
| **Known limitations** | Deliberate, unresolved boundaries |

Use only the categories an entry needs.

<a id="unreleased"></a>

## [Unreleased]

### Added

- Port the original prototype into core, facade, workbook, tooling and test
  locations, retaining its ZIP, hashes and mechanical-change mapping; inventory
  three prototype facade functions and allow only the named source template.
  No formulas changed and no numerical or Excel acceptance is claimed
  ([#180](https://github.com/danielep71/K-CVA/issues/180)).

- The `prototype-layout` gate checks the port record against the original
  archive, keeps the intake records and the prototype fixtures byte for byte
  (now labelled unvalidated in their folders), checks that
  `tools/vba-projects.json` lists every source component, the approved
  template and public button macros, and that the Windows launchers and
  tool paths exist. The integrity report states that Excel was not run; no
  gate builds a workbook or runs VBA (#183).

- INSTALLATION.md gains an operator's guide to building and synchronising
  the workbook: prerequisites, source authority, how to tell a stale
  workbook from one edited in Excel, safe updates and rollback. The
  [v0.2.0 closeout record](docs/evidence/v0.2.0-closeout.md) indexes the
  evidence of the port and its tooling, their limits and the deferred
  numerical and regulatory requirements. README and the directory guides
  describe the unvalidated prototype instead of the setup-only baseline
  (#184).

- Retain the setup verification record and complete authenticated settings
  check (#20), with candidate-bound static checks, issue/evidence reconciliation
  and explicit host/platform limits. Record the accepted infrastructure
  candidate and final-main verification without publishing a release.

- The workbook has a layout contract, [`docs/workbook/`](docs/workbook/README.md):
  the target sheets in order, Cover and Home through README and Lists, with
  their sections, roles and tab colours, and the sheets K-CVA leaves out and
  why; the font, alignment, date format, gridlines, zoom, frame, title block,
  header rows, input ranges and their capacity, the cells each sheet leaves
  unlocked, and the rule that the calculation modules reach no worksheet. The
  `workbook-layout` gate checks the template against it without Excel. Where
  the template does not meet it yet, the contract lists each departure with
  the v0.3.0 issue that removes it, so the gate passes now and fails once a
  departure is gone and still listed. The template is unchanged (#246).

- The workbook opens on a Cover: name, version line (`UNRELEASED` until a
  version is prepared, which the `workbook-layout` gate enforces against
  `VERSION`), the reporting date, currency, last run and own funds
  requirement read live from Params and Results, links to Home and README,
  and an Entity and a Classification cell left unlocked. A notice on the
  Cover says that macros are disabled; the workbook hides it while macros run
  and shows it again in every saved file. Home follows: what K-CVA calculates
  and leaves out, the steps of a run, a link to every sheet with its role, and
  the four buttons, which move there from README. README becomes the
  reference sheet at the end: how to use, input conventions, methodology,
  worksheet functions, scope and limitations, code and a reference card. The
  sheets follow the order of the layout contract, with the tab colour of each
  role; Cover and Home are protected without a password. The other sheets
  are unchanged, and so are the formulas and results (#247).

The 0.1.0 *Repo setup* baseline contained no CVA calculation, public API or
workbook. The #180 entry adds the unvalidated prototype port for v0.2.0.

### Changed

- The workbook template no longer calls the prototype's expected values
  independent: `TestCatalogue!C3` and the README sheet describe them as
  `illustrative`, the class the
  [test-case contract](docs/methodology/TEST_CASES.md#reference-classes)
  gives a value computed by the prototype's own script, and the prototype
  methodology note, the repository structure and the test guide say the same.
  Expected values, fixtures and the reference script are unchanged (#279).

- The workbook accepts a calculation date of 2025-01-01 or later instead of
  refusing every date after 2026-12-31: the registered CRR has no end date
  in the [version applicability](docs/methodology/README.md#version-applicability)
  table. A date before 2025-01-01 is still refused with `vbObjectError + 2049`,
  with a message that cites the table; `Params!F7` states the same rule. The
  build checks the rule in Excel in a new `date-window` step, and its record
  moves to schema `k-cva-build/2`; `check_build_evidence.py` still accepts
  records of schema 1 for the commits that wrote them. No formula or result
  changes (#277).

- *Pull request milestones* runs on `pull_request` instead of
  `pull_request_target`, which GitHub blocks by default on public
  repositories: from 2026-12-05 every pull-request run ended in a startup
  failure, while the daily scan kept removing milestones. A pull request
  from a fork is left to the scan. The `workflow-rules` gate now refuses
  `pull_request_target` in any workflow (#268).

- `tools\Build-CVA.cmd` builds the prototype workbook only from a clean
  checkout, to `build/K-CVA_Prototype-<sha7>.xlsm` or a chosen `.xlsm`, and
  never replaces a file. It compiles the project, checks the Home buttons
  and records every step, with the source commit, the file hashes and the
  Excel host, in a `.build.txt` beside the workbook, even when the build
  fails; `tools/check_build_evidence.py` checks that record against the
  commit. The prototype's smoke checks are recorded apart from the build
  steps and certify nothing (#181).

- `tools\Export-KCVA-VBA.cmd` exports the VBA of a workbook read-only and
  reports the components added, removed and changed against the checked-out
  commit, with the workbook's identity; `-WriteSource` writes the changed
  ones back into the source tree after refusing local changes to them.
  `tools\Sync-KCVA-VBA.cmd` brings a workbook to the source of a clean
  checkout, keeps unlisted modules unless asked to remove them, saves only
  when something changed and keeps a copy until it succeeds; both refuse a
  workbook that is open or of another configuration, and the
  synchronisation also refuses a read-only one.
  `tools\Test-KCVA-VbaSync.ps1` runs their acceptance scenarios in Excel
  (#182).

- `CORE_BACVA.Calculate` finds and checks identifiers by sorting each table
  once with `StrComp` in text mode and searching it, instead of scanning
  rows, so its cost no longer grows with the product of the table sizes.
  Identifiers compare exactly as before, and results and error messages stay
  the same; `tools/Compare-KCVA-BACVALookups.ps1` checks that in Excel
  against the previous core (#223).

- `Repository integrity` runs on pull requests to any base, stacked ones
  included, and on pushes only to `main` and `release/**`; the workflow
  checker fails if those filters drift (#205).

- A sync PR needs no new automated review when its head is the integration
  merge commit, its diff against the release branch is empty and the
  integration's final-head review covered the same tree; its record names
  that review, and the required check still runs (#206).

- Retry transient actionlint download failures and cache its locked archive in
  CI; checksum verification remains mandatory on every use (#186).

- Settings apply requires an approved plan digest and a new atomic journal;
  equivalent and stronger protections are retained (#176). Preview again
  before applying; the old bare `--apply` command is refused.

- Harden repository tooling against out-of-order traffic replays, isolate
  CodeQL PR analysis, preserve push CI evidence, and align security-settings
  verification and contributor policies with MyTemplate (#162). Existing
  traffic CSVs migrate automatically; no calculation engine is changed.

### Added

- Issue forms and triage require target end dates before an open milestone's
  due date and recheck milestone events. Label synchronization preserves labels
  still in use; PR milestone cleanup verifies persisted changes and supports
  manual scans. The catalogue uses selected overlays shared by all checks
  (#158).

- Governance: the branch model, task, integration and sync pull requests,
  review of the final head, rulesets on `main`, `release/**` and `v*` tags
  with the required `Repository integrity` check, and the issue rules
  ([docs/GOVERNANCE.md](docs/GOVERNANCE.md),
  [docs/REPOSITORY_SETTINGS.md](docs/REPOSITORY_SETTINGS.md); #2, #12).
- The project boundary, layout, dependency direction, public API boundary and
  the decision register
  ([docs/REPOSITORY_STRUCTURE.md](docs/REPOSITORY_STRUCTURE.md),
  [docs/DECISIONS.md](docs/DECISIONS.md); #3).
- Licensing under MPL 2.0, the provenance register and the security policy
  ([NOTICE.md](NOTICE.md), [SECURITY.md](SECURITY.md); #4).
- Source conventions: exported VBA as the source, the VBA house style, the
  intended Windows 64-bit Excel host and the import and export steps
  ([docs/VBA_HOUSE_STYLE.md](docs/VBA_HOUSE_STYLE.md),
  [INSTALLATION.md](INSTALLATION.md); #5).
- `python tools/check_repository.py`, run locally and by the
  `Repository integrity` workflow on every pull request: tooling tests, label
  and issue-form configuration, Ruff and strict mypy on the Python tooling,
  relative Markdown links and their anchors, the test-case format, the
  changelog, static
  checks of the exported VBA source, the workflows (explicit permissions on
  every job, timeouts, pins and the required check, parsed as YAML) and
  whitespace; and
  reviewed Dependabot updates of the pinned actions and the hash-locked
  Python packages, and a weekly report of broken external links
  ([docs/CI.md](docs/CI.md); #6, #9, #118, #119, #120).
- CodeQL code scanning in advanced setup for the Python tooling, the label
  scripts and the workflows ([docs/CI.md](docs/CI.md#code-scanning); #117).
  Alert dispositions are recorded in
  [SECURITY.md](SECURITY.md#code-scanning-alerts). The label scripts show
  text from the GitHub API in their run summaries only as code spans that
  the text cannot close.
- A workflow that clears milestones set on pull requests, so that milestones
  stay on issues ([docs/CI.md](docs/CI.md#pull-request-milestones); #122).
- Repository settings as code: the desired general, security and Actions
  settings and the five rulesets in `.github/repository-settings.json`, and
  `tools/repository_settings.py` to preview, check and apply them with a
  dated evidence report ([docs/REPOSITORY_SETTINGS.md](docs/REPOSITORY_SETTINGS.md);
  #121). The governance and settings documents state current rules; their
  delivery history is kept in the issues (#123).
- The issue forms, labels and issue-triage check, and the pull request
  template (PR #1, #7).
- The regulatory basis (the EU CRR as amended by CRR3, BA-CVA first, then
  SA-CVA), a registered copy of the CRR provisions relied on, and the
  test-case file format with its tolerances and reference classes
  ([docs/methodology/](docs/methodology/README.md); #8).
- A VBA regression harness with a neutral example suite in `tests/modules/`,
  the reference cleanup pattern, and a procedure, a one-command recording
  script for a Windows host and a checker for recording an Excel run against
  its commit
  ([tests/README.md](tests/README.md#vba-harness),
  [INSTALLATION.md](INSTALLATION.md#recording-an-excel-run); #10, #11).
- Onboarding: README, developer setup and contributing guide
  ([CONTRIBUTING.md](CONTRIBUTING.md); #16).
- Repository traffic history (views and clones) kept beyond GitHub's 14
  days, on the data-only `traffic-history` branch, collected with a
  short-lived GitHub App token ([docs/TRAFFIC.md](docs/TRAFFIC.md); #14, #116).
- This changelog, the release procedure and the closeout checklist
  ([RELEASING.md](RELEASING.md), [docs/CLOSEOUT.md](docs/CLOSEOUT.md); #17).

### Validation

- File and prose audits (#18/#19): record every tracked file and reviewed blob, preserve
  historical attribution, document local artwork/recorder provenance, reconcile
  remaining scaffold-host status and add #158/#162 to the closeout index.

- Scaffold imported, compiled and executed in Excel 16.0 build 20430, Windows
  64-bit, at main `194e9cd`: [maintainer-supplied validator PASS](docs/evidence/excel-run-194e9cd.md)
  for normal, injected-failure and skipped-case evidence (#11).

- Enforcement of the required check was exercised on `release/**`: a failing
  check and an out-of-date base blocked the merge, and a rebase merge was
  refused ([demonstrated enforcement](docs/GOVERNANCE.md#demonstrated-enforcement);
  #13).

### Known limitations

- The scaffold host evidence covers only the exact candidate and environment
  recorded under #11; it is not CVA numerical or product certification.
- There is no validated calculation, supported public API, released workbook
  or registered numerical test case: the only registered case is an
  illustrative format example. The unvalidated prototype (#180) has a BA-CVA
  calculation, three public facade functions
  ([docs/PUBLIC_API.txt](docs/PUBLIC_API.txt)), a source template from which a
  workbook is built, and 22 intake cases whose expected values are the
  prototype's own. Methodology decisions M4 and M6 are open, and M5 and M7 in
  part ([docs/DECISIONS.md](docs/DECISIONS.md)).
- The repository is public. CodeQL scans the Python tooling, the label
  scripts and the workflows, not the VBA source, which it cannot analyse;
  secret scanning and push protection cover GitHub's supported secret
  patterns only ([SECURITY.md](SECURITY.md#current-visibility); #108, #117).

[Unreleased]: https://github.com/danielep71/K-CVA/commits/main
