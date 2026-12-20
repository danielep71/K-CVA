#!/usr/bin/env python3
"""Compare the VBA of a workbook with the source of one commit, plan and verify
a synchronisation, and write an export back into the source tree.

The Excel side is tools/Export-KCVA-VBA.ps1 and tools/Sync-KCVA-VBA.ps1: they
export every component of a workbook into a folder with export-manifest.json
(format k-cva-vba-export-1) and call this tool, which never runs Excel. The
expected components are those of one configuration of tools/vba-projects.json,
read from Git at the commit, never from the working tree.

Subcommands:

- identify: refuses a workbook that is not one of the configuration: not an
  .xlsm, no VBA project, or without every sheet of the configuration's
  template at the commit. Extra sheets are reported, not refused.
- plan: from the export of the workbook before a synchronisation, what the
  synchronisation does for each component: import (in the source, not in the
  workbook), replace (in both, different), unchanged, keep (in the workbook
  only: left untouched) or, with --remove-unlisted, remove. It refuses a
  component whose type in the workbook differs from its source.
- verify: from the export after the synchronisation, that every component of
  the configuration equals its source, that every kept component is
  unchanged, that every removed one is gone and that nothing else appeared.
- drift: what differs between the export and the commit (added in the
  workbook, removed from it, changed), with the binding of the export to the
  workbook it came from. With --write-source it writes each changed component
  of the configuration into the working tree, after refusing local changes to
  those files.

Comparison rules: line endings and trailing blank lines are ignored, and so
is the letter case of code outside string literals and comments, since the
VBE re-cases identifiers across a project (those lines are counted as
re-cased). The VERSION/BEGIN/END block and the attributes of a document
module are not compared: Excel writes them, and a synchronisation replaces
only its code. A document module whose code is empty or only Option Explicit
holds nothing to compare. The source ThisWorkbook.cls stands for the
workbook's own document module, whatever code name Excel gave it.

Adapted from K-SACCR (tools/compare_vba_export.py); see NOTICE.md.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import subprocess
import sys
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "tools/vba-projects.json"
EXPORT_MANIFEST = "export-manifest.json"
EXPORT_FORMAT = "k-cva-vba-export-1"
PLAN_FORMAT = "k-cva-vba-plan-1"
VBA_PROJECT_PART = "xl/vbaProject.bin"
VBA_ENCODING = "cp1252"
# vbext_ComponentType: standard module, class module, form, document module
STANDARD, CLASS, FORM, DOCUMENT = 1, 2, 3, 100
SUFFIX_TYPES = {".bas": (STANDARD,), ".cls": (CLASS, DOCUMENT), ".frm": (FORM,)}
# The type a module of the configuration (not a document module) must have
MODULE_TYPES = {".bas": STANDARD, ".cls": CLASS, ".frm": FORM}
WORKBOOK_DOCUMENT = "ThisWorkbook"
VB_NAME = re.compile(r'^Attribute VB_Name = "([^"]+)"$')
REM = re.compile(r"rem(?=\s|$)", re.IGNORECASE)
# What the VBE writes before the code of a class or form: the VERSION line,
# the BEGIN ... END property block and the Attribute lines.
CLASS_HEADER = re.compile(r"^(VERSION \d+\.\d+( CLASS)?|(?i:begin)(\s.*)?|(?i:end)|\s+\S.*)$")
SHEET = re.compile(r'<(?:\w+:)?sheet\b[^>]*?\bname="([^"]*)"')


class Refused(Exception):
    """A precondition failed: nothing may be changed."""


@dataclass(frozen=True)
class Component:
    """One VBA file: its VB_Name, header (VERSION block and Attribute lines) and code."""

    name: str
    header: tuple[str, ...]
    body: tuple[str, ...]

    @property
    def attributes(self) -> tuple[str, ...]:
        return tuple(line for line in self.header if line.startswith("Attribute "))

    @property
    def blank(self) -> bool:
        """True when the code holds nothing but blank lines and Option Explicit."""
        return all(not line.strip() or line.strip().lower() == "option explicit" for line in self.body)


@dataclass(frozen=True)
class Source:
    path: str
    kind: str  # "module" or "document"
    component: Component


@dataclass(frozen=True)
class Exported:
    file: str
    type: int
    component: Component


@dataclass
class Export:
    """An export folder: the workbook it came from and its components by lower-case name."""

    folder: Path
    workbook: dict[str, object]
    code_name: str
    components: dict[str, Exported] = field(default_factory=dict)


@dataclass
class Comparison:
    """Each name in one list, lower-cased keys mapped to display names."""

    added: list[str] = field(default_factory=list)  # in the workbook only (not blank)
    removed: list[str] = field(default_factory=list)  # in the source only
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    recased: int = 0
    details: list[str] = field(default_factory=list)
    mismatched: list[str] = field(default_factory=list)  # the type differs from the source


# --- Files and Git ------------------------------------------------------------


def git(root: Path, *args: str) -> bytes:
    completed = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)
    if completed.returncode:
        raise Refused(f"git {' '.join(args)}: "
                      + completed.stderr.decode("utf-8", errors="replace").strip())
    return completed.stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse(raw: bytes, label: str) -> Component:
    """Split a VBA file into its VB_Name, its header and its code."""
    lines = raw.decode(VBA_ENCODING).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = 0
    attributes = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("Attribute "):
            attributes += 1
        elif not CLASS_HEADER.match(line) or attributes:
            break
        index += 1
    header, body = lines[:index], lines[index:]
    while body and not body[-1].strip():
        body.pop()
    names = [match.group(1) for match in map(VB_NAME.match, header) if match]
    if len(names) != 1:
        raise Refused(f"{label}: expected one Attribute VB_Name line, found {len(names)}")
    return Component(names[0], tuple(header), tuple(body))


def fold_case(line: str) -> str:
    """``line`` with its code lower-cased, string literals and the comment kept.

    A comment starts at an apostrophe outside a string, or at ``Rem`` where a
    statement starts: the start of the line, after a line number or a colon."""
    folded: list[str] = []
    in_string = False
    statement_start = True
    for index, char in enumerate(line):
        if in_string:
            in_string = char != '"'
        elif char == '"':
            in_string, statement_start = True, False
        elif char == "'":
            return "".join(folded) + line[index:]
        elif char == ":":
            statement_start = True
        elif statement_start and REM.match(line, index):
            return "".join(folded) + "rem" + line[index + 3:]
        elif statement_start and char.isdigit() and not "".join(folded).strip(" \t0123456789"):
            pass
        elif not char.isspace():
            statement_start = False
        folded.append(char if in_string or char == '"' else char.lower())
    return "".join(folded)


def same_code(left: Sequence[str], right: Sequence[str]) -> bool:
    return [fold_case(line) for line in left] == [fold_case(line) for line in right]


def recased_lines(left: Sequence[str], right: Sequence[str]) -> int:
    return sum(a != b for a, b in zip(left, right, strict=True))


def first_difference(source: Sequence[str], export: Sequence[str]) -> str:
    for number, (left, right) in enumerate(zip(source, export, strict=False), start=1):
        if fold_case(left) != fold_case(right):
            return f"line {number}: source {left!r}, workbook {right!r}"
    shorter = min(len(source), len(export))
    return f"line {shorter + 1}: the source has {len(source)} lines, the workbook {len(export)}"


# --- The configuration at the commit --------------------------------------------


def configuration(root: Path, commit: str, name: str) -> dict[str, Any]:
    manifest = json.loads(git(root, "show", f"{commit}:{MANIFEST}").decode("utf-8"))
    selected = manifest.get("configurations", {}).get(name)
    if not isinstance(selected, dict):
        raise Refused(f"{MANIFEST} at {commit[:12]} has no configuration '{name}'")
    return selected


def sources(root: Path, commit: str, name: str) -> dict[str, Source]:
    """The components of the configuration at the commit, by lower-case VB_Name."""
    selected = configuration(root, commit, name)
    found: dict[str, Source] = {}
    listed = [(path, "module") for path in selected.get("modules", [])]
    listed += [(path, "document") for path in selected.get("document_modules", [])]
    for path, kind in listed:
        component = parse(git(root, "show", f"{commit}:{path}"), path)
        key = component.name.lower()
        if key in found:
            raise Refused(f"{MANIFEST}: VB_Name {component.name} is listed twice")
        found[key] = Source(path, kind, component)
    return found


def sheet_names(data: bytes, label: str) -> list[str]:
    """The sheet names of a workbook's xl/workbook.xml, in order."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("xl/workbook.xml").decode("utf-8")
    except (zipfile.BadZipFile, KeyError) as error:
        raise Refused(f"{label}: not an Excel workbook ({error})") from error
    return [html.unescape(name) for name in SHEET.findall(xml)]


# --- identify -----------------------------------------------------------------


def identify(root: Path, commit: str, name: str, workbook: Path) -> list[str]:
    """Report lines for a workbook of the configuration; raises Refused otherwise."""
    if workbook.suffix.lower() != ".xlsm":
        raise Refused(f"{workbook.name}: not an .xlsm workbook")
    if not workbook.is_file():
        raise Refused(f"{workbook}: not found")
    data = workbook.read_bytes()
    sheets = sheet_names(data, workbook.name)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if VBA_PROJECT_PART not in archive.namelist():
            raise Refused(f"{workbook.name}: holds no VBA project; build it with tools/Build-CVA.ps1")
    template = str(configuration(root, commit, name)["template"])
    expected = sheet_names(git(root, "show", f"{commit}:{template}"), template)
    missing = [sheet for sheet in expected if sheet not in sheets]
    if missing:
        raise Refused(f"{workbook.name}: not a workbook of the '{name}' configuration; "
                      f"it lacks the sheets {', '.join(missing)} of {template}")
    extra = [sheet for sheet in sheets if sheet not in expected]
    lines = [f"workbook={workbook.name}; sha256={sha256(data)}; bytes={len(data)}",
             f"sheets={len(sheets)}; template={template}; missing=0; extra={len(extra)}"]
    if extra:
        lines.append(f"extra_sheets={', '.join(extra)}")
    return lines


# --- Export folders ---------------------------------------------------------------


def read_export(folder: Path) -> Export:
    """The export folder, checked against its export-manifest.json."""
    path = folder / EXPORT_MANIFEST
    if not path.is_file():
        raise Refused(f"{folder}: no {EXPORT_MANIFEST}; export with tools/Export-KCVA-VBA.ps1")
    record = json.loads(path.read_text(encoding="utf-8-sig"))
    if record.get("format") != EXPORT_FORMAT:
        raise Refused(f"{EXPORT_MANIFEST}: format {record.get('format')!r}, not {EXPORT_FORMAT}")
    workbook = record.get("workbook") or {}
    export = Export(folder, workbook, str(workbook.get("code_name") or ""))
    if not export.code_name:
        raise Refused(f"{EXPORT_MANIFEST}: the workbook's code name is not recorded")
    listed: set[str] = set()
    for entry in record.get("components", []):
        file, kind = str(entry["file"]), int(entry["type"])
        files = [(file, str(entry["sha256"]))]
        if entry.get("resources"):
            files.append((str(entry["resources"]), str(entry["resources_sha256"])))
        for item, digest in files:
            data = (folder / item).read_bytes() if (folder / item).is_file() else None
            if data is None:
                raise Refused(f"{item}: listed in {EXPORT_MANIFEST} but not in the folder")
            if sha256(data) != digest:
                raise Refused(f"{item}: its SHA-256 differs from {EXPORT_MANIFEST}")
            listed.add(item.lower())
        if kind not in SUFFIX_TYPES.get(Path(file).suffix.lower(), ()):
            raise Refused(f"{file}: type {kind} does not match its extension")
        component = parse((folder / file).read_bytes(), file)
        if component.name.lower() != str(entry["name"]).lower():
            raise Refused(f"{file}: VB_Name {component.name}, listed as {entry['name']}")
        if component.name.lower() in export.components:
            raise Refused(f"{file}: VB_Name {component.name} exported twice")
        export.components[component.name.lower()] = Exported(file, kind, component)
    unlisted = sorted(item.name for item in folder.iterdir()
                      if item.suffix.lower() in (*SUFFIX_TYPES, ".frx") and item.name.lower() not in listed)
    if unlisted:
        raise Refused(f"{folder}: files not in {EXPORT_MANIFEST}: {', '.join(unlisted)}")
    return export


def binding(export: Export, workbook: Path | None) -> str:
    """VERIFIED when the workbook is the one exported, UNVERIFIED without one."""
    if workbook is None:
        return "UNVERIFIED"
    if sha256(workbook.read_bytes()) != export.workbook.get("sha256"):
        raise Refused(f"{workbook.name}: its SHA-256 differs from the one in {EXPORT_MANIFEST}; "
                      "the export came from another workbook or the workbook changed since")
    return "VERIFIED"


def target_key(source: Source, export: Export) -> str:
    """The workbook component a source stands for, by lower-case name."""
    if source.kind == "document" and source.component.name == WORKBOOK_DOCUMENT:
        return export.code_name.lower()
    return source.component.name.lower()


# --- Comparison ---------------------------------------------------------------------


def compare(expected: dict[str, Source], export: Export) -> Comparison:
    result = Comparison()
    matched: set[str] = set()
    for source in expected.values():
        key = target_key(source, export)
        name = source.component.name
        found = export.components.get(key)
        if found is None:
            result.removed.append(name)
            result.details.append(f"{source.path}: not in the workbook")
            continue
        matched.add(key)
        wanted = DOCUMENT if source.kind == "document" else MODULE_TYPES.get(Path(source.path).suffix.lower())
        if found.type != wanted:
            result.mismatched.append(f"{source.path}: the workbook's {found.component.name} has type "
                                     f"{found.type}, not {wanted}")
            continue
        left, right = source.component, found.component
        if source.kind == "module" and left.attributes != right.attributes:
            result.changed.append(name)
            result.details.append(f"{source.path}: attributes differ")
        elif not same_code(left.body, right.body):
            result.changed.append(name)
            result.details.append(f"{source.path}: code differs at {first_difference(left.body, right.body)}")
        else:
            result.unchanged.append(name)
            result.recased += recased_lines(left.body, right.body)
    for key, found in sorted(export.components.items()):
        if key not in matched and not (found.type == DOCUMENT and found.component.blank):
            result.added.append(found.component.name)
    return result


# --- plan and verify ----------------------------------------------------------------


def plan(expected: dict[str, Source], export: Export,
         remove_unlisted: bool) -> tuple[list[dict[str, object]], int]:
    """One action per component, and the number of lines that differ only in case."""
    comparison = compare(expected, export)
    if comparison.mismatched:
        raise Refused("; ".join(comparison.mismatched))
    actions: list[dict[str, object]] = []
    for source in expected.values():
        name = source.component.name
        key = target_key(source, export)
        if source.kind == "document" and name in comparison.removed:
            raise Refused(f"{source.path}: the workbook has no document module {name}")
        action = ("import" if name in comparison.removed else
                  "replace" if name in comparison.changed else "unchanged")
        target = export.components[key].component.name if key in export.components else name
        actions.append({"name": target, "action": action, "kind": source.kind, "source": source.path})
    for name in comparison.added:
        found = export.components[name.lower()]
        removable = remove_unlisted and found.type != DOCUMENT
        actions.append({"name": name, "action": "remove" if removable else "keep",
                        "kind": "unlisted", "source": None, "type": found.type})
    return actions, comparison.recased


def changes(actions: Sequence[dict[str, object]]) -> int:
    return sum(item["action"] in ("import", "replace", "remove") for item in actions)


def summary(actions: Sequence[dict[str, object]]) -> list[str]:
    def names(*kinds: str) -> str:
        return ", ".join(str(item["name"]) for item in actions if item["action"] in kinds) or "-"
    return [f"added={names('import')}", f"changed={names('replace')}", f"removed={names('remove')}",
            f"kept={names('keep')}", f"unchanged={names('unchanged')}"]


def verify(expected: dict[str, Source], before: Export, after: Export,
           actions: Sequence[dict[str, object]]) -> list[str]:
    """Findings, empty when the synchronised workbook holds what the plan says."""
    comparison = compare(expected, after)
    findings = comparison.mismatched + comparison.details
    kept = {str(item["name"]).lower() for item in actions if item["action"] == "keep"}
    removed = {str(item["name"]).lower() for item in actions if item["action"] == "remove"}
    for key in sorted(kept):
        old, new = before.components.get(key), after.components.get(key)
        if new is None or old is None or not same_code(old.component.body, new.component.body):
            findings.append(f"{key}: kept, but changed or gone after the synchronisation")
    for key in sorted(removed):
        if key in after.components:
            findings.append(f"{key}: still in the workbook after its removal")
    unexpected = [name for name in comparison.added if name.lower() not in kept | removed]
    findings += [f"{name}: in the workbook after the synchronisation, but not planned" for name in unexpected]
    return findings


# --- drift and write-source ----------------------------------------------------------


def source_text(source: Source, exported: Exported) -> bytes:
    """The new source of a component from its export, with CRLF line ends.

    A module takes the whole exported file; a document module keeps its
    source header and takes the exported code."""
    if source.kind == "document":
        lines = [*source.component.header, *exported.component.body]
    else:
        lines = [*exported.component.header, *exported.component.body]
    text = "\r\n".join(lines) + "\r\n"
    try:
        return text.encode("ascii")
    except UnicodeEncodeError as error:
        raise Refused(f"{source.path}: the workbook's code holds a non-ASCII character "
                      f"({error.object[error.start]!r}); VBA source must be ASCII") from error


def local_changes(root: Path, paths: Sequence[str]) -> list[str]:
    if not paths:
        return []
    output = git(root, "status", "--porcelain", "--untracked-files=no", "--", *paths)
    return [line for line in output.decode("utf-8", errors="replace").splitlines() if line.strip()]


def write_source(root: Path, expected: dict[str, Source], export: Export,
                 comparison: Comparison) -> list[str]:
    """Write each changed component of the configuration; returns the paths."""
    changed = [source for source in expected.values() if source.component.name in comparison.changed]
    paths = [source.path for source in changed]
    dirty = local_changes(root, paths)
    if dirty:
        raise Refused("local changes to files the export would overwrite; commit, stash or "
                      "discard them first: " + "; ".join(dirty))
    texts = {source.path: source_text(source, export.components[target_key(source, export)])
             for source in changed}
    for path, data in texts.items():
        (root / path).write_bytes(data)
    return paths


def drift(root: Path, commit: str, name: str, folder: Path, workbook: Path | None,
          write: bool) -> tuple[list[str], int]:
    expected = sources(root, commit, name)
    export = read_export(folder)
    head = git(root, "rev-parse", "HEAD").decode().strip()
    clean = "n/a (not the checked-out commit)"
    if commit == head:
        clean = "no" if git(root, "status", "--porcelain", "--untracked-files=no").strip() else "yes"
    lines = [f"source_commit={commit}", f"source_clean={clean}", f"configuration={name}"]
    if write and workbook is None:
        raise Refused("--write-source needs --workbook, so that the export is bound to its workbook")
    if write and commit != head:
        raise Refused("--write-source compares with the checked-out commit only")
    if workbook is not None:
        identify(root, commit, name, workbook)
    lines.append(f"workbook={export.workbook.get('name')}; sha256={export.workbook.get('sha256')}; "
                 f"code_name={export.code_name}; binding={binding(export, workbook)}")
    comparison = compare(expected, export)
    if comparison.mismatched:
        raise Refused("; ".join(comparison.mismatched))
    lines += [f"added={', '.join(comparison.added) or '-'}",
              f"removed={', '.join(comparison.removed) or '-'}",
              f"changed={', '.join(comparison.changed) or '-'}",
              f"unchanged={len(comparison.unchanged)}; recased_lines={comparison.recased}"]
    lines += [f"detail={detail}" for detail in comparison.details]
    if write:
        lines += [f"written={path}" for path in write_source(root, expected, export, comparison)]
    remaining = comparison.added or comparison.removed or (comparison.changed and not write)
    result = "DRIFT" if remaining else "WRITTEN" if comparison.changed else "MATCH"
    lines.append(f"RESULT={result}")
    return lines, 1 if remaining else 0


# --- Command line -------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="the repository (default: this one)")
    parser.add_argument("--commit", default="HEAD", help="the source commit (default: HEAD)")
    parser.add_argument("--configuration", default="prototype")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("identify", help="refuse a workbook of another configuration")
    command.add_argument("--workbook", type=Path, required=True)
    command = commands.add_parser("plan", help="plan a synchronisation from the export before it")
    command.add_argument("--export", type=Path, required=True)
    command.add_argument("--out", type=Path, required=True, help="the plan file to write (JSON)")
    command.add_argument("--remove-unlisted", action="store_true",
                         help="remove standard and class modules that the configuration does not list")
    command = commands.add_parser("verify", help="check the export after a synchronisation")
    command.add_argument("--before", type=Path, required=True)
    command.add_argument("--after", type=Path, required=True)
    command.add_argument("--plan", type=Path, required=True)
    command = commands.add_parser("drift", help="compare an export with the commit")
    command.add_argument("--export", type=Path, required=True)
    command.add_argument("--workbook", type=Path, help="the exported workbook, to verify the binding")
    command.add_argument("--write-source", action="store_true",
                         help="write the changed components into the working tree")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        commit = git(root, "rev-parse", "--verify", f"{args.commit}^{{commit}}").decode().strip()
        if args.command == "identify":
            lines, code = identify(root, commit, args.configuration, args.workbook), 0
        elif args.command == "plan":
            export = read_export(args.export)
            actions, recased = plan(sources(root, commit, args.configuration), export, args.remove_unlisted)
            result = {"format": PLAN_FORMAT, "commit": commit, "configuration": args.configuration,
                      "workbook": export.workbook, "code_name": export.code_name,
                      "actions": actions, "changes": changes(actions), "recased_lines": recased}
            args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            lines, code = [*summary(actions), f"changes={changes(actions)}; recased_lines={recased}"], 0
        elif args.command == "verify":
            planned = json.loads(args.plan.read_text(encoding="utf-8"))
            findings = verify(sources(root, commit, args.configuration), read_export(args.before),
                              read_export(args.after), planned["actions"])
            lines = [f"finding={finding}" for finding in findings]
            lines.append(f"RESULT={'FAIL' if findings else 'PASS'}")
            code = 1 if findings else 0
        else:
            lines, code = drift(root, commit, args.configuration, args.export, args.workbook,
                                args.write_source)
    except Refused as error:
        print(f"REFUSED: {error}")
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
