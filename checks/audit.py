from pathlib import Path
import re, subprocess, xml.etree.ElementTree as ET
out=Path('results')
out.mkdir(exist_ok=True)
discovery=out/'discovered.txt'
found=set(discovery.read_text().split()) if discovery.exists() else set()
issues=[]
rows=['package\tdiscovered\tindexed\tsource']
for path in sorted(Path('src').rglob('package.xml')):
    name=ET.parse(path).findtext('name')
    indexed=(Path('install/share/ament_index/resource_index/packages')/name).is_file()
    rows.append(f'{name}\t{name in found}\t{indexed}\t{path}')
    if name not in found or not indexed:
        issues.append('Review discovery or missing index entry for '+name)
(out/'inventory.tsv').write_text('\n'.join(rows)+'\n')
for cache in Path('build').glob('*/CMakeCache.txt'):
    for line in cache.read_text(errors='ignore').splitlines():
        if re.match(r'(TRACETOOLS_DISABLED|LTTNGPY_DISABLED|TRACETOOLS_TRACEPOINTS_EXCLUDED):BOOL=(ON|TRUE|1)$',line):
            issues.append(f'{cache} {line}')
for f in Path('install').rglob('*'):
    if f.is_file() and (f.suffix in ('.dylib','.so','.a') or f.stat().st_mode & 0o111):
        info=subprocess.check_output(['file','-b',str(f)],text=True)
        if 'Mach-O' in info or f.suffix in ('.dylib','.so','.a'):
            if subprocess.run(['lipo','-verify_arch','arm64',str(f)],capture_output=True).returncode:
                issues.append('No verified arm64 slice in '+str(f))
if not found:
    issues.append('No colcon discovery report')
(out/'review.txt').write_text('\n'.join(issues)+'\n')
print(len(rows)-1,'manifests,',len(issues),'items to review. See results/review.txt.')
raise SystemExit(bool(issues))
