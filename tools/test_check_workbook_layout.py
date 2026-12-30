"""Valid and invalid fixtures for the workbook-layout gate (tools/check_workbook_layout.py).

Each fixture is a throw-away folder holding a small contract, its document and
a workbook written from XML here: a front sheet, an input sheet, an output
sheet and a working sheet that meet every rule. Each test breaks one rule and
expects its finding; the departure tests waive a finding and drop a waiver
that no longer applies. The sheets and values are fixtures for the checks
only: no calculation, product or regulatory value is implied by them.
"""

from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import check_workbook_layout as gate

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"

# Cell formats of the fixture's styles.xml, by index.
DEFAULT, BAND, TITLE, DESCRIPTION, HEADER, INPUT_ID, INPUT_AMOUNT, DATE, LOCKED_YELLOW, DAY_FIRST = range(10)

STYLES = f"""<?xml version="1.0" encoding="UTF-8"?>
<styleSheet xmlns="{MAIN}">
<numFmts count="3"><numFmt numFmtId="164" formatCode="#,##0.00"/>
<numFmt numFmtId="165" formatCode="yyyy\\-mm\\-dd"/><numFmt numFmtId="166" formatCode="dd/mm/yyyy"/></numFmts>
<fonts count="7">
<font><sz val="11"/><name val="Aptos"/></font>
<font><sz val="14"/><color rgb="FFFFC000"/><name val="Aptos"/></font>
<font><b/><sz val="18"/><color rgb="FFFFFFFF"/><name val="Aptos"/></font>
<font><sz val="9"/><color rgb="FF595959"/><name val="Aptos"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Aptos"/></font>
<font><sz val="9"/><name val="Aptos"/></font>
<font><sz val="11"/><name val="Calibri"/></font>
</fonts>
<fills count="6">
<fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor theme="1"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF265A99"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF1F3864"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFF2CC"/></patternFill></fill>
</fills>
<borders count="2"><border/>
<border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right>
<top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom></border>
</borders>
<cellXfs count="10">
<xf fontId="0" fillId="0" borderId="0" numFmtId="0"><alignment vertical="center"/></xf>
<xf fontId="1" fillId="2" borderId="0" numFmtId="0"><alignment vertical="center"/></xf>
<xf fontId="2" fillId="3" borderId="0" numFmtId="0"><alignment vertical="center"/></xf>
<xf fontId="3" fillId="0" borderId="0" numFmtId="0"><alignment vertical="center" wrapText="1"/></xf>
<xf fontId="4" fillId="4" borderId="1" numFmtId="0"><alignment vertical="center" wrapText="1"/></xf>
<xf fontId="5" fillId="5" borderId="1" numFmtId="49"><alignment vertical="center"/><protection locked="0"/></xf>
<xf fontId="5" fillId="5" borderId="1" numFmtId="164"><alignment vertical="center"/><protection locked="0"/></xf>
<xf fontId="0" fillId="0" borderId="0" numFmtId="165"><alignment vertical="center"/></xf>
<xf fontId="5" fillId="5" borderId="1" numFmtId="49"><alignment vertical="center"/></xf>
<xf fontId="0" fillId="0" borderId="0" numFmtId="166"><alignment vertical="center"/></xf>
</cellXfs>
</styleSheet>
"""


def contract() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "description": "Fixture contract.",
        "template": "book.xlsx",
        "sections": ["Start", "Inputs", "Outputs"],
        "roles": {"Instructions": "1F3864", "Input": "BF9000", "Output": "2E75B6", "Working": "2E75B6"},
        "style": {
            "font": "Aptos", "vertical_alignment": "center", "date_format": "yyyy-mm-dd",
            "timestamp_format": "yyyy-mm-dd hh:mm:ss", "gridlines": False, "zoom": 100,
            "frame": {"A": 18, "B": 2},
            "title_block": [
                {"row": 1, "height": 24, "cell": "C1", "text": "K-CVA", "font_size": 14, "bold": False,
                 "color": "FFC000", "fill": "000000"},
                {"row": 2, "height": 26.1, "cell": "C2", "font_size": 18, "bold": True, "color": "FFFFFF",
                 "fill": "265A99"},
                {"row": 3, "height": 30, "cell": "C3", "font_size": 9, "bold": False, "color": "595959"}],
            "header": {"fill": "1F3864", "font_size": 11, "bold": True, "color": "FFFFFF", "wrap": True,
                       "border": "BFBFBF"},
            "input_cell": {"fill": "FFF2CC", "font_size": 9, "border": "BFBFBF"},
            "number_formats": {"id": "@", "text": "@", "code": "@", "flag": "@", "amount": "#,##0.00",
                               "maturity": "0.00", "weight": "0.000000"}},
        "calculation_modules": ["src/CORE.bas"],
        "issues": {"1": "Fixture issue"},
        "sheets": [
            {"name": "Home", "section": "Start", "role": "Instructions", "purpose": "Front", "unlocked": ["Home_Note"]},
            {"name": "Data", "section": "Inputs", "role": "Input", "purpose": "Inputs", "headers": ["Data_Header"],
             "input": {"header_row": 4, "capacity": 3,
                       "columns": [{"header": "ID", "kind": "id"}, {"header": "Amount", "kind": "amount"}]}},
            {"name": "Later", "section": "Outputs", "role": "Output", "purpose": "Not yet", "added_by": 1},
            {"name": "Out", "section": "Outputs", "role": "Output", "purpose": "Results", "headers": ["Out_Header"]},
            {"name": "Work", "section": "Outputs", "role": "Working", "purpose": "Notes", "headers": ["Work_Header"]},
        ],
        "departures": [],
    }


def cell(ref: str, style: int, text: str | None = None) -> str:
    if text is None:
        return f'<c r="{ref}" s="{style}"/>'
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{text}</t></is></c>'


def title_rows() -> dict[int, tuple[float, list[str]]]:
    return {1: (24, [cell("C1", BAND, "K-CVA")]), 2: (26.1, [cell("C2", TITLE, "Title")]),
            3: (30, [cell("C3", DESCRIPTION, "What the sheet holds.")])}


def sheet_xml(sheet: dict[str, Any]) -> str:
    styled = sheet.get("row_styles", {})
    rows = "".join(f'<row r="{n}"{"" if ht is None else f" ht={chr(34)}{ht}{chr(34)} customHeight={chr(34)}1{chr(34)}"}'
                   f'{f" s={chr(34)}{styled[n]}{chr(34)} customFormat={chr(34)}1{chr(34)}" if n in styled else ""}>'
                   f'{"".join(cells)}</row>'
                   for n, (ht, cells) in sorted({**{n: (15, []) for n in styled}, **sheet["rows"]}.items()))
    pane = (f'<pane ySplit="{sheet.get("y_split", sheet["freeze"] - 1)}" topLeftCell="A{sheet["freeze"]}"'
            ' state="frozen"/>'
            if sheet.get("freeze") else "")
    zoom = f' zoomScale="{sheet["zoom"]}"' if sheet.get("zoom") else ""
    grid = "" if sheet.get("gridlines") else ' showGridLines="0"'
    cols = "".join(f'<col min="{lo}" max="{hi}" width="{w}" style="{st}" customWidth="1"/>'
                   for lo, hi, w, st in sheet["cols"])
    merges = "".join(f'<mergeCell ref="{m}"/>' for m in sheet.get("merges", []))
    protection = '<sheetProtection sheet="1" objects="1" scenarios="1"/>' if sheet.get("protected", True) else ""
    tab = f'<tabColor rgb="FF{sheet["tab"]}"/>' if sheet.get("tab") else ""
    default = f'<sheetFormatPr defaultRowHeight="{sheet["default_height"]}"/>' if "default_height" in sheet else ""
    return (f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="{MAIN}" xmlns:r="{REL}">'
            f'<sheetPr>{tab}</sheetPr><sheetViews><sheetView workbookViewId="0"{grid}{zoom}>{pane}</sheetView>'
            f'</sheetViews>{default}<cols>{cols}</cols><sheetData>{rows}</sheetData>{protection}'
            f'{"<mergeCells>" + merges + "</mergeCells>" if merges else ""}'
            f'{"<tableParts count=\"1\"><tablePart r:id=\"rIdT\"/></tableParts>" if sheet.get("table") else ""}'
            '</worksheet>')


def frame() -> list[tuple[int, int, float, int]]:
    return [(1, 1, 18, DEFAULT), (2, 2, 2, DEFAULT), (3, 4, 20, DEFAULT)]


def workbook_spec() -> dict[str, Any]:
    home_rows = title_rows()
    home_rows[5] = (15, [cell("C5", INPUT_ID, "note")])
    home = {"tab": "1F3864", "cols": frame(), "rows": home_rows, "protected": True}
    data_rows = title_rows()
    for number, style in ((1, BAND), (2, TITLE), (3, DESCRIPTION)):
        data_rows[number][1].append(cell(f"D{number}", style))
    data_rows[4] = (30, [cell("C4", HEADER, "ID"), cell("D4", HEADER, "Amount")])
    data_rows[5] = (15, [cell("C5", INPUT_ID, "A1"), cell("D5", INPUT_AMOUNT)])
    data_rows[7] = (15, [cell("C7", INPUT_ID), cell("D7", INPUT_AMOUNT)])
    data = {"tab": "BF9000", "freeze": 5, "rows": data_rows, "protected": True,
            "cols": [(1, 1, 18, DEFAULT), (2, 2, 2, DEFAULT), (3, 3, 20, INPUT_ID), (4, 4, 20, INPUT_AMOUNT)]}
    out_rows = title_rows()
    out_rows[5] = (30, [cell("C5", HEADER, "Result"), cell("D5", HEADER, "Date")])
    out_rows[6] = (15, [cell("C6", DEFAULT, "x"), '<c r="D6" s="7"><v>46000</v></c>'])
    out = {"tab": "2E75B6", "freeze": 6, "rows": out_rows, "cols": frame(), "protected": True}
    work_rows = title_rows()
    work_rows[5] = (30, [cell("C5", HEADER, "Note")])
    work = {"tab": "2E75B6", "freeze": 6, "rows": work_rows, "cols": frame(), "protected": False}
    return {"sheets": {"Home": home, "Data": data, "Out": out, "Work": work},
            "names": {"Home_Note": "Home!$C$5", "Data_Header": "Data!$C$4", "Out_Header": "'Out'!$C$5",
                      "Work_Header": "Work!$C$5"},
            "structure": True}


def write_workbook(path: Path, spec: dict[str, Any]) -> None:
    sheets = spec["sheets"]
    entries = "".join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"{state}/>'
                      for i, (name, state) in enumerate(((n, ' state="hidden"' if s.get("hidden") else "")
                                                        for n, s in sheets.items()), 1))
    names = "".join(f'<definedName name="{n}">{ref}</definedName>' for n, ref in spec["names"].items())
    password = ' workbookPassword="CC1A"' if spec.get("structure_password") else ""
    protection = f'<workbookProtection lockStructure="1"{password}/>' if spec["structure"] else ""
    workbook = (f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="{MAIN}" xmlns:r="{REL}">{protection}'
                f'<sheets>{entries}</sheets><definedNames>{names}</definedNames></workbook>')
    relations = "".join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                        for i in range(1, len(sheets) + 1))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels",
                         f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{PACKAGE}">{relations}'
                         '</Relationships>')
        archive.writestr("xl/styles.xml", spec.get("styles", STYLES))
        for i, sheet in enumerate(sheets.values(), 1):
            archive.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(sheet))


class LayoutGate(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.contract = contract()
        self.spec = workbook_spec()
        (self.root / "src").mkdir()
        (self.root / "src/CORE.bas").write_text('Attribute VB_Name = "CORE"\nOption Explicit\n'
                                                "' Range in a comment is fine\nPublic Function F(x As Double)"
                                                ' As Double\n    F = Len("Cells") + x\nEnd Function\n')
        (self.root / "docs/workbook").mkdir(parents=True)
        markers = "\n\n".join(f"{start}\n\n{end}" for start, end in gate.GENERATED.values())
        (self.root / gate.DOCUMENT).write_text(f"# Layout\n\n{markers}\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.folder.cleanup()

    def run_gate(self, write: bool = True) -> tuple[list[gate.Finding], list[gate.Finding]]:
        (self.root / gate.CONTRACT).write_text(json.dumps(self.contract), encoding="utf-8")
        write_workbook(self.root / "book.xlsx", self.spec)
        if write and not gate.contract_findings(self.contract):
            gate.document_findings(self.root, self.contract, True)
        failures, waived, _ = gate.check(self.root)
        return failures, waived

    def rules(self) -> set[tuple[str, str]]:
        return {(f.rule, f.sheet) for f in self.run_gate()[0]}

    def assert_finding(self, rule: str, sheet: str) -> None:
        failures = self.run_gate()[0]
        self.assertIn((rule, sheet), {(f.rule, f.sheet) for f in failures}, [str(f) for f in failures])

    def test_version_line(self) -> None:
        home = next(s for s in self.contract["sheets"] if s.get("name") == "Home")
        home["version_cell"] = "C7"
        self.spec["sheets"]["Home"]["rows"][7] = (15, [cell("C7", DEFAULT, "K-CVA   \u00b7   UNRELEASED")])
        self.assertEqual([], [str(f) for f in self.run_gate()[0]])
        (self.root / gate.VERSION).write_text("0.2.0\n", encoding="utf-8")
        self.assert_finding("version", "Home")
        self.spec["sheets"]["Home"]["rows"][7] = (15, [cell("C7", DEFAULT, "K-CVA   \u00b7   VERSION 0.2.0")])
        self.assertEqual([], [str(f) for f in self.run_gate()[0]])

    def test_version_cell_is_one_cell(self) -> None:
        home = next(s for s in self.contract["sheets"] if s.get("name") == "Home")
        home["version_cell"] = "C5:D5"
        self.assert_finding("contract", gate.CONTRACT)

    def test_compliant_fixture_passes(self) -> None:
        failures, waived = self.run_gate()
        self.assertEqual([], [str(f) for f in failures])
        self.assertEqual([], waived)

    def test_main_reports_pass(self) -> None:
        self.run_gate()
        out = io.StringIO()
        with redirect_stdout(out):
            code = gate.main(["--root", str(self.root)])
        self.assertEqual(0, code)
        self.assertIn("workbook-layout: PASS", out.getvalue())

    # -- the contract

    def test_contract_needs_its_keys(self) -> None:
        del self.contract["roles"]
        self.assert_finding("contract", gate.CONTRACT)

    def test_contract_role_needs_a_colour(self) -> None:
        self.contract["sheets"][0]["role"] = "Unknown"
        self.assert_finding("contract", gate.CONTRACT)

    def test_contract_sections_in_order(self) -> None:
        self.contract["sheets"].insert(0, self.contract["sheets"].pop(1))
        self.assert_finding("contract", gate.CONTRACT)

    def test_contract_input_kind_is_known(self) -> None:
        self.contract["sheets"][1]["input"]["columns"][0]["kind"] = "colour"
        self.assert_finding("contract", gate.CONTRACT)

    def test_contract_departure_needs_an_issue(self) -> None:
        self.contract["departures"] = [{"rule": "zoom", "sheets": ["Out"], "issue": 9, "reason": "x"}]
        self.assert_finding("contract", gate.CONTRACT)

    def test_document_tables_follow_the_contract(self) -> None:
        self.run_gate()
        self.contract["sheets"][0]["purpose"] = "Changed"
        failures, _ = self.run_gate(write=False)
        self.assertIn(("contract", gate.DOCUMENT), {(f.rule, f.sheet) for f in failures})

    # -- catalogue

    def test_unknown_sheet(self) -> None:
        self.spec["sheets"]["Extra"] = copy.deepcopy(self.spec["sheets"]["Out"])
        self.assert_finding("catalogue", "Extra")

    def test_missing_sheet(self) -> None:
        del self.spec["sheets"]["Out"]
        del self.spec["names"]["Out_Header"]
        self.assert_finding("catalogue", "Out")

    def test_added_sheet_drops_added_by(self) -> None:
        self.spec["sheets"]["Later"] = copy.deepcopy(self.spec["sheets"]["Work"])
        self.spec["sheets"]["Later"]["protected"] = True
        self.spec["sheets"] = {k: self.spec["sheets"][k] for k in ("Home", "Data", "Later", "Out", "Work")}
        self.assert_finding("catalogue", "Later")

    def test_order(self) -> None:
        self.spec["sheets"] = {k: self.spec["sheets"][k] for k in ("Data", "Home", "Out", "Work")}
        self.assert_finding("order", gate.WORKBOOK)

    def test_visibility(self) -> None:
        self.spec["sheets"]["Out"]["hidden"] = True
        self.assert_finding("visibility", "Out")

    def test_tab_colour(self) -> None:
        self.spec["sheets"]["Out"]["tab"] = "265A99"
        self.assert_finding("tab-color", "Out")

    # -- styles and view

    def test_font(self) -> None:
        self.spec["styles"] = STYLES.replace('<xf fontId="0" fillId="0" borderId="0" numFmtId="0">',
                                             '<xf fontId="6" fillId="0" borderId="0" numFmtId="0">', 1)
        self.assert_finding("font", gate.WORKBOOK)

    def test_vertical_alignment(self) -> None:
        self.spec["styles"] = STYLES.replace('<alignment vertical="center"/></xf>\n<xf fontId="1"',
                                             '</xf>\n<xf fontId="1"', 1)
        self.assert_finding("vertical-alignment", gate.WORKBOOK)

    def test_date_format(self) -> None:
        self.spec["sheets"]["Out"]["rows"][6][1][1] = f'<c r="D6" s="{DAY_FIRST}"><v>46000</v></c>'
        self.assert_finding("date-format", "Out")

    def test_date_format_with_fractional_seconds(self) -> None:
        self.spec["styles"] = STYLES.replace('formatCode="dd/mm/yyyy"', 'formatCode="dd/mm/yyyy hh:mm:ss.000"')
        self.spec["sheets"]["Out"]["rows"][6][1][1] = f'<c r="D6" s="{DAY_FIRST}"><v>46000</v></c>'
        self.assert_finding("date-format", "Out")

    def test_gridlines(self) -> None:
        self.spec["sheets"]["Out"]["gridlines"] = True
        self.assert_finding("gridlines", "Out")

    def test_zoom(self) -> None:
        self.spec["sheets"]["Out"]["zoom"] = 85
        self.assert_finding("zoom", "Out")

    def test_frozen_row_count(self) -> None:
        self.spec["sheets"]["Out"]["y_split"] = 1
        self.assert_finding("frozen-panes", "Out")

    def test_frozen_panes(self) -> None:
        self.spec["sheets"]["Out"]["freeze"] = 4
        self.assert_finding("frozen-panes", "Out")

    # -- frame and title block

    def test_frame_widths(self) -> None:
        self.spec["sheets"]["Out"]["cols"][0] = (1, 1, 4.7, DEFAULT)
        self.assert_finding("frame", "Out")

    def test_frame_content_in_column_b(self) -> None:
        self.spec["sheets"]["Out"]["rows"][6][1].append(cell("B6", DEFAULT, "margin"))
        self.assert_finding("frame", "Out")

    def test_title_text(self) -> None:
        self.spec["sheets"]["Out"]["rows"][1] = (24, [cell("C1", BAND, "Other")])
        self.assert_finding("title-block", "Out")

    def test_title_height(self) -> None:
        self.spec["sheets"]["Out"]["rows"][2] = (28, [cell("C2", TITLE, "Title")])
        self.assert_finding("title-block", "Out")

    def test_title_look(self) -> None:
        self.spec["sheets"]["Out"]["rows"][3] = (30, [cell("C3", TITLE, "Description")])
        self.assert_finding("title-block", "Out")

    def test_merged_cells_below_header(self) -> None:
        self.spec["sheets"]["Out"]["merges"] = ["C6:D6"]
        self.assert_finding("merged-cells", "Out")

    def test_merged_description_is_allowed(self) -> None:
        self.spec["sheets"]["Out"]["merges"] = ["C3:D3"]
        self.assertNotIn(("merged-cells", "Out"), self.rules())

    # -- headers

    def test_header_name(self) -> None:
        del self.spec["names"]["Out_Header"]
        self.assert_finding("header-names", "Out")

    def test_header_style(self) -> None:
        self.spec["sheets"]["Out"]["rows"][5] = (30, [cell("C5", DEFAULT, "Result")])
        self.assert_finding("header-style", "Out")

    def test_header_height_from_the_sheet_default(self) -> None:
        sheet = self.spec["sheets"]["Out"]
        sheet["rows"][5] = (None, [cell("C5", HEADER, "A header long enough to wrap twice")])
        sheet["default_height"] = 30
        self.assertEqual([], [str(f) for f in self.run_gate()[0]])
        sheet["default_height"] = 15
        self.assert_finding("header-style", "Out")

    def test_header_height(self) -> None:
        self.spec["sheets"]["Out"]["rows"][5] = (15, [cell("C5", HEADER, "A header long enough to wrap twice")])
        self.assert_finding("header-style", "Out")

    # -- inputs

    def test_input_header_row(self) -> None:
        self.contract["sheets"][1]["input"]["header_row"] = 5
        self.assert_finding("input-header-row", "Data")

    def test_input_columns(self) -> None:
        self.contract["sheets"][1]["input"]["columns"][1]["header"] = "Value"
        self.assert_finding("input-columns", "Data")

    def test_input_column_after_a_gap(self) -> None:
        self.spec["sheets"]["Data"]["rows"][4][1].append(cell("F4", HEADER, "Extra"))
        self.assert_finding("input-columns", "Data")

    def test_input_table(self) -> None:
        self.spec["sheets"]["Data"]["table"] = True
        self.assert_finding("input-range", "Data")

    def test_input_capacity(self) -> None:
        self.contract["sheets"][1]["input"]["columns"][1]["kind"] = "weight"
        self.assert_finding("input-range", "Data")

    def test_input_cell_inside_the_range(self) -> None:
        self.spec["sheets"]["Data"]["rows"][6] = (15, [cell("C6", DEFAULT), cell("D6", DEFAULT)])
        self.assert_finding("input-range", "Data")

    def test_input_row_format_inside_the_range(self) -> None:
        self.spec["sheets"]["Data"]["row_styles"] = {6: DEFAULT}
        self.assert_finding("input-range", "Data")

    def test_border_on_every_side(self) -> None:
        self.spec["styles"] = STYLES.replace('<right style="thin"><color rgb="FFBFBFBF"/></right>', "", 1)
        self.assert_finding("header-style", "Data")
        self.assert_finding("input-range", "Data")

    # -- protection

    def test_unlocked_default_format(self) -> None:
        locked_copy = '<xf fontId="0" fillId="0" borderId="0" numFmtId="0"><alignment vertical="center"/></xf>'
        self.spec["styles"] = STYLES.replace(
            locked_copy, locked_copy.replace("</xf>", '<protection locked="0"/></xf>'), 1).replace(
            '<cellXfs count="10">', '<cellXfs count="11">').replace("</cellXfs>", f"{locked_copy}\n</cellXfs>")
        for sheet in self.spec["sheets"].values():
            sheet["cols"] = [(lo, hi, width, 10 if style == DEFAULT else style)
                             for lo, hi, width, style in sheet["cols"]]
            for number, (height, cells) in sheet["rows"].items():
                sheet["rows"][number] = (height, [c.replace(' s="0"', ' s="10"') for c in cells])
        self.assert_finding("unlocked-cells", "Out")

    def test_unlocked_row_format(self) -> None:
        self.spec["sheets"]["Out"]["row_styles"] = {8: INPUT_ID}
        self.assert_finding("unlocked-cells", "Out")

    def test_sheet_protection(self) -> None:
        self.spec["sheets"]["Out"]["protected"] = False
        self.assert_finding("protection", "Out")

    def test_working_sheet_is_never_protected(self) -> None:
        self.spec["sheets"]["Work"]["protected"] = True
        self.assert_finding("protection", "Work")

    def test_structure_password(self) -> None:
        self.spec["structure_password"] = True
        self.assert_finding("protection", gate.WORKBOOK)

    def test_structure_protection(self) -> None:
        self.spec["structure"] = False
        self.assert_finding("protection", gate.WORKBOOK)

    def test_named_cells(self) -> None:
        del self.spec["names"]["Home_Note"]
        self.assert_finding("named-cells", "Home")

    def test_unlocked_outside_the_contract(self) -> None:
        self.spec["sheets"]["Out"]["rows"][6][1].append(cell("E6", INPUT_ID, "typed"))
        self.assert_finding("unlocked-cells", "Out")

    def test_contract_cell_left_locked(self) -> None:
        self.spec["sheets"]["Home"]["rows"][5] = (15, [cell("C5", LOCKED_YELLOW, "note")])
        self.assert_finding("unlocked-cells", "Home")

    def test_input_column_open_to_the_bottom(self) -> None:
        self.spec["sheets"]["Data"]["cols"][3] = (4, 4, 20, DEFAULT)
        self.assert_finding("unlocked-cells", "Data")

    def test_unlocked_column_reaches_above_the_input_block(self) -> None:
        self.spec["sheets"]["Data"]["rows"][2] = (26.1, [cell("C2", TITLE, "Title")])
        self.assert_finding("unlocked-cells", "Data")

    def test_input_fill_through_a_row_format(self) -> None:
        self.spec["sheets"]["Out"]["row_styles"] = {8: LOCKED_YELLOW}
        self.assert_finding("input-fill", "Out")

    def test_input_fill_means_editable(self) -> None:
        self.spec["sheets"]["Out"]["rows"][6][1].append(cell("E6", LOCKED_YELLOW, "looks editable"))
        self.assert_finding("input-fill", "Out")

    # -- sheet access

    def test_calculation_module_names_no_excel_object(self) -> None:
        (self.root / "src/CORE.bas").write_text('Attribute VB_Name = "CORE"\nSub S()\n'
                                                '    Worksheets("Out").Range("C6").Value = 1\nEnd Sub\n')
        self.assert_finding("sheet-access", gate.SOURCE)

    # -- departures

    def test_departure_waives_its_findings(self) -> None:
        self.spec["sheets"]["Out"]["zoom"] = 85
        self.contract["departures"] = [{"rule": "zoom", "sheets": ["Out"], "issue": 1, "reason": "Saved at 85%"}]
        failures, waived = self.run_gate()
        self.assertEqual([], [str(f) for f in failures])
        self.assertEqual([("zoom", "Out")], [(f.rule, f.sheet) for f in waived])

    def test_departure_that_no_longer_occurs_fails(self) -> None:
        self.contract["departures"] = [{"rule": "zoom", "sheets": ["Out"], "issue": 1, "reason": "Saved at 85%"}]
        failures, _ = self.run_gate()
        self.assertTrue(any("no longer occurs" in f.message for f in failures), [str(f) for f in failures])

    def test_repository_contract_passes(self) -> None:
        failures, _, sheets = gate.check(gate.ROOT)
        self.assertEqual([], [str(f) for f in failures])
        self.assertGreater(sheets, 0)


class Helpers(unittest.TestCase):
    def test_wrapped_lines(self) -> None:
        self.assertEqual(1, gate.wrapped_lines("Short", 20, 11))
        self.assertEqual(4, gate.wrapped_lines("Twenty characters is more than ten", 10, 11))
        self.assertEqual(2, gate.wrapped_lines("One\nTwo", 20, 11))

    def test_date_formats(self) -> None:
        styles = gate.Styles(number_formats={164: "#,##0.00", 165: "yyyy\\-mm\\-dd", 166: '0.0 "days"'})
        self.assertTrue(gate.is_date_format(styles, 14))
        self.assertTrue(gate.is_date_format(styles, 165))
        self.assertFalse(gate.is_date_format(styles, 164))
        self.assertFalse(gate.is_date_format(styles, 166))
        styles.number_formats[167] = "yyyy-mm-dd hh:mm:ss.000"
        self.assertTrue(gate.is_date_format(styles, 167))

    def test_ranges(self) -> None:
        self.assertEqual((3, 4, 3, 4), gate.parse_range("$C$4"))
        self.assertEqual((1, 2, 28, 10), gate.parse_range("A2:AB10"))
        self.assertEqual("AB", gate.column_letters(28))


if __name__ == "__main__":
    unittest.main()
