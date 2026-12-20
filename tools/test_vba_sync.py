"""Fixtures for vba_sync.py: synchronisation plans, verification and drift.

Each test builds a small Git repository in a temporary directory, with a
manifest, a template and VBA components, and export folders in the format
that tools/Export-KCVA-VBA.ps1 writes (export-manifest.json). The exports and
workbooks are synthetic: Excel is not run.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import vba_sync
from vba_sync import CLASS, DOCUMENT, STANDARD, Refused

SHEETS = ["README", "Params", "Results"]
MANIFEST = {
    "schema_version": 1,
    "configurations": {
        "prototype": {
            "template": "src/workbook/Template.xlsx",
            "modules": ["src/core/CORE_A.bas", "src/classes/Shape.cls", "tests/modules/TEST_A.bas"],
            "document_modules": ["src/workbook/ThisWorkbook.cls"],
        },
    },
}
CORE_A = 'Attribute VB_Name = "CORE_A"\nOption Explicit\n\nPublic Function Twice(ByVal X As Double) As Double\n' \
         '    Twice = 2 * X \' "doubled"\nEnd Function\n'
SHAPE = 'VERSION 1.0 CLASS\nBEGIN\n  MultiUse = -1  \'True\nEND\nAttribute VB_Name = "Shape"\n' \
        'Attribute VB_GlobalNameSpace = False\nAttribute VB_Creatable = False\n' \
        'Attribute VB_PredeclaredId = False\nAttribute VB_Exposed = False\nOption Explicit\n' \
        'Public Area As Double\n'
TEST_A = 'Attribute VB_Name = "TEST_A"\nOption Explicit\nOption Private Module\n\nPublic Sub Run()\n' \
         '    Debug.Print CORE_A.Twice(2)\nEnd Sub\n'
THIS_WORKBOOK = 'VERSION 1.0 CLASS\nBEGIN\n  MultiUse = -1\nEND\nAttribute VB_Name = "ThisWorkbook"\n' \
                'Attribute VB_PredeclaredId = True\nOption Explicit\n' \
                "' Invalidate results on edits.\nPrivate Sub Workbook_Open()\nEnd Sub\n"
# The header Excel writes when it exports a workbook's document module
DOCUMENT_HEADER = 'VERSION 1.0 CLASS\nBEGIN\n  MultiUse = -1  \'True\nEND\nAttribute VB_Name = "{name}"\n' \
                  'Attribute VB_Base = "0{{00020819-0000-0000-C000-000000000046}}"\n' \
                  'Attribute VB_GlobalNameSpace = False\nAttribute VB_Creatable = False\n' \
                  'Attribute VB_PredeclaredId = True\nAttribute VB_Exposed = True\n' \
                  'Attribute VB_TemplateDerived = False\nAttribute VB_Customizable = True\n'
CODE_NAME = "QuestaCartella_di_lavoro"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True,
                          text=True).stdout.strip()


def workbook_bytes(sheets: list[str], vba: bool = True) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        entries = "".join(f'<sheet name="{name.replace("&", "&amp;")}" sheetId="{index}" r:id="rId{index}"/>'
                          for index, name in enumerate(sheets, 1))
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="main"><sheets>{entries}</sheets></workbook>')
        if vba:
            archive.writestr("xl/vbaProject.bin", b"\xd0\xcf\x11\xe0 project")
    return buffer.getvalue()


def body(source: str) -> str:
    """The code of a document module source, after its header."""
    return source.split('Attribute VB_PredeclaredId = True\n', 1)[1]


class Fixture:
    """A committed repository holding the manifest and the files it lists."""

    def __init__(self, root: Path) -> None:
        self.root = root
        git(root, "init", "-q")
        git(root, "config", "user.email", "fixture@example.invalid")
        git(root, "config", "user.name", "Fixture")
        files = {"tools/vba-projects.json": json.dumps(MANIFEST).encode(),
                 "src/workbook/Template.xlsx": workbook_bytes(SHEETS, vba=False),
                 "src/core/CORE_A.bas": CORE_A.encode(), "src/classes/Shape.cls": SHAPE.encode(),
                 "tests/modules/TEST_A.bas": TEST_A.encode(),
                 "src/workbook/ThisWorkbook.cls": THIS_WORKBOOK.encode()}
        for path, data in files.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(data)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "fixture")
        self.commit = git(root, "rev-parse", "HEAD")
        self.workbook = root / "build" / "Book.xlsm"
        self.workbook.parent.mkdir()
        self.workbook.write_bytes(workbook_bytes([*SHEETS, "Notes"]))

    def sources(self) -> dict[str, vba_sync.Source]:
        return vba_sync.sources(self.root, self.commit, "prototype")

    def components(self) -> list[tuple[str, int, str]]:
        """The components of a workbook built from the fixture, as Excel exports them."""
        return [("CORE_A", STANDARD, CORE_A), ("Shape", CLASS, SHAPE), ("TEST_A", STANDARD, TEST_A),
                (CODE_NAME, DOCUMENT, DOCUMENT_HEADER.format(name=CODE_NAME) + body(THIS_WORKBOOK)),
                ("Foglio1", DOCUMENT, DOCUMENT_HEADER.format(name="Foglio1") + "Option Explicit\n")]

    def export(self, name: str, components: list[tuple[str, int, str]],
               workbook: Path | None = None) -> Path:
        """An export folder with export-manifest.json, files in CRLF as the VBE writes them."""
        folder = self.root.parent / name
        folder.mkdir()
        entries = []
        for component, kind, text in components:
            file = component + (".bas" if kind == STANDARD else ".cls")
            data = text.replace("\n", "\r\n").encode("cp1252")
            (folder / file).write_bytes(data)
            entries.append({"name": component, "type": kind, "file": file,
                            "sha256": hashlib.sha256(data).hexdigest()})
        book = (workbook or self.workbook).read_bytes()
        record = {"format": vba_sync.EXPORT_FORMAT,
                  "workbook": {"name": "Book.xlsm", "sha256": hashlib.sha256(book).hexdigest(),
                               "code_name": CODE_NAME},
                  "components": entries}
        (folder / vba_sync.EXPORT_MANIFEST).write_text(json.dumps(record), encoding="utf-8")
        return folder


def replaced(components: list[tuple[str, int, str]], name: str, text: str | None) -> list[tuple[str, int, str]]:
    """The components with one replaced (or removed, when text is None)."""
    if text is None:
        return [item for item in components if item[0] != name]
    return [(n, k, text if n == name else t) for n, k, t in components]


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        (Path(self.temporary.name) / "repo").mkdir()
        self.fixture = Fixture(Path(self.temporary.name) / "repo")

    def run_main(self, *args: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = vba_sync.main(["--root", str(self.fixture.root), *args])
        return code, output.getvalue()

    def actions(self, components: list[tuple[str, int, str]], remove: bool = False) -> dict[str, str]:
        export = vba_sync.read_export(self.fixture.export("before", components))
        actions, _ = vba_sync.plan(self.fixture.sources(), export, remove)
        return {str(item["name"]): str(item["action"]) for item in actions}


class ParseTest(Case):
    def test_splits_header_and_code_and_trims_trailing_blank_lines(self) -> None:
        component = vba_sync.parse((SHAPE + "\r\n\r\n").encode(), "Shape.cls")
        self.assertEqual(component.name, "Shape")
        self.assertEqual(component.attributes[0], 'Attribute VB_Name = "Shape"')
        self.assertEqual(component.body, ("Option Explicit", "Public Area As Double"))

    def test_refuses_a_file_without_one_vb_name(self) -> None:
        with self.assertRaisesRegex(Refused, "one Attribute VB_Name"):
            vba_sync.parse(b"Option Explicit\n", "X.bas")

    def test_fold_case_keeps_strings_and_comments(self) -> None:
        self.assertEqual(vba_sync.fold_case('    X = "AbC" \' Keep Me'), '    x = "AbC" \' Keep Me')
        self.assertEqual(vba_sync.fold_case("10 Rem Keep: Me"), "10 rem Keep: Me")

    def test_a_document_module_with_only_option_explicit_is_blank(self) -> None:
        self.assertTrue(vba_sync.parse(b'Attribute VB_Name = "S"\nOption Explicit\n', "S").blank)
        self.assertFalse(vba_sync.parse(b'Attribute VB_Name = "S"\nPublic X\n', "S").blank)


class IdentifyTest(Case):
    def test_accepts_a_workbook_with_every_template_sheet_and_reports_extra_ones(self) -> None:
        lines = vba_sync.identify(self.fixture.root, self.fixture.commit, "prototype", self.fixture.workbook)
        self.assertIn("extra_sheets=Notes", lines)
        self.assertIn("missing=0", lines[1])

    def test_refuses_a_workbook_of_another_configuration(self) -> None:
        other = self.fixture.workbook.with_name("Other.xlsm")
        other.write_bytes(workbook_bytes(["Sheet1", "Params"]))
        with self.assertRaisesRegex(Refused, "lacks the sheets README, Results"):
            vba_sync.identify(self.fixture.root, self.fixture.commit, "prototype", other)

    def test_refuses_a_workbook_without_a_vba_project_or_not_a_workbook(self) -> None:
        bare = self.fixture.workbook.with_name("Bare.xlsm")
        bare.write_bytes(workbook_bytes(SHEETS, vba=False))
        with self.assertRaisesRegex(Refused, "no VBA project"):
            vba_sync.identify(self.fixture.root, self.fixture.commit, "prototype", bare)
        bare.write_bytes(b"not a zip")
        with self.assertRaisesRegex(Refused, "not an Excel workbook"):
            vba_sync.identify(self.fixture.root, self.fixture.commit, "prototype", bare)
        with self.assertRaisesRegex(Refused, "not an .xlsm"):
            vba_sync.identify(self.fixture.root, self.fixture.commit, "prototype", bare.with_suffix(".xlsx"))


class ExportTest(Case):
    def test_refuses_a_file_changed_after_the_export(self) -> None:
        folder = self.fixture.export("export", self.fixture.components())
        (folder / "CORE_A.bas").write_bytes(b'Attribute VB_Name = "CORE_A"\r\n')
        with self.assertRaisesRegex(Refused, "CORE_A.bas: its SHA-256 differs"):
            vba_sync.read_export(folder)

    def test_refuses_a_file_the_manifest_does_not_list(self) -> None:
        folder = self.fixture.export("export", self.fixture.components())
        (folder / "Extra.bas").write_bytes(b'Attribute VB_Name = "Extra"\r\n')
        with self.assertRaisesRegex(Refused, "not in export-manifest.json: Extra.bas"):
            vba_sync.read_export(folder)

    def test_refuses_another_format_and_a_type_that_does_not_match_its_extension(self) -> None:
        folder = self.fixture.export("export", self.fixture.components())
        record = json.loads((folder / vba_sync.EXPORT_MANIFEST).read_text())
        record["components"][0]["type"] = CLASS
        (folder / vba_sync.EXPORT_MANIFEST).write_text(json.dumps(record))
        with self.assertRaisesRegex(Refused, "CORE_A.bas: type 2 does not match"):
            vba_sync.read_export(folder)
        record["format"] = "k-saccr-vba-export-1"
        (folder / vba_sync.EXPORT_MANIFEST).write_text(json.dumps(record))
        with self.assertRaisesRegex(Refused, "format 'k-saccr-vba-export-1'"):
            vba_sync.read_export(folder)


class PlanTest(Case):
    def test_a_workbook_built_from_the_commit_needs_no_change(self) -> None:
        components = replaced(self.fixture.components(), "TEST_A", TEST_A.replace("Debug.Print", "debug.print"))
        export = vba_sync.read_export(self.fixture.export("before", components))
        actions, recased = vba_sync.plan(self.fixture.sources(), export, remove_unlisted=True)
        self.assertEqual(vba_sync.changes(actions), 0)
        self.assertEqual(recased, 1)
        self.assertEqual({str(item["name"]): item["action"] for item in actions},
                         {"CORE_A": "unchanged", "Shape": "unchanged", "TEST_A": "unchanged",
                          CODE_NAME: "unchanged"})

    def test_imports_replaces_and_keeps(self) -> None:
        components = replaced(self.fixture.components(), "CORE_A", CORE_A.replace("2 * X", "3 * X"))
        components = replaced(components, "Shape", None)
        components.append(("M_User", STANDARD, 'Attribute VB_Name = "M_User"\nPublic Sub Mine()\nEnd Sub\n'))
        components.append(("Foglio2", DOCUMENT, DOCUMENT_HEADER.format(name="Foglio2") + "Private Sub X()\nEnd Sub\n"))
        actions = self.actions(components)
        self.assertEqual(actions, {"CORE_A": "replace", "Shape": "import", "TEST_A": "unchanged",
                                   CODE_NAME: "unchanged", "M_User": "keep", "Foglio2": "keep"})

    def test_removes_only_unlisted_modules_and_only_when_asked(self) -> None:
        components = [*self.fixture.components(),
                      ("M_User", STANDARD, 'Attribute VB_Name = "M_User"\nPublic Sub Mine()\nEnd Sub\n'),
                      ("Foglio2", DOCUMENT, DOCUMENT_HEADER.format(name="Foglio2") + "Private Sub X()\nEnd Sub\n")]
        actions = self.actions(components, remove=True)
        self.assertEqual((actions["M_User"], actions["Foglio2"]), ("remove", "keep"))

    def test_a_changed_document_module_or_attribute_is_replaced(self) -> None:
        document = DOCUMENT_HEADER.format(name=CODE_NAME) + body(THIS_WORKBOOK).replace("results", "outputs")
        components = replaced(self.fixture.components(), CODE_NAME, document)
        components = replaced(components, "Shape", SHAPE.replace("VB_Exposed = False", "VB_Exposed = True"))
        actions = self.actions(components)
        self.assertEqual((actions[CODE_NAME], actions["Shape"]), ("replace", "replace"))

    def test_refuses_a_component_of_another_type(self) -> None:
        components = replaced(self.fixture.components(), "CORE_A", None)
        components.append(("CORE_A", CLASS, SHAPE.replace('"Shape"', '"CORE_A"')))
        with self.assertRaisesRegex(Refused, "src/core/CORE_A.bas: the workbook's CORE_A has type 2, not 1"):
            self.actions(components)


class VerifyTest(Case):
    def verify(self, before: list[tuple[str, int, str]], after: list[tuple[str, int, str]],
               remove: bool = False) -> list[str]:
        exported = vba_sync.read_export(self.fixture.export("before", before))
        actions, _ = vba_sync.plan(self.fixture.sources(), exported, remove)
        return vba_sync.verify(self.fixture.sources(), exported,
                               vba_sync.read_export(self.fixture.export("after", after)), actions)

    def test_passes_when_the_workbook_holds_the_source_and_the_kept_modules(self) -> None:
        user = ("M_User", STANDARD, 'Attribute VB_Name = "M_User"\nPublic Sub Mine()\nEnd Sub\n')
        before = [*replaced(self.fixture.components(), "Shape", None), user]
        # The VBE may re-case a kept module's identifiers; that is not a change
        after = [*self.fixture.components(), (user[0], user[1], user[2].replace("Mine", "MINE"))]
        self.assertEqual(self.verify(before, after), [])

    def test_fails_when_a_kept_module_changed_or_a_component_appeared(self) -> None:
        user = ("M_User", STANDARD, 'Attribute VB_Name = "M_User"\nPublic Sub Mine()\nEnd Sub\n')
        before = [*self.fixture.components(), user]
        after = [*self.fixture.components(), (user[0], user[1], user[2].replace("Mine()", "Other()")),
                 ("CORE_A1", STANDARD, CORE_A.replace('"CORE_A"', '"CORE_A1"'))]
        findings = self.verify(before, after)
        self.assertIn("m_user: kept, but changed or gone after the synchronisation", findings)
        self.assertIn("CORE_A1: in the workbook after the synchronisation, but not planned", findings)

    def test_fails_when_the_source_did_not_arrive_or_a_removed_module_stayed(self) -> None:
        user = ("M_User", STANDARD, 'Attribute VB_Name = "M_User"\nPublic Sub Mine()\nEnd Sub\n')
        before = [*self.fixture.components(), user]
        after = [*replaced(self.fixture.components(), "TEST_A", TEST_A.replace("(2)", "(3)")), user]
        findings = self.verify(before, after, remove=True)
        self.assertTrue(any(item.startswith("tests/modules/TEST_A.bas: code differs at line 5")
                            for item in findings), findings)
        self.assertIn("m_user: still in the workbook after its removal", findings)


class DriftTest(Case):
    def drift(self, components: list[tuple[str, int, str]], *options: str) -> tuple[int, str]:
        folder = self.fixture.export("export", components)
        return self.run_main("drift", "--export", str(folder), *options)

    def test_a_workbook_built_from_the_commit_matches_it(self) -> None:
        code, output = self.drift(self.fixture.components(), "--workbook", str(self.fixture.workbook))
        self.assertEqual(code, 0, output)
        self.assertIn(f"source_commit={self.fixture.commit}", output)
        self.assertIn("source_clean=yes", output)
        self.assertIn(f"code_name={CODE_NAME}; binding=VERIFIED", output)
        self.assertIn("RESULT=MATCH", output)

    def test_reports_added_removed_and_changed_components(self) -> None:
        components = replaced(self.fixture.components(), "CORE_A", CORE_A.replace("2 * X", "3 * X"))
        components = [*replaced(components, "Shape", None),
                      ("M_User", STANDARD, 'Attribute VB_Name = "M_User"\nPublic Sub Mine()\nEnd Sub\n')]
        code, output = self.drift(components)
        self.assertEqual(code, 1, output)
        for line in ("added=M_User", "removed=Shape", "changed=CORE_A", "binding=UNVERIFIED",
                     "detail=src/core/CORE_A.bas: code differs at line 4", "RESULT=DRIFT"):
            self.assertIn(line, output)

    def test_refuses_another_workbook_than_the_exported_one(self) -> None:
        folder = self.fixture.export("export", self.fixture.components())
        self.fixture.workbook.write_bytes(workbook_bytes([*SHEETS, "Changed"]))
        code, output = self.run_main("drift", "--export", str(folder), "--workbook", str(self.fixture.workbook))
        self.assertEqual(code, 2)
        self.assertIn("REFUSED: Book.xlsm: its SHA-256 differs", output)

    def test_refuses_a_workbook_of_another_configuration(self) -> None:
        self.fixture.workbook.write_bytes(workbook_bytes(["Sheet1"]))
        code, output = self.drift(self.fixture.components(), "--workbook", str(self.fixture.workbook))
        self.assertEqual(code, 2)
        self.assertIn("lacks the sheets README, Params, Results", output)


class WriteSourceTest(Case):
    def write(self, components: list[tuple[str, int, str]]) -> tuple[int, str]:
        folder = self.fixture.export("export", components)
        return self.run_main("drift", "--export", str(folder), "--workbook", str(self.fixture.workbook),
                             "--write-source")

    def test_writes_changed_components_with_crlf_and_keeps_the_document_header(self) -> None:
        document = DOCUMENT_HEADER.format(name=CODE_NAME) + body(THIS_WORKBOOK).replace("results", "outputs")
        components = replaced(self.fixture.components(), CODE_NAME, document)
        components = replaced(components, "CORE_A", CORE_A.replace("2 * X", "3 * X"))
        code, output = self.write(components)
        self.assertEqual(code, 0, output)
        self.assertIn("written=src/core/CORE_A.bas", output)
        self.assertIn("written=src/workbook/ThisWorkbook.cls", output)
        self.assertIn("RESULT=WRITTEN", output)
        root = self.fixture.root
        self.assertEqual((root / "src/core/CORE_A.bas").read_bytes(),
                         CORE_A.replace("2 * X", "3 * X").replace("\n", "\r\n").encode())
        self.assertEqual((root / "src/workbook/ThisWorkbook.cls").read_bytes(),
                         THIS_WORKBOOK.replace("results", "outputs").replace("\n", "\r\n").encode())
        self.assertEqual((root / "tests/modules/TEST_A.bas").read_bytes(), TEST_A.encode())

    def test_round_trip_the_written_source_matches_the_export(self) -> None:
        components = replaced(self.fixture.components(), "TEST_A", TEST_A.replace("(2)", "(4)"))
        self.assertEqual(self.write(components)[0], 0)
        git(self.fixture.root, "commit", "-q", "-am", "written")
        self.fixture.commit = git(self.fixture.root, "rev-parse", "HEAD")
        code, output = self.run_main("drift", "--export", str(self.fixture.root.parent / "export"))
        self.assertEqual(code, 0, output)
        self.assertIn("RESULT=MATCH", output)

    def test_refuses_local_changes_to_a_file_it_would_write(self) -> None:
        (self.fixture.root / "src/core/CORE_A.bas").write_bytes(CORE_A.replace("X", "Y").encode())
        code, output = self.write(replaced(self.fixture.components(), "CORE_A", CORE_A.replace("2 *", "5 *")))
        self.assertEqual(code, 2)
        self.assertIn("REFUSED: local changes to files the export would overwrite", output)
        self.assertEqual((self.fixture.root / "src/core/CORE_A.bas").read_bytes(), CORE_A.replace("X", "Y").encode())

    def test_refuses_non_ascii_code_and_writes_nothing(self) -> None:
        components = replaced(self.fixture.components(), "CORE_A", CORE_A.replace("2 * X", "2 * X ' \u00e9"))
        components = replaced(components, "Shape", SHAPE.replace("Area", "Surface"))
        code, output = self.write(components)
        self.assertEqual(code, 2)
        self.assertIn("non-ASCII character", output)
        self.assertEqual(git(self.fixture.root, "status", "--porcelain", "--untracked-files=no"), "")

    def test_does_not_write_case_only_changes_or_unlisted_components(self) -> None:
        components = [*replaced(self.fixture.components(), "TEST_A", TEST_A.replace("Debug.Print", "debug.print")),
                      ("M_User", STANDARD, 'Attribute VB_Name = "M_User"\nPublic Sub Mine()\nEnd Sub\n')]
        code, output = self.write(components)
        self.assertEqual(code, 1, output)
        self.assertIn("added=M_User", output)
        self.assertIn("recased_lines=1", output)
        self.assertNotIn("written=", output)
        self.assertEqual(git(self.fixture.root, "status", "--porcelain", "--untracked-files=no"), "")

    def test_needs_the_workbook(self) -> None:
        folder = self.fixture.export("export", self.fixture.components())
        code, output = self.run_main("drift", "--export", str(folder), "--write-source")
        self.assertEqual(code, 2)
        self.assertIn("--write-source needs --workbook", output)


class CommandLineTest(Case):
    def test_plan_and_verify(self) -> None:
        before = self.fixture.export("before", replaced(self.fixture.components(), "Shape", None))
        plan = self.fixture.root.parent / "plan.json"
        code, output = self.run_main("plan", "--export", str(before), "--out", str(plan))
        self.assertEqual(code, 0, output)
        self.assertIn("added=Shape", output)
        self.assertIn("changes=1; recased_lines=0", output)
        planned = json.loads(plan.read_text())
        self.assertEqual((planned["format"], planned["commit"], planned["code_name"]),
                         (vba_sync.PLAN_FORMAT, self.fixture.commit, CODE_NAME))
        after = self.fixture.export("after", self.fixture.components())
        code, output = self.run_main("verify", "--before", str(before), "--after", str(after), "--plan", str(plan))
        self.assertEqual((code, output.strip()), (0, "RESULT=PASS"))
        code, output = self.run_main("verify", "--before", str(before), "--after", str(before), "--plan", str(plan))
        self.assertEqual(code, 1)
        self.assertIn("finding=src/classes/Shape.cls: not in the workbook", output)

    def test_identify_refusal_exit_code(self) -> None:
        code, output = self.run_main("identify", "--workbook", str(self.fixture.workbook.with_suffix(".xlsx")))
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", output)


if __name__ == "__main__":
    unittest.main()
