#!/usr/bin/env python3
# Copyright 2026 Apple ROS contributors
# SPDX-License-Identifier: Apache-2.0

"""Cache upstream package schemas for xmllint and print the local catalog path."""

import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


REVISION = '11ca24a41f31480dfb9562ba99f2a5b93d3ebda5'
SOURCE = f'https://raw.githubusercontent.com/ros-infrastructure/rep/{REVISION}/xsd'
SCHEMAS = {
    'package_common.xsd': '941ea8645344f3c4b7b9d7e68799898309d65a18225fa9cbef4169d95d1a3211',
    'package_format1.xsd': '5409efaaea14cce5041d62b9e44cc538e90d55d6f1b181e65e123a54cbddf71b',
    'package_format2.xsd': 'bb7afaf08f6174bf733f02ae4e1695d5d9a741d9cb7c847254fb97f3f43bb911',
    'package_format3.xsd': 'f096a197ed6d7878984bb2501a55f7f1bd4895d254399fb7857e154bfb644f41',
}


def main():
    """Fetch missing pinned files atomically and register only the exact ROS URLs."""
    cache = Path(__file__).resolve().parents[2] / '.cache' / 'ros-xsd' / REVISION
    cache.mkdir(parents=True, exist_ok=True)
    catalog = ET.Element('catalog', xmlns='urn:oasis:names:tc:entity:xmlns:xml:catalog')
    with TemporaryDirectory(dir=cache) as tmp:
        stage = Path(tmp)
        for name, expected in SCHEMAS.items():
            path = cache / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                data = subprocess.check_output([
                    '/usr/bin/curl', '--fail', '--silent', '--show-error', '--retry', '3',
                    '--max-time', '30', '--proto', '=https', f'{SOURCE}/{name}',
                ])
                if hashlib.sha256(data).hexdigest() != expected:
                    raise SystemExit(f'Schema checksum failed for {name}')
                (stage / name).write_bytes(data)
                (stage / name).replace(path)
            for scheme in ('http', 'https'):
                url = f'{scheme}://download.ros.org/schema/{name}'
                ET.SubElement(catalog, 'system', systemId=url, uri=name)
                ET.SubElement(catalog, 'uri', name=url, uri=name)
        target = cache / 'catalog.xml'
        draft = stage / target.name
        ET.indent(catalog)
        ET.ElementTree(catalog).write(draft, encoding='utf-8', xml_declaration=True)
        draft.replace(target)
    print(target)


if __name__ == '__main__':
    main()
