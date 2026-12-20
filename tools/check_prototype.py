#!/usr/bin/env python3
"""Check the layout of the ported prototype: its port record, its VBA project
manifest and the paths of its Windows tooling (#183).

Static, like the other repository gates: nothing is built, compiled or run,
and no Excel is needed or claimed. Three parts:

- port: docs/prototype/PORT_MANIFEST.json maps every member of the original
  archive, whose SHA-256 it records, to one tracked destination; the hashes of
  the archive, of its members and of docs/prototype/INTAKE_SHA256.json agree.
  The intake records under docs/prototype/ and the prototype fixtures under
  tests/fixtures/prototype/ and tests/expected/prototype/ that the port kept
  byte for byte still hold the archive's bytes: nothing regenerates or repairs
  them. Each fixture folder holds only those files and a README.md that labels
  them unvalidated.
- projects: each configuration of tools/vba-projects.json names the approved
  source template and tracked components in their homes, each once, with
  distinct VB_Names; every macro its buttons call is a public Sub of a listed
  module; every component under src/ belongs to a configuration, so that no
  build leaves one out.
- packaging: each tools/*.cmd launcher starts the tracked script of its own
  name; every tools\\ path the Windows scripts name is tracked, except on an
  attribution line, which cites NOTICE.md; workbooks built under build/ and
  test-results/ are ignored by Git, the source template is not.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from check_vba_source import APPROVED_WORKBOOKS, VB_NAME
from vba_lexer import Finding, read_component, report, strip_code, tracked_files

ROOT = Path(__file__).resolve().parents[1]

PORT_MANIFEST = "docs/prototype/PORT_MANIFEST.json"
ARCHIVE = "docs/prototype/K-CVA-Prototype.zip"
ARCHIVE_FOLDER = "K-CVA-Prototype/"
INTAKE = "docs/prototype/INTAKE_SHA256.json"
INTAKE_MEMBER = "SHA256.json"  # the archive's own hash list, which does not list itself
ENTRY_KEYS = frozenset({"source", "destination", "source_sha256", "ported_sha256",
                        "byte_identical"})
# Destinations that keep the archive's bytes when the port kept them.
FROZEN = ("docs/prototype/", "tests/fixtures/prototype/", "tests/expected/prototype/")
FIXTURE_FOLDERS = ("tests/fixtures/prototype/", "tests/expected/prototype/")
LABEL = "README.md"
LABEL_WORD = "unvalidated"

PROJECTS = "tools/vba-projects.json"
MODULE_HOMES = ("src/core/", "src/modules/", "src/workbook/", "tests/modules/")
DOCUMENT_HOME = "src/workbook/"
PRODUCTION = "src/"
COMPONENT_SUFFIXES = (".bas", ".cls", ".frm")
# A Sub without Private or Friend is public in a standard module.
PUBLIC_SUB = re.compile(r"^[ \t]*(?:Public[ \t]+)?Sub[ \t]+([A-Za-z]\w*)[ \t]*\(", re.I)

TOOLS = "tools/"
LAUNCHER = re.compile(r'^set "SCRIPT=%~dp0([^"]+)"[ \t]*$', re.I | re.M)
TOOL_PATH = re.compile(r"\btools[\\/]([A-Za-z0-9_.-]+\.(?:py|ps1|psm1|cmd|json))\b", re.I)
SCRIPT_ROOT_PATH = re.compile(r"Join-Path[ \t]+\$PSScriptRoot[ \t]+'([^']+)'", re.I)
IGNORED = ("build/K-CVA.xlsm", "test-results/K-CVA.xlsm")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def holds(data: bytes, digest: str) -> bool:
    """True when the bytes, or their Git-normalized LF form, have the digest:
    a Windows checkout may hold text with CRLF."""
    return sha256(data) == digest or sha256(data.replace(b"\r\n", b"\n")) == digest


def repository_path(value: object, where: str, findings: list[Finding]) -> str | None:
    """The value as a repository-relative path with / separators, or None."""
    if not isinstance(value, str) or not value:
        findings.append(Finding(where, None, f"{value!r} is not a path"))
        return None
    parts = value.split("/")
    if "\\" in value or value.startswith("/") or re.match(r"^[A-Za-z]:", value) \
            or any(part in {"", ".", ".."} for part in parts):
        findings.append(Finding(where, None, f"{value!r} is not a repository-relative "
                                             "path with / separators"))
        return None
    return value


def load_json(root: Path, path: str, findings: list[Finding]) -> Any:
    try:
        return json.loads((root / path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        findings.append(Finding(path, None, f"cannot be read as JSON: {error}"))
        return None


def tracked_file(path: str, where: str, tracked: set[str], findings: list[Finding]) -> bool:
    if path not in tracked:
        findings.append(Finding(where, None, f"{path} is not tracked by Git"))
        return False
    return True


# --- The port record ----------------------------------------------------------------


def archive_members(root: Path, findings: list[Finding]) -> dict[str, bytes]:
    """The archive's files by path below its top folder."""
    try:
        with zipfile.ZipFile(root / ARCHIVE) as archive:
            members: dict[str, bytes] = {}
            for info in archive.infolist():
                if info.is_dir():
                    continue
                if not info.filename.startswith(ARCHIVE_FOLDER):
                    findings.append(Finding(ARCHIVE, None, f"{info.filename} is outside "
                                                           f"{ARCHIVE_FOLDER}"))
                    continue
                members[info.filename[len(ARCHIVE_FOLDER):]] = archive.read(info)
            return members
    except (OSError, zipfile.BadZipFile) as error:
        findings.append(Finding(ARCHIVE, None, f"cannot be read as a ZIP archive: {error}"))
        return {}


def check_intake(root: Path, members: dict[str, bytes], findings: list[Finding]) -> None:
    intake = load_json(root, INTAKE, findings)
    if intake is None:
        return
    if not isinstance(intake, dict):
        findings.append(Finding(INTAKE, None, "is not an object of member hashes"))
        return
    expected = {name: sha256(data) for name, data in members.items() if name != INTAKE_MEMBER}
    for name in sorted(set(expected) | set(intake)):
        if name not in intake:
            findings.append(Finding(INTAKE, None, f"does not list archive member {name}"))
        elif name not in expected:
            findings.append(Finding(INTAKE, None, f"lists {name}, which the archive lacks"))
        elif intake[name] != expected[name]:
            findings.append(Finding(INTAKE, None, f"{name}: its hash differs from the archive's"))


def check_entry(root: Path, index: int, entry: object, members: dict[str, bytes],
                tracked: set[str], seen: dict[str, set[str]],
                findings: list[Finding]) -> str | None:
    """Check one file of the port record; return its destination if it kept the
    archive's bytes."""
    where = f"{PORT_MANIFEST} files[{index}]"
    if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS:
        findings.append(Finding(where, None, f"must have exactly the keys {sorted(ENTRY_KEYS)}"))
        return None
    source = repository_path(entry["source"], where, findings)
    destination = repository_path(entry["destination"], where, findings)
    identical = entry["byte_identical"]
    if not isinstance(identical, bool):
        findings.append(Finding(where, None, "byte_identical must be true or false"))
        return None
    if source is not None:
        if source in seen["source"]:
            findings.append(Finding(where, None, f"source {source} is listed twice"))
        seen["source"].add(source)
        if source not in members:
            findings.append(Finding(where, None, f"source {source} is not in the archive"))
        elif entry["source_sha256"] != sha256(members[source]):
            findings.append(Finding(where, None, f"source_sha256 of {source} differs from "
                                                 "the archive's"))
    if identical and entry["source_sha256"] != entry["ported_sha256"]:
        findings.append(Finding(where, None, "byte_identical, but its two hashes differ"))
    if destination is None:
        return None
    if destination in seen["destination"]:
        findings.append(Finding(where, None, f"destination {destination} is listed twice"))
    seen["destination"].add(destination)
    if not tracked_file(destination, where, tracked, findings):
        return None
    if identical and destination.startswith(FROZEN):
        if not holds((root / destination).read_bytes(), str(entry["source_sha256"])):
            findings.append(Finding(destination, None, "differs from the archive member "
                                    f"{source}; the port kept it byte for byte, and intake "
                                    "records and prototype fixtures are never regenerated "
                                    "or repaired"))
        return destination
    return None


def check_port(root: Path, tracked: set[str], findings: list[Finding]) -> int:
    manifest = load_json(root, PORT_MANIFEST, findings)
    if manifest is None:
        return 0
    if not tracked_file(ARCHIVE, PORT_MANIFEST, tracked, findings):
        return 0
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), list):
        findings.append(Finding(PORT_MANIFEST, None, "must be an object with a files list"))
        return 0
    if manifest.get("archive_sha256") != sha256((root / ARCHIVE).read_bytes()):
        findings.append(Finding(PORT_MANIFEST, None, f"archive_sha256 differs from {ARCHIVE}"))
    members = archive_members(root, findings)
    check_intake(root, members, findings)
    seen: dict[str, set[str]] = {"source": set(), "destination": set()}
    kept = set()
    for index, entry in enumerate(manifest["files"]):
        destination = check_entry(root, index, entry, members, tracked, seen, findings)
        if destination is not None:
            kept.add(destination)
    for name in sorted(set(members) - seen["source"]):
        findings.append(Finding(PORT_MANIFEST, None, f"archive member {name} has no destination"))
    for folder in FIXTURE_FOLDERS:
        label = folder + LABEL
        for path in sorted(p for p in tracked if p.startswith(folder)):
            if path != label and path not in kept:
                findings.append(Finding(path, None, "only the intake fixtures, kept byte for "
                                                    f"byte, and {LABEL} belong in {folder}"))
        if label not in tracked:
            findings.append(Finding(label, None, "missing; it labels the intake fixtures "
                                                 f"{LABEL_WORD}"))
        elif LABEL_WORD not in (root / label).read_text(encoding="utf-8").lower():
            findings.append(Finding(label, None, f"must label the intake fixtures {LABEL_WORD}"))
    return len(manifest["files"])


# --- The VBA project manifest -------------------------------------------------------


def component_paths(selected: dict[str, Any], key: str, where: str, suffix: str,
                    homes: tuple[str, ...], tracked: set[str],
                    findings: list[Finding]) -> list[str]:
    listed = selected.get(key, [])
    if not isinstance(listed, list):
        findings.append(Finding(where, None, f"{key} must be a list of paths"))
        return []
    paths = []
    for value in listed:
        path = repository_path(value, where, findings)
        if path is None or not tracked_file(path, where, tracked, findings):
            continue
        if not path.endswith(suffix) or str(PurePosixPath(path).parent) + "/" not in homes:
            findings.append(Finding(where, None, f"{key}: {path} must be a {suffix} file in "
                                                 f"{' or '.join(homes)}"))
            continue
        paths.append(path)
    return paths


def public_subs(code: str) -> set[str]:
    names = set()
    for raw in code.splitlines():
        match = PUBLIC_SUB.match(strip_code(raw, blank_strings=True))
        if match:
            names.add(match.group(1).lower())
    return names


def check_configuration(root: Path, name: str, selected: object, tracked: set[str],
                        findings: list[Finding]) -> set[str]:
    """Check one configuration; return the component paths it lists."""
    where = f"{PROJECTS} configuration {name}"
    if not isinstance(selected, dict):
        findings.append(Finding(where, None, "must be an object"))
        return set()
    template = repository_path(selected.get("template"), where, findings)
    if template is not None and template not in APPROVED_WORKBOOKS:
        findings.append(Finding(where, None, f"template {template} is not the approved "
                                             f"source template ({', '.join(sorted(APPROVED_WORKBOOKS))})"))
    elif template is not None:
        tracked_file(template, where, tracked, findings)
    modules = component_paths(selected, "modules", where, ".bas", MODULE_HOMES, tracked, findings)
    documents = component_paths(selected, "document_modules", where, ".cls", (DOCUMENT_HOME,),
                                tracked, findings)
    if not modules:
        findings.append(Finding(where, None, "lists no module"))
    names: dict[str, str] = {}
    public: set[str] = set()
    for path in modules + documents:
        if path in names.values():
            findings.append(Finding(where, None, f"{path} is listed twice"))
            continue
        code = read_component(root, path)
        found = VB_NAME.search(code)
        vb_name = found.group(1) if found else PurePosixPath(path).stem
        if vb_name.lower() in names:
            findings.append(Finding(where, None, f"{path} and {names[vb_name.lower()]} share "
                                                 f"the VB_Name {vb_name}"))
        names[vb_name.lower()] = path
        if path.endswith(".bas"):
            public |= public_subs(code)
    buttons = selected.get("buttons")
    if buttons is not None:
        if not isinstance(buttons, dict) or not isinstance(buttons.get("sheet"), str) \
                or not buttons["sheet"] or not isinstance(buttons.get("name_prefix"), str) \
                or not isinstance(buttons.get("macros"), list):
            findings.append(Finding(where, None, "buttons must have a sheet, a name_prefix "
                                                 "and a list of macros"))
        else:
            for macro in buttons["macros"]:
                if not isinstance(macro, str) or macro.lower() not in public:
                    findings.append(Finding(where, None, f"button macro {macro!r} is not a "
                                                         "public Sub of a listed module"))
    return set(modules) | set(documents)


def check_projects(root: Path, tracked: set[str], findings: list[Finding]) -> int:
    manifest = load_json(root, PROJECTS, findings)
    if manifest is None:
        return 0
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1 \
            or not isinstance(manifest.get("configurations"), dict) \
            or not manifest["configurations"]:
        findings.append(Finding(PROJECTS, None, "must have schema_version 1 and at least one "
                                                "configuration"))
        return 0
    listed: set[str] = set()
    for name, selected in sorted(manifest["configurations"].items()):
        listed |= check_configuration(root, name, selected, tracked, findings)
    for path in sorted(tracked):
        if path.startswith(PRODUCTION) and path.endswith(COMPONENT_SUFFIXES) and path not in listed:
            findings.append(Finding(path, None, f"is in no configuration of {PROJECTS}; a build "
                                                "would leave it out"))
    return len(manifest["configurations"])


# --- The paths of the Windows tooling -----------------------------------------------


def ignored(root: Path, path: str) -> bool:
    completed = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", "--no-index", path],
                               capture_output=True, check=False)
    if completed.returncode > 1:
        raise RuntimeError(completed.stderr.decode("utf-8", errors="replace").strip())
    return completed.returncode == 0


def check_packaging(root: Path, tracked: set[str], findings: list[Finding]) -> int:
    scripts = sorted(p for p in tracked if p.startswith(TOOLS) and "/" not in p[len(TOOLS):]
                     and p.lower().endswith((".cmd", ".ps1", ".psm1")))
    for path in scripts:
        text = (root / path).read_text(encoding="utf-8", errors="replace")
        if path.lower().endswith(".cmd"):
            launched = LAUNCHER.findall(text)
            expected = PurePosixPath(path).stem + ".ps1"
            if launched != [expected]:
                findings.append(Finding(path, None, f'must start its own script once: set '
                                                    f'"SCRIPT=%~dp0{expected}"'))
        # An attribution line, which cites NOTICE.md, names another repository's files.
        lines = [line for line in text.splitlines() if "NOTICE.md" not in line]
        names = {name for line in lines for name in TOOL_PATH.findall(line)}
        names |= {name for line in lines for name in SCRIPT_ROOT_PATH.findall(line)}
        if path.lower().endswith(".cmd"):
            names |= set(LAUNCHER.findall(text))
        for name in sorted(names):
            if TOOLS + name not in tracked:
                findings.append(Finding(path, None, f"names tools\\{name}, which is not tracked"))
    for path in IGNORED:
        if not ignored(root, path):
            findings.append(Finding(".gitignore", None, f"must ignore the build output {path}"))
    for path in sorted(APPROVED_WORKBOOKS):
        if ignored(root, path):
            findings.append(Finding(".gitignore", None, f"must not ignore the source template "
                                                        f"{path}"))
    return len(scripts)


def check(root: Path) -> tuple[list[Finding], int, int, int]:
    tracked = set(tracked_files(root))
    findings: list[Finding] = []
    ported = check_port(root, tracked, findings)
    configurations = check_projects(root, tracked, findings)
    scripts = check_packaging(root, tracked, findings)
    return findings, ported, configurations, scripts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    findings, ported, configurations, scripts = check(args.root.resolve())
    return report("prototype-layout", findings,
                  f"{ported} ported file(s), {configurations} VBA configuration(s), "
                  f"{scripts} Windows script(s)")


if __name__ == "__main__":
    sys.exit(main())
