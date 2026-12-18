#!/usr/bin/env python3
"""Run CTest on each installed Harmonic package, accounting for the whole manifest."""
import csv
from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
WS = HERE / "harmonic"
PREFIX = HERE.parent / ".pixi/envs/default"
EXTRA = HERE / "support/.pixi/envs/default"


def main():
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        sys.exit("A native arm64 Mac is required.")
    install = WS / "install"
    environment = dict(os.environ)
    for var in ("DYLD_LIBRARY_PATH", "CMAKE_PREFIX_PATH", "PYTHONPATH", "RUBYLIB"):
        environment.pop(var, None)
    environment.update(
        PATH=f"{install}/bin:{PREFIX}/bin:{EXTRA}/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        CMAKE_PREFIX_PATH=f"{install}:{PREFIX}:{EXTRA}", GZ_CONFIG_PATH=f"{install}/share/gz",
        PYTHONNOUSERSITE="1", CMAKE_BUILD_PARALLEL_LEVEL="1", CTEST_PARALLEL_LEVEL="1",
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    reports = WS / "reports" / f"ctest-{stamp}-{os.getpid()}"
    reports.mkdir(parents=True)
    print(reports)
    incomplete = False
    with (HERE / "harmonic.tsv").open() as manifest, (reports / "coverage.tsv").open("w") as table:
        writer = csv.writer(table, delimiter="\t", lineterminator="\n")
        writer.writerow(["name", "state", "registered", "failed", "skipped", "disabled"])
        for row in csv.DictReader(manifest, delimiter="\t"):
            name = row["tag"].split("_")[0].replace("fuel-tools", "fuel_tools")
            build = WS / "build" / name
            rc = build / "colcon_build.rc"
            if not rc.is_file() or rc.read_text().strip() != "0":
                state = "build failed" if rc.is_file() else "build incomplete"
                writer.writerow([name, state, "-", "-", "-", "-"])
                print(name, state)
                incomplete = True
                continue
            junit = reports / f"{name}.xml"
            with (reports / f"{name}.log").open("w") as log:
                status = subprocess.run(
                    [str(PREFIX / "bin/ctest"), "--test-dir", str(build), "-j1",
                     "--output-on-failure", "--output-junit", str(junit)],
                    env=environment, cwd=WS, stdout=log, stderr=subprocess.STDOUT,
                ).returncode
            attrs = ET.parse(junit).getroot().attrib if junit.exists() else {}
            counts = [int(attrs.get(k, 0)) for k in ("tests", "failures", "skipped", "disabled")]
            if status != 0 or counts[1]:
                state = "tests failed"
            elif not counts[0]:
                state = "no test results"
            elif counts[2] or counts[3]:
                state = "partial"
            else:
                state = "passed"
            incomplete |= state != "passed"
            writer.writerow([name, state, *counts])
            print(name, state, *counts, flush=True)
    return int(incomplete)


if __name__ == "__main__":
    sys.exit(main())
