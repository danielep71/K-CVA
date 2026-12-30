# Prototype port — issue #180

This is a mechanical intake port, not numerical, regulatory or Excel acceptance.
The maintainer scoped v0.2.0 to porting and tooling on 2026-11-08. Formula
remediation, regulatory validation and new functionality remain later work.

## Source and provenance

The [original archive](K-CVA-Prototype.zip) is preserved byte for byte from
[intake commit 8abe872](https://github.com/danielep71/K-CVA/blob/8abe872f17dd7ea005c07ed8d42790945988ca9c/docs/prototype/K-CVA-Prototype.zip).
Its verified SHA256 is
`d756a85d23223b54c1ce4e94693b03e9a35c6e8d694f631d98ef8a4fd71036bb`.
[INTAKE_SHA256.json](INTAKE_SHA256.json) preserves the original member hashes;
[PORT_MANIFEST.json](PORT_MANIFEST.json) maps every archive member to its
destination and records source byte hashes and Git-normalized ported hashes. Git normalizes text to LF;
VBA and Windows scripts are checked out with CRLF under .gitattributes.
The original ZIP is the authoritative record of original bytes.

Layout was checked against K-SACCR at
`f831561caba40b1b686a20035f0a76d91eea2d48`: core/modules/workbook,
`src/workbook/SACCR_Template.xlsx`, tests/derivations and tools. Its layout is
a design reference only. K-CVA owns its API, architecture and methodology.

## Ownership and placement

| Destination | Responsibility |
| --- | --- |
| `src/core/CORE_BACVA.bas` | Pure prototype calculation and input checks; unchanged formulas |
| `src/modules/CVA_Functions.bas` | Three facade functions recorded in PUBLIC_API.txt |
| `src/workbook/M_Main.bas`, `ThisWorkbook.cls` | Excel mapping, buttons and events |
| `src/workbook/CVA_Template.xlsx` | Byte-identical macro-free source template; sole workbook ignore exception |
| `tools/Build-CVA.cmd`, `Build-CVA.ps1` | Windows COM builder; imported source remains authoritative |
| `tests/modules/TEST_Prototype.bas` | Original prototype suite, separate from the setup harness |
| `tests/fixtures/prototype/cases.json` | Original synthetic intake cases |
| `tests/expected/prototype/expected.json` | Original unvalidated intake expectations |
| `tests/derivations/prototype_reference.py` | Original Decimal reference; independence not certified by porting |
| `docs/contracts/PROTOTYPE.md`, `docs/methodology/PROTOTYPE.md` | Intake contract and methodology claims retained for review |
| `docs/prototype/` | Original ZIP, provenance, hashes, instructions and validation limitations |

The nested `prototype/` fixture folders deliberately distinguish the intake
schema from the registered fixture schema enforced by `check_test_cases.py`.
These cases have not been registered as regulatory validation evidence. The
original assertions, constants and expected values are retained without repair.

## Mechanical changes

- Builder resolves the repository root as the parent of tools, reads the named
  template under src/workbook, and writes workbook and evidence to ignored
  build/. Existing output is still refused. Import membership is unchanged:
  src .bas files and TEST_Prototype, with ThisWorkbook code injected into the
  document module. The setup TEST_Harness/TEST_Examples are not imported.
- The reference script resolves the root two parents above tests/derivations
  and writes to tests/expected/prototype/expected.json. No arithmetic changed.
- VBA comments point to the relocated contract/methodology. Executable VBA
  statements and signatures are unchanged; the core and ThisWorkbook bytes
  are preserved before Git line-ending normalization.
- Start instructions use repository paths and build/ output. Validation notes
  point to the relocated evidence path. Intake documentation is explicitly
  marked unvalidated; original versions remain inside the ZIP.
- The source checker allows only the exact template path, with regression cases
  rejecting other names, locations and extensions. The API regression now checks
  the real facade source rather than assuming an empty source directory.
- API inventory lists CVA_Calculate, CVA_Discount and CVA_RiskWeight with their
  exact declarations. Module names, error ownership and dependency direction
  are unchanged. The architectural obligations still apply; the port does not
  certify the completeness of intake contracts or regulatory claims.
- Root and directory guides distinguish the earlier setup baseline from the
  prototype port. Changelog, provenance and the narrow .gitignore exception
  are included for review.

## Running and acceptance limits

On Windows desktop Excel follow [START-HERE.txt](START-HERE.txt) and run
`tools\Build-CVA.cmd` from a clean checkout. Output is
`build/K-CVA_Prototype-<sha7>.xlsm` and its record
`build/K-CVA_Prototype-<sha7>.build.txt`, which
`python tools/check_build_evidence.py` checks against the commit.
The builder retains the original numerical smoke assertions and records them
apart from the build steps. A successful operational build would not
constitute numerical acceptance for v0.2.0.
The macro-free template still contains its original package instructions;
use the repository instructions linked here for relocated paths.

The intake port (#180) was prepared without Excel. Since then the maintainer
has built the workbook and run the export and synchronisation scenarios in
Excel ([#181](https://github.com/danielep71/K-CVA/issues/181),
[#182](https://github.com/danielep71/K-CVA/issues/182);
[tested environments](../../INSTALLATION.md#tested-environments)), and the
v0.2.0 closeout repeats a build and synchronisation from a clean checkout
([closeout record](../evidence/v0.2.0-closeout.md)). None of these runs
validates a calculation. The manual workbook checks of the
[validation notes](VALIDATION.md) (input-change invalidation, table extension,
events, reopening) have not been recorded.

## Synchronising VBA with a workbook

The operator's guide, with prerequisites, source authority, how to tell a
stale workbook and how to update and roll back, is in
[INSTALLATION.md](../../INSTALLATION.md#building-and-synchronising-the-workbook).

The source tree stays authoritative. Three scripts move VBA between it and a
workbook of the "prototype" configuration of `tools/vba-projects.json`, on a
Windows host with desktop Excel, Git and Python 3.12 or later, and with
"Trust access to the VBA project object model" on; they change no security
setting.

- `tools\Export-KCVA-VBA.cmd -WorkbookPath <workbook>` opens the workbook
  read-only, exports every component with an `export-manifest.json` that
  binds it to the workbook's SHA-256, and reports, against the checked-out
  commit, the components added in the workbook, removed from it and changed
  (`RESULT=MATCH` or `DRIFT`). With `-WriteSource` it writes the changed
  components of the configuration into the source tree, in CRLF and ASCII,
  after refusing local changes to those files; it never writes an unlisted
  component, deletes a file or writes a change of letter case only.
- `tools\Sync-KCVA-VBA.cmd -WorkbookPath <workbook>` brings the workbook to
  the source of a clean checkout: it imports missing modules, replaces
  changed ones, replaces the code of the workbook's own document module from
  `ThisWorkbook.cls`, keeps modules that the configuration does not list
  (`-RemoveUnlisted` removes them) and leaves the sheets alone. It compiles,
  verifies the result against the source and saves only when something
  changed. A copy of the workbook is kept until the run succeeds, and the
  record `<stem>.vba-sync-<timestamp>.txt` beside the workbook names the
  source commit, the workbook's SHA-256 before and after and every change.
- `powershell -NoProfile -ExecutionPolicy Bypass -File tools\Test-KCVA-VbaSync.ps1`
  runs the acceptance scenarios of #182 in Excel (round trip, no-op,
  drift, recovery after a failure, wrong, open and read-only workbooks,
  write-back) and writes their evidence and `summary.txt` under
  `test-results\`.

Both scripts refuse, with exit code 2 and without changing anything, a
workbook that is open in Excel (its unsaved changes are not in the file) or
that lacks a sheet of the template or a VBA project. The export accepts a
read-only workbook, which it never writes; the synchronisation refuses one.
`tools/vba_sync.py` holds their comparison rules and is tested without Excel
by `tools/test_vba_sync.py`. Neither script changes a calculation; a workbook
synchronised from a commit computes what that commit computes.

## Changes after intake

The table above and [PORT_MANIFEST.json](PORT_MANIFEST.json) record the intake
port. They are not updated by later changes, so a file changed since then no
longer matches its ported hash there.

| Issue | File | Change |
| --- | --- | --- |
| #181 | `tools/Build-CVA.ps1`, `tools/Build-CVA.cmd` | Builds only from a clean checkout, from the components that `tools/vba-projects.json` lists, to an explicit `.xlsm` destination that is never replaced; replaces the code of ThisWorkbook, compiles, checks the README buttons, records every step with the source commit and file hashes in a `.build.txt` record, and removes a partial workbook. No formula changes |
| #182 | `tools/Export-KCVA-VBA.ps1`, `tools/Sync-KCVA-VBA.ps1`, their `.cmd` launchers, `tools/KCVA-Vba.psm1`, `tools/vba_sync.py`, `tools/Test-KCVA-VbaSync.ps1` | Export of a workbook's VBA with drift reporting and optional write-back, and synchronisation of a workbook from a clean checkout, as described in [Synchronising VBA with a workbook](#synchronising-vba-with-a-workbook). No formula changes |
| #183 | `tests/fixtures/prototype/README.md`, `tests/expected/prototype/README.md` | Label the intake fixtures unvalidated. The `prototype-layout` gate (`tools/check_prototype.py`) checks this record against the archive, keeps those fixtures and the intake records byte for byte, and checks `tools/vba-projects.json` and the tooling paths ([CI.md](../CI.md#prototype-layout)). No source or formula changes |
| #223 | `src/core/CORE_BACVA.bas` | Identifier lookups and duplicate checks sort each table once with `StrComp` in text mode and search it, instead of scanning rows; tables are passed `ByRef`. No formula, result or error message changes; see [identifier lookups](../../tests/README.md#identifier-lookups) for the evidence |
| #277 | `src/workbook/M_Main.bas`, `src/workbook/CVA_Template.xlsx`, `tools/Build-CVA.ps1` | The calculation date must be 2025-01-01 or later, with no upper bound while the [version applicability](../methodology/README.md#version-applicability) table registers none; the message and `Params!F7` say so. The build checks 2024-12-31 (refused with `vbObjectError + 2049`), 2025-01-01 and 2027-06-30 (both calculate the sample portfolio) in a `date-window` step, recorded under schema `k-cva-build/2`. No formula or result changes |
| #279 | `src/workbook/CVA_Template.xlsx`, `docs/methodology/PROTOTYPE.md` | `TestCatalogue!C3` and `README!D13` call the expected values `illustrative`, the [reference class](../methodology/TEST_CASES.md#reference-classes) of a value computed by the prototype's own script, instead of independent; `PROTOTYPE.md` gains a note on the class and keeps its retained sentence. Expected values, fixtures and `tests/derivations/prototype_reference.py` unchanged; no formula or result changes |
| #247 | `src/workbook/CVA_Template.xlsx`, `src/workbook/M_Main.bas`, `src/workbook/ThisWorkbook.cls`, `tools/vba-projects.json` | Cover and Home added, README rewritten as the reference sheet at the end, sheets in the order and tab colours of the [layout contract](../workbook/README.md); `InstallButtons` places the four buttons on Home, unprotecting and protecting it again; `ShowCoverNotice` hides the Cover's macro notice on open and after a save and shows it before a save, keeping the Saved flag. No formula or result changes |
