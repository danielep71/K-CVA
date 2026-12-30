"""Positive and negative build records for check_build_evidence.py.

Each test builds a small Git repository in a temporary directory, with a
manifest, a template and VBA components, and writes build records in the
format of tools/Build-CVA.ps1 (its "The record" and "Outcome" sections).
The records are synthetic: no workbook was built and Excel is not run.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import check_build_evidence
from check_build_evidence import BUILD_STEPS, LAYOUTS, PROTOTYPE_STEPS, RUN_ORDER, SCHEMA, check, checkout_sha256

MANIFEST = {
    "schema_version": 1,
    "configurations": {
        "prototype": {
            "template": "src/workbook/Template.xlsx",
            "modules": ["src/core/CORE_A.bas", "tests/modules/TEST_A.bas"],
            "document_modules": ["src/workbook/ThisWorkbook.cls"],
        },
    },
}
FILES = {
    "src/workbook/Template.xlsx": b"PK\x03\x04 not a real workbook",
    "src/core/CORE_A.bas": b'Attribute VB_Name = "CORE_A"\nOption Explicit\n',
    "tests/modules/TEST_A.bas": b'Attribute VB_Name = "TEST_A"\nOption Explicit\n',
    "src/workbook/ThisWorkbook.cls": b'Attribute VB_Name = "ThisWorkbook"\nOption Explicit\n',
}
KINDS = [("manifest", "tools/vba-projects.json"), ("template", "src/workbook/Template.xlsx"),
         ("module", "src/core/CORE_A.bas"), ("module", "tests/modules/TEST_A.bas"),
         ("document", "src/workbook/ThisWorkbook.cls")]
DETAILS = {
    "buttons": "4 buttons on README call RunCVA, ValidateInputs, ClearOutputs, RunPrototypeTests",
    "prototype-assertions": "22/22 TestCatalogue rows PASS",
    "date-window": "3/3 calculation dates as expected: 2024-12-31 refused with error -2147219455, "
                   "2025-01-01 calculated, 2027-06-30 calculated",
    "demo": "Results!E10=553046.965386535; expected 553046.965386535 within 1E-06",
}


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True,
                          text=True).stdout.strip()


class Fixture:
    """A committed repository holding the manifest and the files it lists."""

    def __init__(self, root: Path) -> None:
        self.root = root
        git(root, "init", "-q")
        files = {**FILES, "tools/vba-projects.json": json.dumps(MANIFEST).encode()}
        for path, data in files.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(data)
        git(root, "add", "-A")
        git(root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-q", "-m", "fixture")
        self.commit = git(root, "rev-parse", "HEAD")

    def commit_script(self, schema: str) -> None:
        """Commit a tools/Build-CVA.ps1 that writes the schema, as the real one does."""
        script = self.root / "tools" / "Build-CVA.ps1"
        script.write_text(f"$lines.Add('schema={schema}')\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-q", "-m", "script")
        self.commit = git(self.root, "rev-parse", "HEAD")

    def lines(self, fail: str = "", simulated: str = "none", schema: str = SCHEMA) -> list[str]:
        """A record as Build-CVA.ps1 writes it; fail names the step that failed."""
        layout = LAYOUTS[schema]
        build_steps, prototype_steps, run_order = layout.build, layout.prototype, layout.run_order
        lines = [f"schema={schema}", "built_at=2026-12-09T10:00:00+01:00",
                 f"source_commit={self.commit}", "source_clean=yes",
                 "configuration=prototype",
                 "destination=C:\\Work\\k-cva\\build\\K-CVA_Prototype-0000000.xlsm",
                 f"simulated_failure={simulated}"]
        for kind, path in KINDS:
            data = (self.root / path).read_bytes()
            lines.append(f"file={path}; kind={kind}; blob={git(self.root, 'hash-object', path)}; "
                         f"sha256={checkout_sha256(path, data)}")
        lines += ["excel_build=16.0.19328.20000", "excel_bitness=x64",
                  "excel_os=Windows (64-bit) NT 10.00",
                  "windows=Windows 11 Pro, version 24H2, OS build 26100.4061"]
        stop = run_order.index(fail) if fail else len(run_order)
        results = {name: ("PASS" if index < stop else "FAIL" if index == stop else "NOT_RUN")
                   for index, name in enumerate(run_order)}
        for name in build_steps + prototype_steps:
            group = "prototype-check" if name in prototype_steps else "build"
            line = f"step={name}; group={group}; result={results[name]}"
            if results[name] == "PASS" and name in DETAILS:
                line += f"; detail={DETAILS[name]}"
            lines.append(line)
        build = "PASS" if all(results[name] == "PASS" for name in build_steps) else "FAIL"
        checks = "PASS" if all(results[name] == "PASS" for name in prototype_steps) else "FAIL"
        lines += [f"build={build}",
                  f"prototype_checks={checks}; note=smoke checks kept from the prototype, "
                  "not numerical validation or certification"]
        if fail:
            lines += [f"failed_step={fail}", f"failure=Step {fail} failed.", "workbook=removed",
                      "outcome=FAIL"]
        else:
            lines += ["workbook=kept", "outcome=PASS"]
        return lines

    def findings(self, lines: list[str]) -> list[str]:
        path = self.root / "record.build.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return check(self.root, self.commit, path)


def replace(lines: list[str], prefix: str, new: str | None) -> list[str]:
    """lines with the one line that starts with prefix replaced, or removed if new is None."""
    matches = [index for index, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1, (prefix, matches)
    changed = list(lines)
    if new is None:
        del changed[matches[0]]
    else:
        changed[matches[0]] = new
    return changed


class BuildRecordTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.fixture = Fixture(Path(directory.name))

    def assertFinding(self, lines: list[str], fragment: str) -> None:
        findings = self.fixture.findings(lines)
        self.assertTrue(any(fragment in finding for finding in findings),
                        f"{fragment!r} not in {findings}")

    def test_passed_build_is_consistent(self) -> None:
        self.assertEqual(self.fixture.findings(self.fixture.lines()), [])

    def test_failure_at_each_step_is_consistent(self) -> None:
        for step in RUN_ORDER:
            with self.subTest(step=step):
                self.assertEqual(self.fixture.findings(self.fixture.lines(fail=step)), [])
                self.assertEqual(self.fixture.findings(self.fixture.lines(step, step)), [])

    def test_source_identity(self) -> None:
        lines = self.fixture.lines()
        self.assertFinding(replace(lines, "source_commit=", "source_commit=" + "0" * 40),
                           "source_commit is")
        self.assertFinding(replace(lines, "source_clean=", "source_clean=no"),
                           "clean checkout")
        self.assertFinding(replace(lines, "schema=", "schema=k-cva-build/0"), "schema is")
        self.assertFinding(replace(lines, "configuration=", "configuration=production"),
                           "no configuration 'production'")

    def test_files_must_match_the_configuration(self) -> None:
        lines = self.fixture.lines()
        module = next(line for line in lines if line.startswith("file=src/core/CORE_A.bas"))
        self.assertFinding(replace(lines, "file=src/core/CORE_A.bas", None),
                           "missing src/core/CORE_A.bas")
        extra = list(lines)
        extra.insert(lines.index(module) + 1, module.replace("CORE_A", "CORE_B"))
        self.assertFinding(extra, "not in the configuration src/core/CORE_B.bas")
        swapped = list(lines)
        first, second = swapped.index(module), swapped.index(module) + 1
        swapped[first], swapped[second] = swapped[second], swapped[first]
        self.assertFinding(swapped, "out of order")
        blob = module.split("blob=")[1].split(";")[0]
        self.assertFinding(replace(lines, module, module.replace(blob, "f" * 40)),
                           "src/core/CORE_A.bas: blob")
        sha = module.split("sha256=")[1]
        self.assertFinding(replace(lines, module, module.replace(sha, "ABC")),
                           "src/core/CORE_A.bas: sha256 ABC is not")
        # A well-formed but wrong digest, and the digest of the LF bytes that
        # Git stores instead of the CRLF bytes a checkout holds
        template = next(line for line in lines if line.startswith("file=src/workbook/Template.xlsx"))
        self.assertFinding(replace(lines, template, template.split("sha256=")[0] + "sha256=" + "0" * 64),
                           "src/workbook/Template.xlsx: sha256 " + "0" * 64)
        stored = hashlib.sha256(FILES["src/core/CORE_A.bas"]).hexdigest()
        self.assertFinding(replace(lines, module, module.replace(sha, stored)),
                           f"src/core/CORE_A.bas: sha256 {stored} is not")

    def test_checkout_sha256_follows_the_attributes(self) -> None:
        lf, crlf = b"Option Explicit\nSub A()\nEnd Sub\n", b"Option Explicit\r\nSub A()\r\nEnd Sub\r\n"
        self.assertEqual(checkout_sha256("src/core/X.bas", lf), hashlib.sha256(crlf).hexdigest())
        self.assertEqual(checkout_sha256("src/core/X.bas", crlf), hashlib.sha256(crlf).hexdigest())
        self.assertEqual(checkout_sha256("src/workbook/ThisWorkbook.cls", lf), hashlib.sha256(crlf).hexdigest())
        self.assertEqual(checkout_sha256("tools/vba-projects.json", lf), hashlib.sha256(lf).hexdigest())
        self.assertEqual(checkout_sha256("src/workbook/T.xlsx", b"PK\r\n\x00\n"),
                         hashlib.sha256(b"PK\r\n\x00\n").hexdigest())

    def test_steps_must_be_complete_and_in_order(self) -> None:
        lines = self.fixture.lines()
        self.assertFinding(replace(lines, "step=compile;", None), "the steps are")
        self.assertFinding(replace(lines, "step=compile;", "step=compile; group=build; result=NOT_RUN"),
                           "although no step failed: compile")
        self.assertFinding(replace(lines, "step=demo;", "step=demo; group=build; result=PASS; "
                                   "detail=x"), "step demo: group")
        self.assertFinding(replace(lines, "step=save;", "step=save; group=build; result=DONE"),
                           "is not one of")

    def test_nothing_runs_after_a_failure(self) -> None:
        lines = self.fixture.lines(fail="import")
        self.assertFinding(replace(lines, "step=compile;", "step=compile; group=build; result=PASS"),
                           "after the failed step import: compile")
        self.assertFinding(replace(lines, "step=compile;", "step=compile; group=build; result=FAIL"),
                           "more than one step failed")

    def test_outcome_lines_must_agree_with_the_steps(self) -> None:
        passed = self.fixture.lines()
        self.assertFinding(replace(passed, "outcome=", "outcome=FAIL"), "outcome is 'FAIL'")
        self.assertFinding(replace(passed, "build=", "build=FAIL"), "build is 'FAIL'")
        self.assertFinding(replace(passed, "prototype_checks=", "prototype_checks=FAIL"),
                           "prototype_checks is")
        self.assertFinding(replace(passed, "workbook=", "workbook=removed"), "workbook='removed'")
        self.assertFinding(replace(passed, "simulated_failure=", "simulated_failure=save"),
                           "simulated_failure='save'")
        failed = self.fixture.lines(fail="demo")
        self.assertFinding(replace(failed, "outcome=", "outcome=PASS"), "outcome is 'PASS'")
        self.assertFinding(replace(failed, "failed_step=", "failed_step=save"),
                           "failed_step is 'save'")
        self.assertFinding(replace(failed, "workbook=", "workbook=kept"),
                           "left its workbook")
        self.assertFinding(replace(failed, "failure=", None), "does not say why")
        self.assertFinding(replace(failed, "simulated_failure=", "simulated_failure=compile"),
                           "simulated_failure is compile, but demo failed")

    def test_prototype_assertions_must_all_pass(self) -> None:
        lines = self.fixture.lines()
        step = next(line for line in lines if line.startswith("step=prototype-assertions;"))
        self.assertFinding(replace(lines, step, step.replace("22/22", "21/22")),
                           "prototype-assertions passed with detail")

    def test_date_window_must_check_every_date(self) -> None:
        lines = self.fixture.lines()
        step = next(line for line in lines if line.startswith("step=date-window;"))
        self.assertFinding(replace(lines, step, step.replace("3/3", "2/3")),
                           "date-window passed with detail")
        self.assertFinding(replace(lines, step, step.split("; detail=")[0]),
                           "date-window passed with detail ''")
        self.assertFinding(replace(lines, "step=date-window;", None), "the steps are")

    def test_each_schema_has_its_own_steps(self) -> None:
        self.assertEqual(SCHEMA, "k-cva-build/2")
        self.assertEqual(PROTOTYPE_STEPS, ("prototype-assertions", "date-window", "demo"))
        self.assertEqual(RUN_ORDER[-4:], ("prototype-assertions", "date-window", "demo", "save"))
        self.assertNotIn("date-window", BUILD_STEPS)
        # Records written before #277 keep passing against the commits that wrote them
        old = self.fixture.lines(schema="k-cva-build/1")
        self.assertFalse(any(line.startswith("step=date-window;") for line in old))
        self.assertEqual(self.fixture.findings(old), [])
        for step in LAYOUTS["k-cva-build/1"].run_order:
            with self.subTest(step=step):
                self.assertEqual(self.fixture.findings(
                    self.fixture.lines(fail=step, schema="k-cva-build/1")), [])
        # A schema 1 record that lists the date-window check, or a schema 2 record without it
        self.assertFinding(replace(self.fixture.lines(), "schema=", "schema=k-cva-build/1"),
                           "the steps are")
        self.assertFinding(replace(old, "schema=", "schema=k-cva-build/2"), "the steps are")

    def test_schema_must_be_the_one_the_script_writes(self) -> None:
        self.fixture.commit_script("k-cva-build/1")
        self.assertEqual(self.fixture.findings(self.fixture.lines(schema="k-cva-build/1")), [])
        self.assertFinding(self.fixture.lines(),
                           "schema is k-cva-build/2, but tools/Build-CVA.ps1 at")
        self.fixture.commit_script("k-cva-build/2")
        self.assertEqual(self.fixture.findings(self.fixture.lines()), [])
        self.assertFinding(self.fixture.lines(schema="k-cva-build/1"),
                           "schema is k-cva-build/1, but tools/Build-CVA.ps1 at")

    def test_required_fields_and_host(self) -> None:
        lines = self.fixture.lines()
        self.assertFinding(replace(lines, "windows=", None), "windows is missing")
        self.assertFinding(replace(lines, "excel_build=", "excel_build="),
                           "excel_build is empty although Excel started")
        self.assertFinding([*lines, "outcome=PASS"], "repeats outcome")
        self.assertFinding([*lines, "no separator"], "is not name=value")

    def test_main_reports_and_sets_the_exit_code(self) -> None:
        root = self.fixture.root
        path = root / "record.build.txt"
        path.write_text("\n".join(self.fixture.lines()) + "\n", encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check_build_evidence.main([str(path), "--root", str(root)]), 0)
        self.assertIn("build-record: PASS", output.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_build_evidence.main(
                [str(path), "--root", str(root), "--commit", "f" * 40]), 1)
        path.write_text("\n".join(replace(self.fixture.lines(), "build=", "build=FAIL")) + "\n",
                        encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check_build_evidence.main([str(path), "--root", str(root)]), 1)
        self.assertIn("build-record: FAIL", output.getvalue())


if __name__ == "__main__":
    unittest.main()
