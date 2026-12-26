#!/usr/bin/env python3
"""Check the record of a workbook build against the commit it names.

tools/Build-CVA.ps1 builds the prototype workbook on a Windows host with
Excel and writes <workbook stem>.build.txt beside it. This reads that record
and checks it without Excel:

- source identity: the commit exists, the build ran from a clean checkout,
  and the record lists exactly the manifest, the template and the components
  of its configuration in tools/vba-projects.json at that commit, in order,
  each with the Git blob id it has there and the SHA-256 of its bytes as a
  checkout holds them (VBA components with CRLF line ends, as .gitattributes
  checks them out; the other files as Git stores them);
- the schema: one the checker knows and, when the commit holds
  tools/Build-CVA.ps1, the one that script writes; it decides the steps
  (schema 2 adds the date-window check of #277);
- the steps: every build step and prototype check appears once, in the
  order the script writes them; they ran in order until the first failure
  and not after it; the build, prototype_checks and outcome lines agree with
  them; a failed build names its step, and its workbook was not kept;
- the host: the Excel build and bitness and the Windows version are recorded
  whenever Excel started.

It proves only that the record is consistent with the commit. It does not
run Excel, and a PASS validates no CVA calculation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "tools/vba-projects.json"
SCRIPT = "tools/Build-CVA.ps1"
SCRIPT_SCHEMA = re.compile(r"schema=(k-cva-build/\d+)")


@dataclass(frozen=True)
class Layout:
    """The steps of a record schema: as the record lists them (the build steps,
    then the prototype checks) and as the script runs them (the workbook is
    saved after the prototype checks)."""

    build: tuple[str, ...]
    prototype: tuple[str, ...]

    @property
    def run_order(self) -> tuple[str, ...]:
        return self.build[:-1] + self.prototype + self.build[-1:]


_BUILD = ("start-excel", "open-template", "save-as", "import", "thisworkbook", "compile",
          "buttons", "save")
LAYOUTS = {
    "k-cva-build/1": Layout(_BUILD, ("prototype-assertions", "demo")),
    # #277: the calculation-date check runs between the catalogue and the sample portfolio
    "k-cva-build/2": Layout(_BUILD, ("prototype-assertions", "date-window", "demo")),
}
SCHEMA = "k-cva-build/2"
BUILD_STEPS = LAYOUTS[SCHEMA].build
PROTOTYPE_STEPS = LAYOUTS[SCHEMA].prototype
RUN_ORDER = LAYOUTS[SCHEMA].run_order
RESULTS = ("PASS", "FAIL", "NOT_RUN")
REQUIRED = ("schema", "built_at", "source_commit", "source_clean", "configuration",
            "destination", "simulated_failure", "excel_build", "excel_bitness", "excel_os",
            "windows", "build", "prototype_checks", "workbook", "outcome")
HOST_FIELDS = ("excel_build", "excel_bitness", "windows")
# Line ends as .gitattributes checks the recorded files out: VBA components
# with CRLF; the manifest (eol=lf) and the template (binary) as Git stores them.
CRLF_SUFFIXES = (".bas", ".cls", ".frm")
ASSERTIONS = re.compile(r"^(\d+)/(\d+) TestCatalogue rows PASS$")
DATES = re.compile(r"^(\d+)/(\d+) calculation dates as expected: \S")


@dataclass
class Record:
    """The parsed record: single keys, file lines and step lines, in order."""

    values: dict[str, str] = field(default_factory=dict)
    files: list[dict[str, str]] = field(default_factory=list)
    steps: list[dict[str, str]] = field(default_factory=list)


def git(root: Path, *args: str) -> bytes:
    completed = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)
    if completed.returncode:
        raise RuntimeError(completed.stderr.decode("utf-8", errors="replace").strip())
    return completed.stdout


def fields(text: str) -> dict[str, str]:
    """The "; "-separated name=value fields of one line."""
    found: dict[str, str] = {}
    for part in text.split("; "):
        name, _, value = part.partition("=")
        found[name] = value
    return found


def parse(text: str, findings: list[str]) -> Record:
    record = Record()
    for number, line in enumerate(text.splitlines(), start=1):
        key, sep, value = line.partition("=")
        if not sep:
            findings.append(f"line {number} is not name=value: {line!r}")
        elif key == "file":
            record.files.append(fields(line))
        elif key == "step":
            record.steps.append(fields(line))
        elif key in record.values:
            findings.append(f"line {number} repeats {key}")
        else:
            record.values[key] = value
    return record


def expected_files(root: Path, commit: str, configuration: str,
                   findings: list[str]) -> list[tuple[str, str]]:
    """(kind, path) of the files a build of the configuration records, in order."""
    try:
        manifest = json.loads(git(root, "show", f"{commit}:{MANIFEST}"))
    except (RuntimeError, ValueError) as error:
        findings.append(f"{MANIFEST} cannot be read at {commit}: {error}")
        return []
    selected = manifest.get("configurations", {}).get(configuration)
    if not isinstance(selected, dict):
        findings.append(f"{MANIFEST} at {commit} has no configuration {configuration!r}")
        return []
    files = [("manifest", MANIFEST), ("template", str(selected.get("template", "")))]
    files += [("module", str(path)) for path in selected.get("modules", [])]
    files += [("document", str(path)) for path in selected.get("document_modules", [])]
    return files


def checkout_sha256(path: str, data: bytes) -> str:
    """The SHA-256 of a committed file's bytes as a checkout of it holds them."""
    if path.lower().endswith(CRLF_SUFFIXES):
        data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return hashlib.sha256(data).hexdigest()


def check_files(root: Path, commit: str, record: Record, findings: list[str]) -> None:
    expected = expected_files(root, commit, record.values.get("configuration", ""), findings)
    listed = [(entry.get("kind", ""), entry.get("file", "")) for entry in record.files]
    if expected and listed != expected:
        missing = [path for kind, path in expected if (kind, path) not in listed]
        extra = [path for kind, path in listed if (kind, path) not in expected]
        detail = "; ".join(part for part in (
            f"missing {', '.join(missing)}" if missing else "",
            f"not in the configuration {', '.join(extra)}" if extra else "",
            "out of order" if not missing and not extra else "") if part)
        findings.append(f"the files listed differ from the configuration at {commit}: {detail}")
    for entry in record.files:
        path = entry.get("file", "")
        try:
            blob = git(root, "rev-parse", f"{commit}:{path}").decode().strip()
        except RuntimeError:
            findings.append(f"{path} does not exist at {commit}")
            continue
        if entry.get("blob") != blob:
            findings.append(f"{path}: blob {entry.get('blob')} is not {blob}, its blob at {commit}")
        digest = checkout_sha256(path, git(root, "cat-file", "blob", blob))
        if entry.get("sha256") != digest:
            findings.append(f"{path}: sha256 {entry.get('sha256')} is not {digest}, the SHA-256 "
                            f"of its checkout at {commit}")


def check_steps(record: Record, findings: list[str], layout: Layout) -> dict[str, str]:
    """The result of each step, after checking their order and consistency."""
    names = [step.get("step", "") for step in record.steps]
    if names != list(layout.build + layout.prototype):
        findings.append(f"the steps are {', '.join(names) or 'none'}, not "
                        f"{', '.join(layout.build + layout.prototype)}")
    results: dict[str, str] = {}
    for step in record.steps:
        name, result = step.get("step", ""), step.get("result", "")
        if result not in RESULTS:
            findings.append(f"step {name}: result {result!r} is not one of {', '.join(RESULTS)}")
        group = "prototype-check" if name in layout.prototype else "build"
        if step.get("group") != group:
            findings.append(f"step {name}: group {step.get('group')!r} is not {group}")
        results[name] = result
    run_order = layout.run_order
    failed = [name for name in run_order if results.get(name) == "FAIL"]
    if len(failed) > 1:
        findings.append(f"more than one step failed: {', '.join(failed)}")
    stop = run_order.index(failed[0]) if failed else len(run_order)
    skipped = [name for name in run_order[:stop] if results.get(name, "NOT_RUN") != "PASS"]
    if skipped:
        where = f"before the failed step {failed[0]}" if failed else "although no step failed"
        findings.append(f"steps that did not pass {where}: {', '.join(skipped)}")
    after = [name for name in run_order[stop + 1:] if results.get(name, "NOT_RUN") != "NOT_RUN"]
    if after:
        findings.append(f"steps that ran after the failed step {failed[0]}: {', '.join(after)}")
    for name, pattern in (("prototype-assertions", ASSERTIONS), ("date-window", DATES)):
        if name not in layout.prototype or results.get(name) != "PASS":
            continue
        detail = next((step.get("detail", "") for step in record.steps
                       if step.get("step") == name), "")
        counted = pattern.match(detail)
        if not counted or counted.group(1) != counted.group(2):
            findings.append(f"{name} passed with detail {detail!r}")
    return results


def check_outcome(record: Record, results: dict[str, str], findings: list[str],
                  layout: Layout) -> None:
    values = record.values
    failed = [name for name in layout.run_order if results.get(name) == "FAIL"]
    build = "PASS" if all(results.get(name) == "PASS" for name in layout.build) else "FAIL"
    checks = "PASS" if all(results.get(name) == "PASS" for name in layout.prototype) else "FAIL"
    if values.get("build") != build:
        findings.append(f"build is {values.get('build')!r}, but its steps give {build}")
    if values.get("prototype_checks", "").split(";")[0] != checks:
        findings.append(f"prototype_checks is {values.get('prototype_checks')!r}, but its steps "
                        f"give {checks}")
    outcome = "FAIL" if failed or build != "PASS" or checks != "PASS" else "PASS"
    if values.get("outcome") != outcome:
        findings.append(f"outcome is {values.get('outcome')!r}, but the steps give {outcome}")
    simulated = values.get("simulated_failure", "")
    if outcome == "PASS":
        if values.get("workbook") != "kept":
            findings.append(f"a passed build reports workbook={values.get('workbook')!r}")
        if simulated != "none":
            findings.append(f"a passed build reports simulated_failure={simulated!r}")
        if "failed_step" in values or "failure" in values:
            findings.append("a passed build reports a failed step")
        return
    if failed and values.get("failed_step") != failed[0]:
        findings.append(f"failed_step is {values.get('failed_step')!r}, not {failed[0]}")
    if not values.get("failure"):
        findings.append("a failed build does not say why")
    if values.get("workbook") not in ("removed", "not created"):
        findings.append(f"a failed build left its workbook: workbook={values.get('workbook')!r}")
    if simulated != "none" and failed and simulated != failed[0]:
        findings.append(f"simulated_failure is {simulated}, but {failed[0]} failed")


def check(root: Path, commit: str, path: Path) -> list[str]:
    findings: list[str] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        return [f"{path} cannot be read: {error}"]
    record = parse(text, findings)
    values = record.values
    findings += [f"{key} is missing" for key in REQUIRED if key not in values]
    schema = values.get("schema", SCHEMA)
    if schema not in LAYOUTS:
        findings.append(f"schema is {schema!r}, not one of {', '.join(LAYOUTS)}")
        schema = SCHEMA
    else:
        try:
            written = SCRIPT_SCHEMA.search(git(root, "show", f"{commit}:{SCRIPT}").decode(
                "utf-8", errors="replace"))
        except RuntimeError:
            written = None  # the commit has no build script to compare with
        if written and written.group(1) != schema:
            findings.append(f"schema is {schema}, but {SCRIPT} at {commit} writes "
                            f"{written.group(1)}")
    layout = LAYOUTS[schema]
    if values.get("source_commit", commit) != commit:
        findings.append(f"source_commit is {values['source_commit']}, not {commit}")
    if values.get("source_clean", "yes") != "yes":
        findings.append("the build did not run from a clean checkout")
    check_files(root, commit, record, findings)
    results = check_steps(record, findings, layout)
    if results.get("start-excel") == "PASS":
        findings += [f"{key} is empty although Excel started" for key in HOST_FIELDS
                     if key in values and not values[key]]
    check_outcome(record, results, findings, layout)
    return findings


def report(commit: str, path: Path, findings: list[str]) -> str:
    lines = [f"Record: {path}", f"Source commit: {commit}"]
    lines += [f"FAIL: {finding}" for finding in findings]
    status = "FAIL" if findings else "PASS"
    lines.append(f"build-record: {status} (the record is checked against the commit; Excel is "
                 "not run here and no CVA calculation is validated)")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("record", type=Path, help="the .build.txt file written by Build-CVA.ps1")
    parser.add_argument("--commit", help="the commit expected; default: the record's own")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    named = args.commit
    if named is None:
        try:
            named = parse(args.record.read_text(encoding="utf-8"), []).values.get(
                "source_commit", "")
        except OSError as error:
            print(f"FAIL: {args.record} cannot be read: {error}")
            return 1
    try:
        commit = git(root, "rev-parse", "--verify", f"{named}^{{commit}}").decode().strip()
    except RuntimeError as error:
        print(f"FAIL: commit {named!r} not found: {error}")
        return 1
    findings = check(root, commit, args.record)
    print(report(commit, args.record, findings))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
