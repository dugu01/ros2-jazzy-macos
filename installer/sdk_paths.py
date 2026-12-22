"""Replace paths into Apple's SDK in CMake files, so that they also work with Xcode instead of the Command Line Tools.

Usage: sdk_paths.py FOLDER. A framework becomes "-framework NAME". Its headers and the standard
include folder of the SDK are dropped, because the compiler finds them itself.
"""
from pathlib import Path
import re
import sys

SDK = r'/(?:Library/Developer/CommandLineTools|Applications/Xcode[^/;"]*\.app/Contents/Developer/Platforms/MacOSX\.platform/Developer)/SDKs/MacOSX[0-9.]*\.sdk'
ITEM = re.compile(SDK + r'[^;"]*')


def change(item):
    framework = re.fullmatch(SDK + r'/System/Library/Frameworks/(\w+)\.framework(/Headers)?/?', item)
    if framework:
        return '' if framework[2] else f'-framework {framework[1]}'
    if re.fullmatch(SDK + r'/usr/include/?', item):
        return ''
    raise SystemExit(f'Unknown path into the SDK: {item}')


def fix(text):
    def quoted(match):
        items = [change(i) if ITEM.fullmatch(i) else i for i in match[1].split(';')]
        return '"' + ';'.join(i for i in items if i) + '"'
    return re.sub(r'"([^"\n]*' + SDK + r'[^"\n]*)"', quoted, text)


def main():
    count = 0
    for path in Path(sys.argv[1]).rglob('*.cmake'):
        text = path.read_text(errors='surrogateescape')
        if not re.search(SDK, text):
            continue
        new = fix(text)
        if re.search(SDK, new):
            raise SystemExit(f'A path into the SDK is left outside quotes in {path}')
        path.write_text(new, errors='surrogateescape')
        count += 1
        print('Corrected', path)
    print(count, 'files corrected')


if __name__ == '__main__':
    main()
