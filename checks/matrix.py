"""Snapshot package evidence, including skipped, blocked and marker-only jobs."""
import csv
from collections import Counter, defaultdict
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results'


def read_rc(path):
    if not path.is_file():
        return None
    # File providers can briefly return EOF during local materialization.
    # Never classify an empty response as a failing or successful build.
    for delay in (0, 0.1, 0.5):
        if delay:
            time.sleep(delay)
        value = path.read_text().strip()
        if value:
            return value
    raise RuntimeError(f'Empty return code in {path}. Restore the file and rerun the audit.')


def xml_results(directory):
    counts = Counter()
    seen = set()
    files = list((directory / 'test_results').rglob('*.xml'))
    files += list(directory.glob('pytest.xml'))
    for path in files:
        if path.resolve() in seen:
            continue
        seen.add(path.resolve())
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            counts['unreadable'] += 1
            continue
        for case in tree.iter('testcase'):
            if case.find('failure') is not None or case.find('error') is not None:
                counts['fail'] += 1
            elif case.find('skipped') is not None or case.get('status') == 'notrun':
                counts['skip'] += 1
            else:
                counts['pass'] += 1
    return counts


def write_table(name, headers, rows):
    path = OUT / name
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', newline='') as out:
        writer = csv.writer(out, delimiter='\t', lineterminator='\n')
        writer.writerow(headers)
        writer.writerows(rows)
    tmp.replace(path)


def main():
    OUT.mkdir(exist_ok=True)
    discovered = set((OUT / 'discovered.txt').read_text().split())
    entries = {}
    deps = defaultdict(set)
    trees = ('src', 'macos/drivers', 'macos/tests')
    for path in sorted(file for tree in trees for file in (ROOT / tree).rglob('package.xml')):
        node = ET.parse(path).getroot()
        name = node.findtext('name')
        assert name not in entries, name
        entries[name] = (path, node)
        for child in node:
            if child.tag == 'depend' or child.tag.endswith('_depend'):
                deps[child.text.strip()].add((name, child.tag, child.get('condition', '')))
    rows, counts, totals = [], Counter(), Counter()
    for name in sorted(set(entries) | discovered):
        path, node = entries.get(name, (None, None))
        directory = ROOT / 'build' / name
        is_indexed = (ROOT / 'install/share/ament_index/resource_index/packages' / name).is_file()
        version = node.findtext('version') if node is not None else ''
        function = (' '.join(' '.join(node.find('description').itertext()).split())
                    if node is not None else 'URDF C++ headers (CMake-only project)')
        impl = 'Upstream source targeting Darwin arm64'
        notes = []
        if path and path.is_relative_to(ROOT / 'macos'):
            impl = 'macOS addition, adapted from ros2-macos'
            notes.append('Outside the 369 upstream Jazzy manifests')
        if name == 'usb_cam':
            notes.append('AVFoundation driver. Physical camera validation required')
        build = read_rc(directory / 'colcon_build.rc')
        test = read_rc(directory / 'colcon_test.rc')
        if name not in discovered:
            state = 'undiscovered'
            for parent in path.parents:
                if parent == ROOT:
                    break
                for key in ['COLCON_IGNORE', 'AMENT_IGNORE', 'CATKIN_IGNORE']:
                    if (parent / key).exists():
                        notes.append(str((parent / key).relative_to(ROOT)))
        elif build is None:
            state = 'incomplete' if directory.exists() else 'pending'
        elif build != '0':
            state = 'failed'
            notes.append('colcon build rc=' + build)
        else:
            state = 'built'
            if not is_indexed:
                notes.append('no ament index marker, check project type and artifacts')
        cache = directory / 'CMakeCache.txt'
        if cache.exists():
            content = cache.read_text(errors='replace')
            for key in ['TRACETOOLS_DISABLED', 'LTTNGPY_DISABLED', 'TRACETOOLS_TRACEPOINTS_EXCLUDED']:
                if re.search(r'^' + key + r':BOOL=(1|TRUE|ON)$', content, re.M):
                    notes.append(key + ' ON')
                    state = 'limited' if state == 'built' else state
            for key in ['BUILD_TESTING', 'SECURITY', 'EPROSIMA_BUILD_TESTS', 'SYSTEM_TESTS']:
                if re.search(r'^' + key + r':BOOL=(0|FALSE|OFF)$', content, re.M):
                    notes.append(key + ' OFF')
                    if key == 'SECURITY' and name == 'fastrtps' and state == 'built':
                        state = 'limited'
            if re.search(r'^\w*(?:DIR|LIBRARY|INCLUDE_DIR):\w+=/opt/(homebrew|local|miniconda3)/',
                         content, re.M):
                notes.append('external prefix detected, inspect CMakeCache')
        if name in ('rmw_connextdds', 'rmw_connextddsmicro', 'rmw_connextdds_common'):
            if not list((ROOT / 'install/lib').glob(f'lib{name}*.dylib')):
                notes.append('No RTI SDK implementation found')
                if state == 'built':
                    state = 'limited'
        if name == 'tracetools':
            impl = 'Apple os_signpost'
            notes.append('No LTTng session or CTF support')
        if name in ('rttest', 'pendulum_control'):
            impl = 'Mach deadlines and pthread scheduling'
            notes.append('Process fault counters, partial memory locking, see docs/realtime.md')
        if name in ('python_qt_binding', 'qt_gui_cpp'):
            impl = 'Qt 5 / PyQt5 and SIP 6, see docs/qt.md'
        results = xml_results(directory)
        totals.update(results)
        verdict = 'pending'
        if test is not None and test != '0' or results['fail'] or results['unreadable']:
            verdict = 'review failures'
        elif test == '0' and results:
            verdict = 'skips' if results['skip'] else 'reported cases passed'
        elif test == '0':
            verdict = 'no JUnit evidence'
        elif results:
            verdict = 'partial evidence'
        perf = {'rttest': '20000 wakeups, p99 209 us (standalone)',
                'tracetools': '100 calls, mean 19.95 us with stream (probe)'}.get(name, 'unmeasured')
        todo = ('Resolve build or platform gate' if state != 'built' else
                'Run or reconcile tests' if verdict != 'reported cases passed' else
                'Compare with Ubuntu 24.04 and validate runtime')
        rows.append([name, version, function, impl, state, is_indexed, verdict, results['pass'],
                     results['fail'], results['skip'], perf, ' | '.join(notes), todo,
                     path.relative_to(ROOT) if path else 'src/ros/urdfdom_headers'])
        counts[state] += 1
    write_table('compatibility.tsv',
                ['package', 'version', 'upstream', 'implementation', 'build', 'ament_marker',
                 'test', 'passed', 'failed', 'skipped', 'performance', 'limitations', 'next', 'source'],
                rows)
    write_table('dependencies.tsv', ['dependency', 'source', 'consumer', 'type', 'condition'],
                ([key, 'workspace' if key in discovered else 'external', *item]
                 for key in sorted(deps) for item in sorted(deps[key])))
    print(len(entries), 'manifests,', len(discovered), 'discovered,', len(rows), 'union')
    print('Build records', dict(counts))
    print('JUnit case records including lint', dict(totals))
    print('Per-package status files can be from separate runs. See colcon logs for current jobs.')


if __name__ == '__main__':
    main()
