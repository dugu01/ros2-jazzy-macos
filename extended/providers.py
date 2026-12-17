#!/usr/bin/env python3
"""Audit external keys against pinned macOS recipe metadata, without installing anything."""
import collections
import csv
import json
from pathlib import Path
import subprocess
import sys

import yaml

HERE = Path(__file__).resolve().parent
ROSDISTRO = "ros/rosdistro/751650aecd975a4cf269044e56d59471ea5c7c18/rosdep"
ROBOSTACK = "RoboStack/robostack/6380a6b670c6ac6432f08dfefadc8b880a05b2ff/shared"


def rules(repository, name):
    directory = HERE / ".cache" / repository.split("/")[2]
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.yaml"
    if not path.exists():
        url = f"https://raw.githubusercontent.com/{repository}/{name}.yaml"
        data = subprocess.check_output(["curl", "--fail", "--silent", "--show-error",
                                        "--max-time", "60", url])
        path.write_bytes(data)
    return yaml.safe_load(path.read_bytes())


def main():
    consumers = collections.defaultdict(list)
    with (HERE / "dependencies.tsv").open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            for key in row["external"].split():
                consumers[key].append(row["name"])
    # Respect the precedence in rosdep/sources.list.d/20-default.list.
    native = {}
    for file in ["osx-homebrew", "base", "python", "ruby"]:
        for key, mapping in rules(ROSDISTRO, file).items():
            if "osx" in mapping:
                native.setdefault(key, mapping["osx"])
    conda = rules(ROBOSTACK, "robostack")
    records = Path(sys.prefix) / "conda-meta"
    if not records.is_dir():
        sys.exit("Run with the workspace Pixi Python to compare Conda records.")
    installed = {json.loads(path.read_text())["name"] for path in records.glob("*.json")}
    if "python" not in installed:
        sys.exit("Incomplete package records")
    counts = collections.Counter()
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(["key", "rosdep_osx", "robostack_osx", "conda_names_found", "consumers"])
    for key, names in sorted(consumers.items()):
        managers = [k for k, v in native.get(key, {}).items() if v.get("packages")]
        osx = ",".join(sorted(managers)) or ("empty" if key in native else "missing")
        rule = conda.get(key, {}).get("robostack")
        if isinstance(rule, dict):
            rule = rule.get("osx")
        if rule:
            candidates = {pkg.split()[0] for pkg in rule}
            stack = "qt6" if "qt6-main" in candidates else "listed"
            match = f"{len(candidates & installed)}/{len(candidates)}"
        else:
            stack = "missing" if rule is None else "empty"
            match = "-"
        counts[f"rosdep:{osx}"] += 1
        counts[f"robostack:{stack}"] += 1
        writer.writerow([key, osx, stack, match, " ".join(sorted(names))])
    print(dict(sorted(counts.items())), file=sys.stderr)


if __name__ == "__main__":
    main()
