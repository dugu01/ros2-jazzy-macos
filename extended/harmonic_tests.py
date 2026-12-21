#!/usr/bin/env python3
"""Run CTest on each installed Harmonic package, accounting for the whole manifest.

ONLY_FAILED=1 repeats failed tests only.
"""
import csv
from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET

from sdf_catalog import prepare

HERE = Path(__file__).resolve().parent
WS = HERE / "harmonic"
PREFIX = HERE.parent / ".pixi/envs/default"
EXTRA = HERE / "support/.pixi/envs/default"


def ruby_tests():
    """Give two Ruby tests of gz-math the random numbers of Apple's C++ library, as upstream does for the C++ tests.

    The values were calculated separately with the generator and distribution of the standard library.
    """
    build = WS / "build/gz-math7"
    commands = build / "src/ruby/CTestTestfile.cmake"
    if not commands.is_file():
        return
    text = commands.read_text()
    for name, old, new in [("Rand", "i == 11", "i == 15"),
                           ("GaussMarkovProcess", "gmp.Value() + 3.99148", "gmp.Value() + 4.927867")]:
        source = WS / f"src/gz-math/src/ruby/{name}_TEST.rb"
        test = source.read_text()
        if test.count(old) != 1:
            raise ValueError(f"Unexpected content of {source}")
        copy = build / f"src/ruby/{name}_TEST.rb"
        copy.write_text(test.replace(old, new))
        text = text.replace(f'"{source}"', f'"{copy}"')
    commands.write_text(text)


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
        PKG_CONFIG_PATH=f"{install}/lib/pkgconfig:{PREFIX}/lib/pkgconfig:{EXTRA}/lib/pkgconfig",
        PYTHONNOUSERSITE="1", CMAKE_BUILD_PARALLEL_LEVEL="1", CTEST_PARALLEL_LEVEL="1",
    )
    ruby_tests()
    if (WS / 'build/sdformat14/sdf/1.11/root.xsd').is_file():
        environment['XML_CATALOG_FILES'] = str(prepare())
    environment.update(
        GZ_IP='127.0.0.1', GZ_PARTITION=f'harmonic_test_{os.getpid()}',
        PYTHONPATH=f"{HERE}/.cache/python:{install}/lib/python",
        GDAL_DRIVER_PATH=str(EXTRA / 'lib/gdalplugins'), GDAL_DATA=str(EXTRA / 'share/gdal'),
        PROJ_DATA=str(EXTRA / 'share/proj'), QT_PLUGIN_PATH=str(PREFIX / 'plugins'),
        HOME=str(HERE / '.cache/gz-test-home'),
    )
    Path(environment['HOME']).mkdir(parents=True, exist_ok=True)
    subprocess.run([str(PREFIX / 'bin/python'), str(HERE.parent / 'checks/qt/plugins.py')],
                   env=environment, check=True)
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
            last = build / "Testing/Temporary"
            again = []
            if os.environ.get("ONLY_FAILED") == "1" and (last / "LastTest.log").is_file():
                failures = last / "LastTestsFailed.log"
                if not failures.is_file() or not failures.stat().st_size:
                    writer.writerow([name, "passed before", "-", "-", "-", "-"])
                    print(name, "passed before", flush=True)
                    continue
                again = ["--rerun-failed"]
            junit = reports / f"{name}.xml"
            with (reports / f"{name}.log").open("w") as log:
                status = subprocess.run(
                    [str(PREFIX / "bin/ctest"), "--test-dir", str(build), "-j1",
                     "--output-on-failure", "--output-junit", str(junit), *again],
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
