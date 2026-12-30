<div align="center">

# K-CVA

**Regulatory capital for credit valuation adjustment risk**

An Excel/VBA project for transparent methods and traceable CVA capital calculations.

[![Stage: unvalidated prototype](https://img.shields.io/badge/Stage-Unvalidated_prototype-16324f?style=for-the-badge)](#project-status)
[![Target: Excel VBA](https://img.shields.io/badge/Target-Excel_VBA-217346?style=for-the-badge)](INSTALLATION.md)
[![Framework: EU CRR3](https://img.shields.io/badge/Framework-EU_CRR3-007f86?style=for-the-badge)](docs/methodology/README.md)
[![License: MPL-2.0](https://img.shields.io/badge/License-MPL--2.0-16324f?style=for-the-badge)](LICENSE)

**[Getting started](#getting-started) · [Methodology](docs/methodology/README.md) · [Project status](#project-status) · [Documentation](#documents)**

![K-CVA — CVA risk regulatory capital; research and development](docs/assets/K-CVA-social-preview.jpg)

*An independent project by [Daniele Penza](https://github.com/danielep71).*

</div>

> [!IMPORTANT]
> **Unvalidated prototype.** The repository holds a BA-CVA prototype, ported
> as delivered, and the tooling that builds and synchronises its workbook. No
> calculation, parameter or method is numerically or regulatorily validated,
> and no workbook is released. Nothing here should be used to compute capital.
> Repository CI checks infrastructure; it does not establish numerical
> correctness or regulatory compliance.

## Purpose and scope

K-CVA is intended to calculate own funds requirements for CVA risk under the
**EU Capital Requirements Regulation, as amended by CRR3**, using exposures,
effective maturities and hedges supplied by the caller.

| Dimension | Project direction |
| --- | --- |
| First approach | **BA-CVA** — basic approach to CVA risk |
| Subsequent approach | **SA-CVA** — standardised approach to CVA risk |
| Intended application | **Excel/VBA**, with explicit inputs and traceable outputs |
| Inputs | Supplied exposure values, effective maturities and hedges |
| Outside scope | Economic or accounting CVA, exposure simulation and a parallel Python product |

These are scope decisions, not implemented capabilities.
See the [decision register](docs/DECISIONS.md) and
[methodology guide](docs/methodology/README.md) for the controlling details.

## Project status

| Component | Available today | Remaining work |
| --- | --- | --- |
| Repository infrastructure | CI, issue policy, static checks and development conventions, [certified for v0.1.0](docs/evidence/certification-2026-11-08.md) | Ongoing maintenance |
| Methodology | Regulatory basis, source copy, BA-CVA input definitions and test-case format | Calculation implementation and numerical validation |
| VBA regression harness | Neutral example suite, evidence tooling and [recorded Excel smoke-test PASS](docs/evidence/excel-run-194e9cd.md) | Validation of future changes |
| Prototype | The [ported BA-CVA prototype](docs/prototype/PORTING.md): core, three facade functions, Excel adapter, source template, its own tests and intake cases, all **unvalidated** (#180) | Numerical and regulatory validation, formula remediation, SA-CVA ([deferred requirements](docs/evidence/v0.2.0-closeout.md#deferred-requirements)) |
| Workbook tooling | [Build, export and synchronisation](INSTALLATION.md#building-and-synchronising-the-workbook) of the workbook from a commit, with drift reports and recovery, run in Excel by the maintainer (#181, #182); the `prototype-layout` gate (#183) | Workbook layout alignment ([v0.3.0](https://github.com/danielep71/K-CVA/milestone/3)) |
| Calculation product | No validated engine, supported release or published workbook | Future validation, testing and release |

**No version, tag or workbook has been released.** Milestone
[**v0.1.0 — Repo setup**](https://github.com/danielep71/K-CVA/milestone/1) is
closed: its infrastructure was certified on 2026-11-08, as the
[certification record](docs/evidence/certification-2026-11-08.md) and the
[file audit](docs/evidence/v0.1.0-file-audit.md) show. Milestone
[**v0.2.0 — Prototype setup**](https://github.com/danielep71/K-CVA/milestone/2)
closed on 2026-12-26: the port and its tooling, with no numerical or
regulatory acceptance. Its [closeout record](docs/evidence/v0.2.0-closeout.md)
lists the evidence and what remains deferred. The open milestone is
[**v0.3.0 — Workbook alignment**](https://github.com/danielep71/K-CVA/milestone/3),
due 2027-02-26: the template's structure, styles, formats and sheet set, with
no formula, parameter or result change (#245). See also the
[v0.1.0 closeout checklist](docs/CLOSEOUT.md), [change history](CHANGELOG.md)
and [release procedure](RELEASING.md).

## Getting started

Choose the route that fits your purpose:

| I want to… | Start here |
| --- | --- |
| Understand the intended calculation | [Methodology](docs/methodology/README.md) and [scope decisions](docs/DECISIONS.md) |
| Build the prototype workbook | [Building and synchronising the workbook](INSTALLATION.md#building-and-synchronising-the-workbook) |
| Set up a development environment | [Installation guide](INSTALLATION.md) |
| Explore the test scaffold | [Tests and evidence](tests/README.md) |
| Contribute or report an issue | [Contribution guide](CONTRIBUTING.md) |
| Review governance and limitations | [Governance](docs/GOVERNANCE.md) and [security policy](SECURITY.md) |

For development:

1. [Obtain the source](INSTALLATION.md#obtain-an-exact-source-revision) and
   switch to `release/0.1.0`.
2. Install Git, Python and Node.js using the
   [developer setup](INSTALLATION.md#developer-setup), then run:

   ```bash
   python tools/check_repository.py
   ```

3. To build the prototype workbook on Windows desktop Excel, run
   `tools\Build-CVA.cmd` from a clean checkout
   ([building and synchronising](INSTALLATION.md#building-and-synchronising-the-workbook)).
4. To explore the VBA harness, follow
   [importing VBA into Excel](INSTALLATION.md#importing-vba-into-excel) and
   [running the harness](INSTALLATION.md#running-the-harness), then run
   `TEST_Examples.RunExampleTests`.
5. Read [CONTRIBUTING.md](CONTRIBUTING.md) before proposing a change.

## What exists today

The repository checks cover tooling tests, label and issue-form configuration,
numerical test-case **format**, exported VBA static rules, the prototype's
layout and workflows. They read files only: they neither compile VBA nor test
a CVA calculation, and their report says that Excel was not run.

The [prototype](docs/prototype/PORTING.md) is kept as delivered: its archive,
hashes and every change since are recorded, and its intake cases and expected
values are labelled unvalidated. Its workbook is built from the source of a
commit by `tools\Build-CVA.cmd`; `tools\Export-KCVA-VBA.cmd` reports how a
workbook differs from a commit and `tools\Sync-KCVA-VBA.cmd` brings one to a
commit with a copy and recovery. The maintainer ran them in Excel; the
results are recorded in #181 and #182 and summarised in the
[v0.2.0 closeout record](docs/evidence/v0.2.0-closeout.md). The prototype's
own checks passing in those runs validates no calculation.

The regression harness exercises a neutral example suite, with no CVA formula.
A [maintainer-supplied Excel run](docs/evidence/excel-run-194e9cd.md) records
compile and scaffold-run PASS for its exact candidate and host; the raw bundle
remains with the maintainer and no CVA calculation is validated.
The v0.1.0 [file audit](docs/evidence/v0.1.0-file-audit.md) reviews every
tracked file of its candidate, and the
[certification record](docs/evidence/certification-2026-11-08.md) reconciles
each setup issue with its evidence and records the final acceptance. Both
certify the repository setup only, not a calculation.
The methodology documents retain the
regulatory source and describe the inputs and evidence expected for future work.

See [CI coverage](docs/CI.md), [tooling](tools/README.md) and
[test-case contracts](docs/methodology/TEST_CASES.md) for the precise boundaries.

## Documents

<details>
<summary><strong>Browse the complete documentation index</strong></summary>

| Document | Purpose |
| --- | --- |
| [docs/REPOSITORY_STRUCTURE.md](docs/REPOSITORY_STRUCTURE.md) | Layout, dependency direction, public API boundary, contracts |
| [docs/prototype/PORTING.md](docs/prototype/PORTING.md) | The prototype port: provenance, placement, changes since intake, building and synchronising |
| [docs/contracts/PROTOTYPE.md](docs/contracts/PROTOTYPE.md), [docs/methodology/PROTOTYPE.md](docs/methodology/PROTOTYPE.md) | The prototype's intake contract and methodology, retained unvalidated |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Scope, architecture and methodology decisions, open and closed |
| [docs/methodology/README.md](docs/methodology/README.md) | Regulatory basis, approaches, BA-CVA inputs, version applicability, source register, traceability |
| [docs/methodology/sources/README.md](docs/methodology/sources/README.md) | The copy of the CRR provisions relied on, with hashes and terms of use |
| [docs/methodology/TEST_CASES.md](docs/methodology/TEST_CASES.md) | Test-case files, tolerances, reference classes, completeness |
| [docs/VBA_HOUSE_STYLE.md](docs/VBA_HOUSE_STYLE.md) | VBA naming, contracts, errors, cleanup, encoding |
| [INSTALLATION.md](INSTALLATION.md) | Excel host, developer setup and evidence locations, importing and exporting the VBA source, building and synchronising the workbook, running the harness |
| [tests/README.md](tests/README.md) | Test layout, the VBA harness and its log format |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Reporting a problem with synthetic data; the development workflow; validation rules |
| [docs/GOVERNANCE.md](docs/GOVERNANCE.md) | Branches, integration, review, protection, issues |
| [docs/ISSUE_LABELS.md](docs/ISSUE_LABELS.md) | Issue labels, priorities and triage |
| [docs/CI.md](docs/CI.md), [tools/README.md](tools/README.md) | Repository checks, CI coverage and dependency updates |
| [SECURITY.md](SECURITY.md) | Reporting vulnerabilities privately; synthetic data only |
| [NOTICE.md](NOTICE.md), [LICENSE](LICENSE) | Copyright, provenance and the MPL-2.0 licence |
| [CHANGELOG.md](CHANGELOG.md), [RELEASING.md](RELEASING.md) | What changed, versions and the release procedure |
| [docs/CLOSEOUT.md](docs/CLOSEOUT.md) | The v0.1.0 closeout checklist and evidence index |
| [docs/evidence/](docs/evidence/) | Retained evidence: the [Excel scaffold run](docs/evidence/excel-run-194e9cd.md), the [v0.1.0 file audit](docs/evidence/v0.1.0-file-audit.md) and [certification record](docs/evidence/certification-2026-11-08.md), the [v0.2.0 closeout record](docs/evidence/v0.2.0-closeout.md) |
| [docs/TRAFFIC.md](docs/TRAFFIC.md) | Repository traffic history: schedule, credential, stored data, recovery |

</details>

## Development and governance

Task branches start from `release/0.1.0`; task PRs target that branch.
Integration into `main` follows the [governance policy](docs/GOVERNANCE.md).
Changes are recorded under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md).
Publication requires a separate maintainer decision.

Use synthetic data in issues and test cases. Report vulnerabilities through the
[security policy](SECURITY.md). Code and documentation licensing and provenance
are recorded in [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).

---

<sub>Previously named MKT-K-CVA until 2026-10-24. GitHub redirects the old repository links.</sub>
