"""Use the pinned SDF schemas offline and disambiguate state elements in XSD."""
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
XSD = 'http://www.w3.org/2001/XMLSchema'
XS = '{' + XSD + '}'
URI = 'http://sdformat.org/schemas/'


def prepare():
    source = HERE / 'harmonic/src/sdformat/sdf/1.11/schema/types.xsd'
    generated = HERE / 'harmonic/build/sdformat14/sdf/1.11'
    output = HERE / '.cache/sdf-1.11'
    output.mkdir(parents=True, exist_ok=True)
    catalog = ET.Element('catalog', xmlns='urn:oasis:names:tc:entity:xmlns:xml:catalog')
    ET.SubElement(catalog, 'system', systemId=URI + source.name, uri=source.as_uri())
    ET.register_namespace('xsd', XSD)
    # The generator declares model, link and light twice at global scope.
    # Retain each state's full content model in a named type. Only the state
    # references should use it. Ordinary model/link/light stay unchanged.
    for stem, refs in [('state', ['model', 'light']), ('model_state', ['link']),
                       ('link_state', []), ('light_state', [])]:
        name = stem + '.xsd'
        tree = ET.parse(generated / name)
        root = tree.getroot()
        if stem != 'state':
            decl = root.find(XS + 'element')
            if decl.attrib != {'name': stem.split('_')[0]} or len(decl) != 1:
                raise ValueError(f'Unexpected declaration in {name}')
            definition = decl.find(XS + 'complexType')
            definition.set('name', stem + '_type')
            root.remove(decl)
            root.append(definition)
        for ref in refs:
            matches = root.findall(f".//{XS}element[@ref='{ref}']")
            if len(matches) != 1:
                raise ValueError(f'Unexpected reference to {ref} in {name}')
            element = matches[0]
            del element.attrib['ref']
            element.set('name', ref)
            element.set('type', ref + '_state_type')
        tree.write(output / name, encoding='utf-8', xml_declaration=True)
        ET.SubElement(catalog, 'system', systemId=URI + name, uri=(output / name).as_uri())
    # Respect the declared pose value type alongside the pose attributes.
    # The upstream generator currently emits an attribute-only complex type.
    pose = ET.parse(generated / 'pose.xsd')
    pose_spec = ET.parse(source.parent.parent / 'pose.sdf').getroot()
    body = pose.find(f'{XS}element/{XS}complexType')
    if pose_spec.get('type') != 'pose' or any(e.tag != XS + 'attribute' for e in body):
        raise ValueError('Unexpected pose schema')
    attributes = list(body)
    body[:] = []
    content = ET.SubElement(body, XS + 'simpleContent')
    ET.SubElement(content, XS + 'extension', base='pose').extend(attributes)
    # Restore nested includes listed in model.sdf under <element name="include">.
    model = ET.parse(generated / 'model.xsd')
    spec = ET.parse(source.parent.parent / 'model.sdf')
    children = spec.findall(".//element[@name='include']/include")
    target = model.find(f".//{XS}element[@name='include']/{XS}complexType/{XS}choice")
    for child in children:
        ref = Path(child.attrib['filename']).stem
        if target.find(f".//{XS}element[@ref='{ref}']") is not None:
            raise ValueError(f'Unexpected existing reference to {ref}')
        maximum = {'0': '1', '*': 'unbounded'}[child.attrib['required']]
        ET.SubElement(target, XS + 'element', ref=ref, minOccurs='0', maxOccurs=maximum)
    for name, tree in [('pose.xsd', pose), ('model.xsd', model)]:
        tree.write(output / name, encoding='utf-8', xml_declaration=True)
        ET.SubElement(catalog, 'system', systemId=URI + name, uri=(output / name).as_uri())
    ET.SubElement(catalog, 'rewriteSystem', systemIdStartString=URI,
                  rewritePrefix=generated.as_uri() + '/')
    filename = output / 'catalog.xml'
    ET.ElementTree(catalog).write(filename, encoding='utf-8', xml_declaration=True)
    return filename


if __name__ == '__main__':
    print(prepare())
