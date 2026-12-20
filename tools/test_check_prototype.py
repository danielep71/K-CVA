"""Valid and invalid fixtures for the prototype-layout gate (tools/check_prototype.py).

Each fixture is a throw-away Git repository with this repository's
.gitignore and .gitattributes, a synthetic intake archive, its port record,
a VBA project manifest and Windows launchers. The archive members and
components are fixtures for the checks only: no calculation, product or
regulatory value is implied by them.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import check_prototype
from vba_lexer import Finding

ROOT = Path(__file__).resolve().parents[1]

CORE = ('Attribute VB_Name = "CORE_Sample"\nOption Explicit\nOption Private Module\n\n'
        "Public Function Twice(ByVal Value As Double) As Double\n    Twice = 2 * Value\n"
        "End Function\n")
MAIN = ('Attribute VB_Name = "M_Main"\nOption Explicit\n\n'
        "Public Sub RunSample()\n    ' calls the core\nEnd Sub\n\n"
        "Sub ClearSample()\nEnd Sub\n\nPrivate Sub Hidden()\nEnd Sub\n")
TESTS = ('Attribute VB_Name = "TEST_Sample"\nOption Explicit\nOption Private Module\n\n'
         "Public Sub RunSampleTests()\nEnd Sub\n")
DOCUMENT = ("VERSION 1.0 CLASS\nBEGIN\n  MultiUse = -1  'True\nEND\n"
            'Attribute VB_Name = "ThisWorkbook"\nOption Explicit\n')
TEMPLATE = b"PK\x03\x04 synthetic template bytes"
CASES = b'[{"case": "Sample", "expected": 1.5}]\n'
EXPECTED = b'{"Sample": 1.5}\n'
LAUNCHER = ('@echo off\r\nset "SCRIPT=%~dp0Build-Sample.ps1"\r\n'
            'powershell.exe -NoProfile -File "%SCRIPT%" %*\r\n')
SCRIPT = ("# Builds the sample; tools\\Build-Sample.cmd starts it.\r\n"
          "# Adapted from K-OTHER (tools/Other-Tool.ps1); see NOTICE.md.\r\n"
          "Import-Module (Join-Path $PSScriptRoot 'Sample.psm1')\r\n"
          "$manifest = 'tools/vba-projects.json'\r\n")
LABEL = "# Intake cases\n\nThese intake files are unvalidated.\n"

# Archive member -> (destination, kept byte for byte)
PORT = {
    "src/core/CORE_Sample.bas": ("src/core/CORE_Sample.bas", False),
    "CVA_Template.xlsx": ("src/workbook/CVA_Template.xlsx", True),
    "tests/cases.json": ("tests/fixtures/prototype/cases.json", True),
    "tests/expected.json": ("tests/expected/prototype/expected.json", True),
    "LICENSE": ("docs/prototype/LICENSE", True),
    "SHA256.json": ("docs/prototype/INTAKE_SHA256.json", True),
}
CONFIGURATION: dict[str, Any] = {
    "template": "src/workbook/CVA_Template.xlsx",
    "modules": ["src/core/CORE_Sample.bas", "src/workbook/M_Main.bas",
                "tests/modules/TEST_Sample.bas"],
    "document_modules": ["src/workbook/ThisWorkbook.cls"],
    "buttons": {"sheet": "README", "name_prefix": "Sample_",
                "macros": ["RunSample", "ClearSample", "RunSampleTests"]},
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def crlf(text: str) -> bytes:
    return text.replace("\n", "\r\n").encode("ascii")


class Fixture:
    """The files of a valid repository; tests change them before writing it."""

    def __init__(self) -> None:
        ported_core = crlf(CORE)
        original_core = ported_core + b"' original comment\r\n"
        self.members: dict[str, bytes] = {
            "src/core/CORE_Sample.bas": original_core,
            "CVA_Template.xlsx": TEMPLATE,
            "tests/cases.json": CASES,
            "tests/expected.json": EXPECTED,
            "LICENSE": b"Synthetic licence text\n",
        }
        intake = {name: sha256(data) for name, data in self.members.items()}
        self.members["SHA256.json"] = (json.dumps(intake, indent=2) + "\n").encode()
        self.files: dict[str, bytes] = {
            "src/core/CORE_Sample.bas": ported_core,
            "src/workbook/M_Main.bas": crlf(MAIN),
            "src/workbook/ThisWorkbook.cls": crlf(DOCUMENT),
            "tests/modules/TEST_Sample.bas": crlf(TESTS),
            "tests/fixtures/prototype/README.md": LABEL.encode(),
            "tests/expected/prototype/README.md": LABEL.encode(),
            "tools/Build-Sample.cmd": LAUNCHER.encode(),
            "tools/Build-Sample.ps1": SCRIPT.encode(),
            "tools/Sample.psm1": b"# module\r\n",
        }
        for member, (destination, _) in PORT.items():
            if destination not in self.files:
                self.files[destination] = self.members[member]
        self.entries = [{"source": member, "destination": destination,
                         "source_sha256": sha256(self.members[member]),
                         "ported_sha256": sha256(self.members[member]) if kept
                         else sha256(self.files[destination].replace(b"\r\n", b"\n")),
                         "byte_identical": kept}
                        for member, (destination, kept) in PORT.items()]
        self.projects: dict[str, Any] = {"schema_version": 1,
                                         "configurations": {"prototype":
                                                            json.loads(json.dumps(CONFIGURATION))}}
        self.gitignore = (ROOT / ".gitignore").read_bytes()

    def archive(self) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, data in self.members.items():
                archive.writestr("K-CVA-Prototype/" + name, data)
        return buffer.getvalue()

    @contextlib.contextmanager
    def repository(self) -> Iterator[Path]:
        with tempfile.TemporaryDirectory(prefix="prototype-check-") as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            shutil.copyfile(ROOT / ".gitattributes", root / ".gitattributes")
            archive = self.archive()
            files = dict(self.files)
            files[".gitignore"] = self.gitignore
            files[check_prototype.ARCHIVE] = archive
            files.setdefault(check_prototype.PORT_MANIFEST, json.dumps(
                {"archive_sha256": sha256(archive), "files": self.entries}, indent=2).encode())
            files.setdefault(check_prototype.PROJECTS, json.dumps(self.projects).encode())
            for relative, data in files.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            subprocess.run(["git", "-C", str(root), "-c", "core.autocrlf=false", "-c",
                            "core.safecrlf=false", "add", "--all"], check=True)
            yield root

    def findings(self) -> list[str]:
        with self.repository() as root:
            return [str(finding) for finding in check_prototype.check(root)[0]]


def failing(test: unittest.TestCase, change: Callable[[Fixture], None], *expected: str) -> None:
    fixture = Fixture()
    change(fixture)
    findings = fixture.findings()
    test.assertTrue(findings, "the change was not detected")
    for text in expected:
        test.assertTrue(any(text in finding for finding in findings),
                        f"{text!r} not in {findings}")


class ValidTests(unittest.TestCase):
    def test_valid_repository_passes(self) -> None:
        self.assertEqual(Fixture().findings(), [])

    def test_counts(self) -> None:
        with Fixture().repository() as root:
            _, ported, configurations, scripts = check_prototype.check(root)
        self.assertEqual((ported, configurations, scripts), (6, 1, 3))

    def test_frozen_text_with_crlf_passes(self) -> None:
        # A Windows checkout may hold the LF-stored fixtures with CRLF.
        fixture = Fixture()
        fixture.files["docs/prototype/LICENSE"] = b"Synthetic licence text\r\n"
        self.assertEqual(fixture.findings(), [])

    def test_gate_reports_that_nothing_ran(self) -> None:
        with Fixture().repository() as root:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = check_prototype.main(["--root", str(root)])
        self.assertEqual(code, 0)
        self.assertIn("prototype-layout: PASS", output.getvalue())
        self.assertIn("nothing compiled or run", output.getvalue())


class PathResolutionTests(unittest.TestCase):
    def test_paths_must_be_repository_relative(self) -> None:
        for bad in ("/src/core/CORE_Sample.bas", "src\\core\\CORE_Sample.bas",
                    "C:/src/core/CORE_Sample.bas", "src/../src/core/CORE_Sample.bas",
                    "src//core/CORE_Sample.bas", "./src/core/CORE_Sample.bas", "", 7):
            with self.subTest(path=bad):
                findings: list[Finding] = []
                self.assertIsNone(check_prototype.repository_path(bad, "here", findings))
                self.assertEqual(len(findings), 1)

    def test_relative_path_is_kept(self) -> None:
        findings: list[Finding] = []
        self.assertEqual(check_prototype.repository_path("src/core/CORE_Sample.bas", "here",
                                                         findings), "src/core/CORE_Sample.bas")
        self.assertEqual(findings, [])

    def test_module_path_with_backslashes_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.projects["configurations"]["prototype"]["modules"][0] = \
                "src\\core\\CORE_Sample.bas"
        failing(self, change, "is not a repository-relative path",
                "src/core/CORE_Sample.bas: is in no configuration")

    def test_untracked_destination_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.entries[0]["destination"] = "src/core/CORE_Missing.bas"
        failing(self, change, "src/core/CORE_Missing.bas is not tracked by Git")


class PortTests(unittest.TestCase):
    def test_archive_hash_mismatch_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files[check_prototype.PORT_MANIFEST] = json.dumps(
                {"archive_sha256": "0" * 64, "files": fixture.entries}).encode()
        failing(self, change, "archive_sha256 differs")

    def test_unreadable_manifest_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files[check_prototype.PORT_MANIFEST] = b"{not json"
        failing(self, change, "cannot be read as JSON")

    def test_member_without_destination_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.entries.pop()
        failing(self, change, "SHA256.json has no destination")

    def test_source_hash_mismatch_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.entries[0]["source_sha256"] = "0" * 64
        failing(self, change, "source_sha256 of src/core/CORE_Sample.bas differs")

    def test_source_not_in_archive_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.entries[0]["source"] = "src/core/CORE_Other.bas"
        failing(self, change, "source src/core/CORE_Other.bas is not in the archive",
                "src/core/CORE_Sample.bas has no destination")

    def test_duplicate_destination_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.entries[4]["destination"] = fixture.entries[5]["destination"]
        failing(self, change, "docs/prototype/INTAKE_SHA256.json is listed twice")

    def test_inconsistent_byte_identical_flag_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.entries[0]["byte_identical"] = True
        failing(self, change, "byte_identical, but its two hashes differ")

    def test_missing_key_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            del fixture.entries[0]["ported_sha256"]
        failing(self, change, "must have exactly the keys")

    def test_regenerated_expected_values_fail(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["tests/expected/prototype/expected.json"] = b'{"Sample": 1.6}\n'
        failing(self, change, "tests/expected/prototype/expected.json: differs from the "
                              "archive member tests/expected.json")

    def test_changed_intake_record_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["docs/prototype/LICENSE"] = b"Edited licence text\n"
        failing(self, change, "docs/prototype/LICENSE: differs from the archive member")

    def test_changed_source_template_is_left_to_the_projects(self) -> None:
        # The template is a source file outside the frozen intake records.
        fixture = Fixture()
        fixture.files["src/workbook/CVA_Template.xlsx"] = TEMPLATE + b" restyled"
        self.assertEqual(fixture.findings(), [])

    def test_intake_hash_list_mismatch_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            intake = json.loads(fixture.members["SHA256.json"])
            intake["LICENSE"] = "0" * 64
            intake["EXTRA.md"] = "0" * 64
            fixture.members["SHA256.json"] = json.dumps(intake).encode()
            fixture.files["docs/prototype/INTAKE_SHA256.json"] = fixture.members["SHA256.json"]
            fixture.entries[5]["source_sha256"] = fixture.entries[5]["ported_sha256"] = \
                sha256(fixture.members["SHA256.json"])
        failing(self, change, "LICENSE: its hash differs from the archive's",
                "lists EXTRA.md, which the archive lacks")

    def test_extra_file_in_fixture_folder_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["tests/fixtures/prototype/more.json"] = b"[]\n"
        failing(self, change, "tests/fixtures/prototype/more.json: only the intake fixtures")

    def test_missing_label_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            del fixture.files["tests/expected/prototype/README.md"]
        failing(self, change, "tests/expected/prototype/README.md: missing")

    def test_label_must_say_unvalidated(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["tests/fixtures/prototype/README.md"] = b"# Validated cases\n"
        failing(self, change, "must label the intake fixtures unvalidated")


class SourceSelectionTests(unittest.TestCase):
    def configuration(self, fixture: Fixture) -> dict[str, Any]:
        selected: dict[str, Any] = fixture.projects["configurations"]["prototype"]
        return selected

    def test_component_in_no_configuration_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["src/modules/CVA_Extra.bas"] = crlf('Attribute VB_Name = "CVA_Extra"\n')
        failing(self, change, "src/modules/CVA_Extra.bas: is in no configuration")

    def test_module_outside_its_homes_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["examples/modules/ExampleSample.bas"] = crlf(
                'Attribute VB_Name = "ExampleSample"\n')
            self.configuration(fixture)["modules"].append("examples/modules/ExampleSample.bas")
        failing(self, change, "must be a .bas file in src/core/")

    def test_document_module_must_be_a_workbook_class(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["document_modules"].append("src/core/CORE_Sample.bas")
        failing(self, change, "document_modules: src/core/CORE_Sample.bas must be a .cls file")

    def test_untracked_module_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["modules"].append("src/modules/CVA_Missing.bas")
        failing(self, change, "src/modules/CVA_Missing.bas is not tracked by Git")

    def test_module_listed_twice_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["modules"].append("src/core/CORE_Sample.bas")
        failing(self, change, "src/core/CORE_Sample.bas is listed twice")

    def test_shared_vb_name_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["tests/modules/TEST_Sample.bas"] = crlf(TESTS.replace(
                "TEST_Sample", "m_main"))
        failing(self, change, "share the VB_Name m_main")

    def test_template_must_be_the_approved_one(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["template"] = "src/workbook/Other.xlsx"
        failing(self, change, "is not the approved source template")

    def test_no_module_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["modules"] = []
        failing(self, change, "lists no module")

    def test_private_or_missing_button_macro_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["buttons"]["macros"] += ["Hidden", "Absent"]
        failing(self, change, "button macro 'Hidden' is not a public Sub",
                "button macro 'Absent' is not a public Sub")

    def test_commented_macro_does_not_count(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["src/workbook/M_Main.bas"] = crlf(MAIN.replace(
                "Sub ClearSample()", "' Sub ClearSample()"))
        failing(self, change, "button macro 'ClearSample' is not a public Sub")

    def test_button_macro_in_unlisted_module_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["modules"].remove("tests/modules/TEST_Sample.bas")
        failing(self, change, "button macro 'RunSampleTests' is not a public Sub")

    def test_malformed_buttons_fail(self) -> None:
        def change(fixture: Fixture) -> None:
            self.configuration(fixture)["buttons"] = {"sheet": "", "macros": "RunSample"}
        failing(self, change, "buttons must have a sheet")

    def test_wrong_schema_version_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.projects["schema_version"] = 2
        failing(self, change, "must have schema_version 1")


class PackagingTests(unittest.TestCase):
    def test_launcher_of_another_script_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["tools/Build-Sample.cmd"] = LAUNCHER.replace(
                "Build-Sample.ps1", "Other.ps1").encode()
        failing(self, change, 'tools/Build-Sample.cmd: must start its own script once',
                "names tools\\Other.ps1, which is not tracked")

    def test_launcher_without_script_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            del fixture.files["tools/Build-Sample.ps1"]
        failing(self, change, "tools/Build-Sample.cmd: names tools\\Build-Sample.ps1")

    def test_untracked_tool_path_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.files["tools/Build-Sample.ps1"] = (SCRIPT + "& python tools\\missing.py\r\n"
                                                       ).encode()
        failing(self, change, "names tools\\missing.py, which is not tracked")

    def test_untracked_module_import_fails(self) -> None:
        def change(fixture: Fixture) -> None:
            del fixture.files["tools/Sample.psm1"]
        failing(self, change, "names tools\\Sample.psm1, which is not tracked")

    def test_attribution_line_is_exempt(self) -> None:
        fixture = Fixture()
        self.assertIn("tools/Other-Tool.ps1", SCRIPT)
        self.assertEqual(fixture.findings(), [])

    def test_build_output_must_be_ignored(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.gitignore = fixture.gitignore.replace(b"/build/\n", b"").replace(
                b"*.xlsm\n", b"")
        failing(self, change, "must ignore the build output build/K-CVA.xlsm")

    def test_source_template_must_not_be_ignored(self) -> None:
        def change(fixture: Fixture) -> None:
            fixture.gitignore = fixture.gitignore.replace(b"!/src/workbook/CVA_Template.xlsx\n",
                                                          b"")
        # An ignored template is not staged either, so it is also reported untracked.
        failing(self, change, "must not ignore the source template",
                "src/workbook/CVA_Template.xlsx is not tracked by Git")


class RepositoryTests(unittest.TestCase):
    def test_this_repository_passes(self) -> None:
        findings, ported, configurations, _ = check_prototype.check(ROOT)
        self.assertEqual([str(finding) for finding in findings], [])
        self.assertGreater(ported, 0)
        self.assertGreater(configurations, 0)


if __name__ == "__main__":
    unittest.main()
