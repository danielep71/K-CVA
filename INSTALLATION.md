# Developer setup and VBA import/export

The repository holds the **unvalidated prototype** ported under #180: its
VBA source, the macro-free source template and the scripts that build a
workbook from them and keep a workbook and the source in step (#181, #182).
[Building and synchronising the workbook](#building-and-synchronising-the-workbook)
is the usual route; the manual [import](#importing-vba-into-excel) and
[export](#exporting-changes) below remain for hosts where the scripts cannot
run. tests/modules holds the test harness, its neutral example suite (#10) and
the prototype's suites. No calculation is numerically or regulatorily validated.
Contribution rules are in [CONTRIBUTING.md](CONTRIBUTING.md); portable CI is documented in
[docs/CI.md](docs/CI.md).

## Host policy

The intended initial target is Microsoft 365 Excel desktop on Windows, 64-bit.
The scaffold has been tested on the build recorded below; this is not production
calculation certification. Windows 32-bit, older perpetual
Excel versions, Mac and web are not supported targets for this baseline.
Adding support requires a recorded decision and evidence.

Use only the default VBA, Excel, OLE Automation and Office references supplied
by the target Excel installation. Record their exact versions in host evidence;
no additional reference is approved. Check Tools > References for MISSING
entries before compilation. Any new reference needs a reviewed dependency
decision. Python is tooling/reference testing only and is never called by the
workbook. Follow organizational macro policy; do not weaken security settings.
The [automatic recording](#automatic-recording) script is the one exception
to leaving Excel's settings as they are: it turns on *Trust access to the VBA
project object model* for the current user for its run only, then restores it,
and never touches the macro-security level.

<a id="tested-environments"></a>

| Tested environment | Commit | Evidence |
| --- | --- | --- |
| Windows 11 Enterprise 25H2, OS build 26200.9711; Excel 16.0 build 20430, 64-bit, VBA7 | `194e9cd322b5a86a58bf54e025d931b17cc13276` | [Maintainer-supplied compile and scaffold-run PASS](docs/evidence/excel-run-194e9cd.md) (#11); no CVA calculation validation |
| Windows 11 Enterprise 25H2; Excel 16.0.20527.20194, 64-bit, it-IT | `ea57d09` (#181), `0d51ed2` (#182) | Maintainer-supplied build runs ([#181](https://github.com/danielep71/K-CVA/issues/181)) and the 14 export and synchronisation checks ([#182](https://github.com/danielep71/K-CVA/issues/182)), recorded in their issues; the prototype's checks certify no calculation |

## Obtain an exact source revision

Clone the public repository:

```sh
git clone https://github.com/danielep71/K-CVA.git
cd K-CVA
git switch release/0.1.0
git rev-parse HEAD
git status --short
```

Record the full SHA and start from a clean checkout. Task branches are cut from
release/0.1.0 under [governance](docs/GOVERNANCE.md).
Use a Git checkout for VBA import: .gitattributes produces CRLF working files.
Raw downloads and source archives use stored blobs and do not apply the checkout
conversion, even though archives retain configuration. Do not mix revisions.

<a id="developer-setup"></a>

## Developer setup

| Prerequisite | Version | Used for |
| --- | --- | --- |
| Git | Any current release | Checkout with the repository's line-ending rules |
| Python | 3.12.14 (the CI baseline) | `tools/check_repository.py` and its checks; the hash-locked packages in [tools/requirements.txt](tools/requirements.txt) |
| Node.js | 24.22.1 (the CI baseline) | Label scripts and their self-tests; built-in modules only |
| Microsoft 365 Excel, Windows, 64-bit | Tested: Excel 16.0 build 20430 (#11); 16.0.20527.20194 (#181, #182) | Importing, compiling and running VBA ([host policy](#host-policy)) |
| Windows PowerShell | 5.1, as shipped with Windows | The build, export and synchronisation scripts in `tools\` |

Install the locked Python packages once, preferably in a virtual
environment; no npm package is installed. The first run downloads actionlint
1.7.12 and verifies it against [tools/actionlint-lock.json](tools/actionlint-lock.json)
([CI](docs/CI.md)). From the repository root:

```sh
python -m pip install --require-hashes --only-binary=:all: -r tools/requirements.txt
python tools/check_repository.py
```

It ends with one `PASS` or `FAIL` line per check and exits nonzero on any
failure. Stage new files before running it: untracked files are not checked.
Other Python and Node versions may work; the declared versions are what CI
runs, and evidence records the versions actually used.

Where evidence goes:

| Evidence | Location |
| --- | --- |
| Repository checks: one log per check and a JSON report with the checkout commit, tracked-file hashes and tool versions | `test-results/integrity/` (ignored, not committed); CI uploads it as an artifact kept 30 days |
| Harness log | The Immediate window, or `TEST_Harness.SaveLog` to `test-results/` or a folder outside the checkout ([running the harness](#running-the-harness)) |
| Workbook build: the workbook and its `.build.txt` record | `build/` (ignored, not committed), or the destination given; `check_build_evidence.py` checks the record ([building](#building-and-synchronising-the-workbook)) |
| Export and synchronisation: the exported modules with `export-manifest.json` and `drift.txt`; the `.vba-sync-<timestamp>.txt` record | `test-results/vba-export-...` or the folder given; the record beside the workbook |
| Excel run: the three logs, the exported modules and `host.txt` | An evidence folder such as `test-results/excel-run/` (ignored, not committed); the `check_excel_run.py` report is copied into the issue or pull request ([recording an Excel run](#recording-an-excel-run)) |
| Retained, reviewed test evidence tied to a commit | `tests/evidence/` |
| Setup audits and retained operator-report summaries | `docs/evidence/` |

## Importing VBA into Excel

1. For the prototype, prefer the [build script](#building-and-synchronising-the-workbook).
   By hand, open the approved macro-free source template
   `src/workbook/CVA_Template.xlsx` (#180), or a disposable blank workbook for
   the harness alone, and save it as an .xlsm under build/ or test-results/
   or outside the checkout.
2. Open the VBE (Alt+F11), select that workbook's project and check references.
   Confirm the target workbook explicitly; never rely on whichever is active.
3. Import .bas/.cls components from src/core, src/classes and src/modules,
   then standard .bas adapters from src/workbook. Sort filenames for repeatable
   imports. Skip absent directories. Compile only after the full component set
   is present. Start fresh to avoid duplicate or obsolete components.
4. Import .frm files from src/forms with their .frx companions alongside them;
   never import .frx separately.
5. For ThisWorkbook and sheet document modules, do not import exported .cls
   files as ordinary classes. Map each file to the existing document component
   by its code name, creating required sheets only as the future build contract
   specifies. Paste executable/declaration code into that component, excluding
   serialized VERSION/BEGIN/END headers and all Attribute metadata lines.
   Hidden attributes require a reviewed round-trip method before such components
   are accepted; do not silently lose them.
6. Development workbooks may additionally import tests/modules, which holds
   the harness and its example suite ([running the harness](#running-the-harness)).
   Production workbooks exclude tests and examples.
7. Run Debug > Compile VBAProject, save and run the documented tests when they
   exist. Record the full SHA, Excel build/bitness, Windows version, references,
   commands/entry points and outputs. Reopen in a clean session when required.

Manual import does not require enabling Trust access to the VBA project object
model. Enable execution only through approved organizational controls.

## Exporting changes

For a workbook built from `tools/vba-projects.json`, use
`tools\Export-KCVA-VBA.cmd -WorkbookPath <workbook> -WriteSource`
([building and synchronising](#building-and-synchronising-the-workbook)): it
does the steps below and refuses to overwrite local changes. By hand:

Export changed components into a temporary directory first. Preserve their VBE
headers and metadata; verify filename stems against Attribute VB_Name.
For document modules, export the existing component as .cls for comparison,
then update the matching src/workbook file after reviewing code name and hidden
attribute differences. Never replace the workbook component by importing that
.cls. Form .frm/.frx changes are reviewed and copied as a pair.

Compare exports with the exact checkout, reject non-ASCII source and unexpected
case/metadata changes, then copy intended changes into the correct source paths.
Do not hand-edit binary .frx files. Git normalizes source line endings on add.

Run the checks before committing ([developer setup](#developer-setup)):

```sh
python tools/check_repository.py
```

These checks validate repository infrastructure, not VBA compilation or CVA
correctness. See [CI coverage and prerequisites](docs/CI.md). The
[VBA static checks](docs/CI.md#vba-static-checks) are part of that command and
are not compilation. Required-check and strict up-to-date enforcement are
configured under #12 and were demonstrated under #13
([demonstrated enforcement](docs/GOVERNANCE.md#demonstrated-enforcement)).

<a id="building-and-synchronising-the-workbook"></a>

## Building and synchronising the workbook

The scripts in `tools\` build the prototype workbook from a commit, report how
a workbook differs from a commit and bring a workbook to a commit. Their
rules and records are in the [porting record](docs/prototype/PORTING.md); this
section is the operator's guide. They work on the "prototype" configuration
of [tools/vba-projects.json](tools/vba-projects.json), which lists the template
and the components a workbook holds.

### Prerequisites

| Prerequisite | Why |
| --- | --- |
| Windows desktop Excel, 64-bit ([host policy](#host-policy)) | The scripts drive Excel through COM. Excel for the web, Mac or mobile cannot build or run the workbook |
| *Trust access to the VBA project object model* on (**File → Options → Trust Center → Trust Center Settings → Macro Settings**) | Importing and exporting VBA through COM needs it. The scripts never change it, nor the macro-security level; turn it off again afterwards if your policy asks. Ordinary use of a built workbook does not need it |
| Git and Python 3.12 or later on `PATH`; Windows PowerShell 5.1 | The scripts read the source from Git and use `tools/vba_sync.py` and `tools/check_build_evidence.py` |
| A clean checkout of the commit to build from or compare with (`git status --short` prints nothing) | The build and the synchronisation refuse local changes, so the result is that commit's source |
| The workbook closed in every Excel window | A workbook open in Excel may hold unsaved changes; the scripts refuse it |

Each script prints its outcome and exits with 0 (done), 1 (failed or
drift found) or 2 (refused, nothing changed). The `.cmd` launchers keep the
window open; the `.ps1` scripts take the same arguments.

### Source authority

The source tree at a commit is authoritative: the `.bas` and `.cls` files
listed in `tools/vba-projects.json` and the template
`src/workbook/CVA_Template.xlsx`. A workbook is a build output. It is never
committed, and a change made in a workbook is not part of K-CVA until it has
been exported, reviewed and merged ([exporting changes](#exporting-changes)).
The template holds the sheets and no VBA; the VBA comes only from the source
files.

### Building a workbook

```text
git switch --detach <commit>
git status --short
tools\Build-CVA.cmd
python tools\check_build_evidence.py build\K-CVA_Prototype-<sha7>.build.txt
```

The build writes `build\K-CVA_Prototype-<sha7>.xlsm`, named after the
commit, or the `.xlsm` given with `-Destination`, and never replaces a file.
It compiles the project, checks the README buttons, runs the prototype's own
checks and records every step, with the commit and the hash of every file it
used, in the `.build.txt` record beside the workbook; a failed build removes
the partial workbook and still writes the record. `check_build_evidence.py`
checks the record against the commit without Excel.

### Is a workbook current?

The name and the build record say which commit a workbook was built from,
not what it holds now: it may have been edited in Excel since. To see what
it holds, export it against a commit:

```text
git switch --detach <commit>
tools\Export-KCVA-VBA.cmd -WorkbookPath <workbook>
```

The workbook is opened read-only and never written. The report, also saved
as `drift.txt` in the export folder, names `source_commit`, the workbook's
SHA-256 and code name, and then:

| Result | Meaning |
| --- | --- |
| `RESULT=MATCH` (exit 0) | Its VBA equals that commit's source: current with respect to that commit |
| `RESULT=DRIFT` (exit 1) | Components `added=` in the workbook, `removed=` from it or `changed=`, with the first differing line of each |
| `REFUSED` (exit 2) | Not a workbook of the configuration, open in Excel, or an output folder in use |

To tell a **stale** workbook from one **edited in Excel**, export it against
the commit its build record names, then against the current one: `MATCH`
against its own commit and `DRIFT` against the current one means stale, to be
rebuilt or synchronised; `DRIFT` against its own commit means it was edited
in Excel, and those edits are lost on synchronisation unless exported first.
Only VBA is compared: sheet contents and inputs are not.

### Updating a workbook safely

- **Rebuild** when the workbook holds nothing worth keeping: build a new one
  from the new commit. The old file is untouched; inputs typed into it must
  be entered again.
- **Keep edits made in Excel** by exporting them first, with
  `-WriteSource`, into a clean checkout on a task branch; review and commit
  them as any other change.
- **Synchronise in place**, keeping the sheets and their inputs: close the
  workbook, check out the target commit cleanly and run

  ```text
  tools\Sync-KCVA-VBA.cmd -WorkbookPath <workbook>
  ```

  It imports missing modules, replaces changed ones and the workbook's own
  document module, keeps modules the configuration does not list
  (`-RemoveUnlisted` removes them) and leaves the sheets alone. It compiles
  and verifies the result against the source before saving, and saves only
  when something changed. Inside the checkout it accepts only workbooks
  under `build\` or `test-results\`, and it refuses a read-only file. The
  record `<stem>.vba-sync-<timestamp>.txt` beside the workbook lists the
  commit, the SHA-256 before and after, each change and each step.

| Outcome | Exit | The workbook |
| --- | --- | --- |
| `SYNCHRONISED` | 0 | Saved with the commit's VBA; the copy is removed |
| `NO_CHANGE` | 0 | Already matched; not written |
| `FAIL` | 1 | As it was: closed without saving, or restored from the copy `<stem>.pre-vba-sync.<timestamp>.xlsm`, which is kept with the record |
| `REFUSED` | 2 | Untouched; the reason is printed |

### Rolling back

- **After a failure** the workbook is already as it was; the record says
  `workbook_state=unchanged` or `restored from the copy`. If it ever says
  `NOT restored`, copy the kept `<stem>.pre-vba-sync.<timestamp>.xlsm` back
  over the workbook.
- **After a success** the synchronisation removes its copy. To be able to
  return to the workbook as it was, copy it yourself before synchronising.
  To return to an earlier source, check out that commit and synchronise
  again, or build from it.
- A built workbook is never overwritten, so an earlier build stays as it was.

<a id="running-the-harness"></a>

## Running the harness

The [recorded host run](docs/evidence/excel-run-194e9cd.md) passed for the
scaffold at its stated candidate. To record a new run as evidence, follow [recording an Excel run](#recording-an-excel-run). In a
**development** workbook built as above, open the Immediate window
(**Ctrl+G**) and type:

```text
TEST_Examples.RunExampleTests
```

It runs the example suite through `TEST_Harness` and writes one record per
line. A passing run ends with:

```text
RESULT=PASS; suite=examples; operation=PASS; completeness=COMPLETE; cases=12; assertions=27; failures=0; cleanup=PASS; recovery=NONE
```

Anything else, or the error *Suite examples did not pass*, is a failure. Two
more entry points show the failure paths and are expected to fail:

| Entry point | Expected end |
| --- | --- |
| `TEST_Examples.RunExampleTestsWithInjectedFailure` | `RESULT=FAIL`, `operation=FAIL`, `completeness=COMPLETE`, `failures=1`, then *Suite examples did not pass* |
| `TEST_Examples.RunExampleTestsWithSkippedCase` | `RESULT=FAIL`, `operation=PASS`, `completeness=INCOMPLETE`, `cases=11`, `assertions=25`, `failures=1`, then *Suite examples did not pass* |

- **Complete log.** The Immediate window keeps only its last 200 lines. To
  keep the whole run, type `TEST_Harness.SaveLog "<folder>\examples.log"`
  after it, with a folder outside the checkout or the ignored
  `test-results/` directory.
- **Recovery.** A run that stopped half way, or that changed Excel settings it
  did not restore, leaves `recovery=REQUIRED`, and the next run is refused.
  Check **File → Options → Formulas** (calculation) and the other settings the
  log names, then type `TEST_Harness.ResetTests`.
- **What it proves.** The suite exercises the harness itself: assertions,
  tolerances, error values, raised errors, completeness and the cleanup
  pattern. It contains no CVA calculation, and a passing run validates none.
  The log format is in [tests/README.md](tests/README.md#log-format).

<a id="recording-an-excel-run"></a>

## Recording an Excel run

The evidence that a commit's VBA was imported, compiled and run on a host,
for [#11](https://github.com/danielep71/K-CVA/issues/11) and for every later
issue or pull request that cites an Excel run. It needs no self-hosted
runner and no change to the macro-security level. There are two ways to
record it: the script below does every step, and the manual procedure after
it needs no *Trust access to the VBA project object model*. Both produce the
same evidence folder and the same check.

### Automatic recording

On the Windows host, with desktop Excel, Git and Python 3.12 or later on
`PATH`, in a clone with no local changes at the candidate commit
(`git switch --detach <commit>`), close Excel and double-click
`tools\Record-KCVA-ExcelRun.cmd`, or run:

```text
powershell -NoProfile -ExecutionPolicy Bypass -File tools\Record-KCVA-ExcelRun.ps1
```

It performs steps 2 to 8 below without typing:
- **Workbook:** builds `test-results\K-CVA-excel-run-<sha7>.xlsm`, imports
  every VBA component the commit tracks, compiles with Debug → Compile
  VBAProject and runs `TEST_Examples.SaveExampleEvidence`.
- **Evidence:** exports the modules and writes `host.txt` from Windows and
  the project's references.
- **Check:** runs `check_excel_run.py` on `test-results\excel-run-<sha7>\`
  and saves its report as `check.txt`. Copy that report as in step 9.

Importing and exporting through Excel's object model needs *Trust access to
the VBA project object model*. If it is off, the script turns it on for the
current Windows user only, for the run, and restores the previous value when
the run ends. `host.txt` records the restoration path taken in
`vba_project_access`; it is not an independent registry read-back. It stops before changing the access setting if the current-user policy
disables VBA project access or Excel is already running. An explicitly enabled
current-user policy is accepted; the script does not override policy. If the project does not
compile, Excel shows the error in a message box: click OK and the run is
recorded with `compile=FAIL`. The script does not import forms or document
modules yet; a commit holding them needs the manual procedure.

### Manual procedure

1. **Fix the candidate.** In a clone with no local changes
   (`git status --short` prints nothing), type `git switch --detach <commit>`,
   then `git rev-parse HEAD` for the full SHA.
2. **Make the evidence folder**, for example `test-results\excel-run\` in the
   checkout (ignored by Git), with an empty `exported\` folder inside.
3. **Build a development workbook** from that checkout as in
   [importing VBA into Excel](#importing-vba-into-excel), with the modules of
   `tests/modules/`.
4. **Compile** with **Debug → Compile VBAProject**.
5. **Run.** In the Immediate window type, with the full path of the folder
   and no trailing backslash:

   ```text
   TEST_Examples.SaveExampleEvidence "C:\path\to\test-results\excel-run"
   ```

   It runs the suite normally, with the injected failure and with the
   skipped case, and saves each complete log as `examples.log`,
   `injected.log` and `skipped.log`. Each run prints a `SAVED=` line: the
   normal run with `error=0`, the two failure runs with the error *Suite
   examples did not pass*. The errors are printed, not raised, so that all
   three logs are written.
6. **Export the modules back.** In the VBE, right-click each module →
   **Export File**, into `exported\`, under its own name
   (`TEST_Examples.bas`, `TEST_Harness.bas`). Do not edit the exported files.
7. **Write `host.txt`** in the folder:

   ```text
   windows=Windows 11 Pro, version 24H2, OS build 26100.4061
   references=Visual Basic For Applications; Microsoft Excel 16.0 Object Library; OLE Automation; Microsoft Office 16.0 Object Library
   compile=PASS
   ```

   `windows` is what `winver` shows. `references` lists the boxes ticked
   in **Tools → References**, separated by `; `. Write `compile=PASS` only if
   step 4 completed with no error; otherwise write what it reported.
8. **Check** the folder against the commit, with Python 3.12 or later and Git:

   ```sh
   python tools/check_excel_run.py test-results/excel-run --commit <commit>
   ```

   It must end with `excel-run: PASS`. It prints the commit, the host and
   the Git blob id of every imported component.
9. **Record.** Copy the report into the issue or pull request and add a row
   to [tested environments](#tested-environments). The folder stays outside
   Git: its exported modules would be second copies of the VBA components.

### What the check verifies

`check_excel_run.py` reads only the folder and the commit:

| It fails when | Because |
| --- | --- |
| An exported module differs from the commit's file, or one is missing or extra | The workbook was not built from that commit |
| A log is missing or empty, does not end with `RESULT`, holds more than one run, or a line is not a `KEY=value` record | The log is incomplete |
| A record is missing, extra or out of the order in which the commit's suite writes it, or an unexpected error (`ERROR`) is logged | The run did not execute the suite as written |
| The normal run is not `RESULT=PASS`, or its cases and assertions differ from the commit's suite in name or order | The run did not pass as written |
| `CLEANUP` is not `PASS` or `RECOVERY` is not `NONE` in any of the three logs | Cleanup failed |
| The two failure runs do not end as [documented](#running-the-harness), or fail anything but their own failure: the injected run its one designated assertion, with the expected value the suite injects and the same values in each record, the skipped-case run only `harness.completeness` | The failure paths did not behave |
| `ENVIRONMENT` lacks a field, differs between the logs, or Office is not 64-bit | The host is unknown or not the supported target |
| `host.txt` lacks a field, the references are not exactly the four [default](#host-policy) ones, or `compile` is not `PASS` | The host record is incomplete |

It cannot see Excel: the compile result, the references and the Windows
build are the runner's own record. A PASS says the evidence is consistent
with the commit; it validates no CVA calculation.

## Git hygiene verification

```sh
git check-attr text eol diff merge -- src/core/CORE_Example.bas src/forms/frmExample.frx
git check-ignore -v --no-index test-results/run.log sample.xlsm .env
git add --renormalize --dry-run .
```

The example component paths are probes, not installed components. Inspect any
normalization before applying it. Stage only intended changes, then run
git diff --cached --check. Retained reviewed test evidence goes in tests/evidence; setup audit reports
and operator-report summaries go in docs/evidence;
disposable output goes in test-results. Ignore rules do not remove already
tracked files and are not a secret scanner.

See [house style](docs/VBA_HOUSE_STYLE.md),
[architecture](docs/REPOSITORY_STRUCTURE.md), [security](SECURITY.md) and
[provenance](NOTICE.md).
