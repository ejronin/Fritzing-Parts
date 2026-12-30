"""Reusable Fritzing component generation engine."""

from pathlib import Path
from datetime import datetime, timezone
from xml.sax.saxutils import escape
import copy
import hashlib
import json
import shutil
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

SOURCE_DATA = {
    "meanwell": (
        "meanwell-gst60a.pdf",
        "7FEEE0CF68D1BEBF76D391F94ABEA327496BA0FA186541E239139DCFD4FFCBB0",
        "https://www.meanwell.com/Upload/PDF/GST60A/GST60A-SPEC.PDF"
    ),
    "samesky": (
        "samesky-pj-011a.pdf",
        "A31259C86CADEAE3F0258B743E2B17396D7F2BC418BB3BA92C2C3C6F76F56E39",
        "https://www.sameskydevices.com/product/resource/pj-011a.pdf"
    ),
    "tensility": (
        "tensility-54-00151.pdf",
        "9573CD8B3CA1A828BCB17D512B88D85594FDF8A5D975F1FD72258D03BC2E71F3",
        "https://tensility.s3.us-west-2.amazonaws.com/uploads/pdffiles/54-00151.pdf"
    ),
}

DEFAULT_PROJECT_CATALOG = {
    "waveshare": {
        "manufacturer": "Waveshare",
        "mpn": "ESP32-P4-86-Panel-ETH-2RO",
        "project": "HydroHerb",
        "url": "https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B",
        "file": "waveshare-controller.html"
    },
    "dfrobot": {
        "manufacturer": "DFRobot",
        "mpn": "FIT0563",
        "project": "HydroHerb",
        "url": "https://www.dfrobot.com/product-1710.html",
        "file": "dfrobot-fit0563.html"
    },
    "jxct": {
        "manufacturer": "JXCT",
        "mpn": "JXBS-3001-Level",
        "project": "HydroHerb",
        "url": "https://jxctiots.com/product/input-level-gauge",
        "file": "jxct-level.html"
    },
    "lightingwill": {
        "manufacturer": "LightingWill",
        "mpn": "SMD2835 S-shape 12V 6000K",
        "project": "HydroHerb",
        "url": (
            "https://www.lightingwill.com/products/"
            "s-shape-bendable-smd2835-led-strip-light-5m-roll-"
            "12v-dc-120-leds-m-12w-m-white-3000k-4000k-"
            "6000k-colors-red-green-blue-yellow-pink-"
            "6mm-pcb-flexible-for-curves-signage"
        ),
        "file": "lightingwill-smd2835.html"
    },
    "pololu": {
        "manufacturer": "Pololu",
        "mpn": "4944",
        "project": "RX-0",
        "url": "https://www.pololu.com/product/4944",
        "file": "pololu-4944.html"
    },
    "adafruit": {
        "manufacturer": "Adafruit",
        "mpn": "1429",
        "project": "RX-0",
        "url": "https://www.adafruit.com/product/1429",
        "file": "adafruit-1429.html"
    },
    "monkmakes": {
        "manufacturer": "MonkMakes",
        "mpn": "00099",
        "project": "RX-0",
        "url": "https://monkmakes.com/downloads/datasheet_mosfetti.pdf",
        "file": "monkmakes-mosfetti.pdf"
    },
    "bourns": {
        "manufacturer": "Bourns",
        "mpn": "PEC11R-4220F-S0024",
        "project": "RX-0",
        "url": "https://www.bourns.com/docs/product-datasheets/pec11r.pdf",
        "file": "bourns-pec11r.pdf"
    }
}

def svg(w, h, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{w}mm" height="{h}mm" '
        f'viewBox="0 0 {w} {h}">{body}</svg>'
    )

def rect(x, y, w, h, fill, stroke="none", rx=0):
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
        f'rx="{rx}" fill="{fill}" stroke="{stroke}" '
        'stroke-width="0.2"/>'
    )

def circle(x, y, r, fill, stroke="none"):
    return (
        f'<circle cx="{x}" cy="{y}" r="{r}" '
        f'fill="{fill}" stroke="{stroke}" '
        'stroke-width="0.2"/>'
    )

def text(x, y, value, size=2.5, fill="#222222"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" '
        f'font-family="sans-serif" fill="{fill}">'
        f'{escape(str(value))}</text>'
    )

def line(x1, y1, x2, y2, color="#333333", width=0.35):
    return (
        f'<line x1="{x1}" y1="{y1}" '
        f'x2="{x2}" y2="{y2}" stroke="{color}" '
        f'stroke-width="{width}"/>'
    )

def endpoint(i, x, y, w=2.5, h=2.5):
    return (
        f'<rect id="connector{i}pin" '
        f'x="{x-w/2}" y="{y-h/2}" '
        f'width="{w}" height="{h}" rx="0.2" '
        'fill="#287ab0" fill-opacity="0.22" '
        'stroke="#c69a36" stroke-width="0.2"/>'
        + circle(x, y, 0.35, "#c69a36")
        + f'<rect id="connector{i}terminal" '
        f'x="{x-0.05}" y="{y-0.05}" '
        'width="0.1" height="0.1" '
        'fill="none" stroke="none"/>'
    )

def sub(parent, tag, value=None, **attrs):
    node = ET.SubElement(parent, tag, attrs)
    if value is not None:
        node.text = str(value)
    return node

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def schematic(title, pins, description):
    left = [(i, p) for i, p in enumerate(pins) if p[2] == "left"]
    right = [(i, p) for i, p in enumerate(pins) if p[2] == "right"]

    height = max(42, 24 + 8 * max(len(left), len(right)))

    body = rect(15, 5, 80, height-10, "#ffffff", "#333333", 1)
    body += text(19, 11, title, 3)
    body += text(19, height-9, description, 2)

    for side, group in [("left", left), ("right", right)]:
        for row, (i, pin) in enumerate(group):
            y = 18 + row*8

            if side == "left":
                body += line(3, y, 15, y)
                body += endpoint(i, 3, y)
                body += text(18, y+0.8, pin[0], 2.3)
            else:
                body += line(95, y, 107, y)
                body += endpoint(i, 107, y)
                body += (
                    f'<text x="92" y="{y+0.8}" '
                    'text-anchor="end" font-size="2.3" '
                    'font-family="sans-serif">'
                    f'{escape(pin[0])}</text>'
                )

    return svg(110, height, body)

def pcb_documentation(title, w, h):
    return svg(
        w+2, h+2,
        '<g id="silkscreen">'
        + rect(1, 1, w, h, "none", "#ffffff")
        + text(3, 5, title, 2, "#ffffff")
        + text(3, 9, "NO PCB FOOTPRINT", 1.8, "#ffffff")
        + "</g>"
    )

def patch_package(package, buses=None):
    with zipfile.ZipFile(package) as z:
        members = {
            name: z.read(name)
            for name in z.namelist()
        }

    part = next(
        name for name in members
        if name.endswith(".fzp")
    )

    root = ET.fromstring(members[part])

    url = root.find("url")

    if url is not None:
        root.remove(url)

    props = root.find("properties")

    for p in list(props):
        if p.get("name") in ("source", "source SHA256"):
            props.remove(p)

    ET.SubElement(
        props, "property",
        {"name": "source qualification"}
    ).text = (
        "Generic interface design; "
        "manufacturer-specific footprint not qualified"
    )

    if buses:
        existing = root.find("buses")

        if existing is not None:
            root.remove(existing)

        connector_ids = {
            c.get("id")
            for c in root.findall("./connectors/connector")
        }

        used = set()
        bus_root = ET.SubElement(root, "buses")

        for name, indices in buses.items():
            bus = ET.SubElement(
                bus_root, "bus", {"id": name}
            )

            for i in indices:
                cid = f"connector{i}"

                if cid not in connector_ids:
                    raise RuntimeError(
                        f"Unknown bus connector: {cid}"
                    )

                if cid in used:
                    raise RuntimeError(
                        f"Overlapping electrical buses: {cid}"
                    )

                used.add(cid)

                ET.SubElement(
                    bus, "nodeMember",
                    {"connectorId": cid}
                )

    ET.indent(root, space="  ")

    members[part] = ET.tostring(
        root,
        encoding="utf-8",
        xml_declaration=True
    )

    temp = package.with_suffix(".tmp")

    with zipfile.ZipFile(temp, "w") as z:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(
                name, (2026, 12, 29, 0, 0, 0)
            )

            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)

    with zipfile.ZipFile(temp) as z:
        if z.testzip() is not None:
            raise RuntimeError("Archive CRC failure.")

        if len(z.namelist()) != 5:
            raise RuntimeError("Archive member count failure.")

    temp.replace(package)

def pin(name, gender, side, description=None):
    return (
        name,
        gender,
        side,
        description or name
    )

def board(w, h, color="#237d53"):
    art = rect(
        2, 2, w-4, h-4,
        color, "#333333", 1
    )

    for x, y in [
        (4, 4), (w-4, 4),
        (4, h-4), (w-4, h-4)
    ]:
        art += circle(
            x, y, 1.1, "#dddddd", "#bba45c"
        )

    return art

def chip(x, y, w, h, label):
    art = rect(
        x, y, w, h,
        "#242424", "#111111", 0.4
    )

    art += text(
        x+1, y+h/2+0.8,
        label, 1.7, "#dddddd"
    )

    return art

def contacts(names, width, y, gender="male"):
    art = ""
    pins = []
    positions = []

    for i, name in enumerate(names):
        x = width * (i+1)/(len(names)+1)

        art += circle(
            x, y, 1.0, "#c7a24d", "#886b30"
        )

        art += circle(
            x, y, 0.35, "#333333"
        )

        pins.append(
            pin(
                name, gender,
                "left" if i < (len(names)+1)//2 else "right"
            )
        )

        positions.append((x, y, 1.8, 1.8))

    return art, pins, positions

def socket(x, y, w=8, h=5):
    art = rect(
        x-w/2, y-h/2, w, h,
        "#eeeeea", "#999999", 0.4
    )

    for k in range(4):
        px = x+(k-1.5)

        art += rect(
            px-0.2, y-1, 0.4, 2,
            "#c5a24b"
        )

    return art

def terminal_row(names, w, y):
    art = ""
    pins = []
    positions = []

    for i, name in enumerate(names):
        x = w*(i+1)/(len(names)+1)

        art += circle(
            x, y, 1.0,
            "#c9a44b", "#886b30"
        )

        pins.append((
            name,
            "left" if i < len(names)/2 else "right"
        ))

        positions.append((x, y, 1.6, 1.6))

    return art, pins, positions

class GenerationBatch:
    def __init__(self, root, name, staged=True, project=False):
        self.root = Path(root).resolve()
        self.name = name

        self.out = self.root / "parts/system-candidates"
        self.validation = self.root / "validation"

        self.stamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%dT%H%M%S%fZ")

        self.backup = (
            self.root / "rollback" /
            (name + "-" + self.stamp)
        )

        self.receipts = []
        self.source_receipts = {}
        self.catalog = copy.deepcopy(
            DEFAULT_PROJECT_CATALOG
        )

        power_sources = self.root / "sources/power"

        for filename, expected, url in SOURCE_DATA.values():
            actual = sha(power_sources / filename)

            if actual.upper() != expected:
                raise RuntimeError(
                    f"Source hash mismatch: {filename}"
                )

        self.out.mkdir(parents=True, exist_ok=True)
        self.validation.mkdir(
            parents=True, exist_ok=True
        )

        if not staged:
            self.stage = self.out

        elif name == "power-distribution":
            self.stage = (
                self.validation /
                "power-distribution-stage"
            )
            self.stage.mkdir(
                parents=True, exist_ok=True
            )

        else:
            self.stage = (
                self.validation /
                (name + "-stage-" + self.stamp)
            )
            self.stage.mkdir(
                parents=True, exist_ok=False
            )

        self.output = self.stage

        self.sources = (
            self.root / "sources/project-devices"
        )

        if project:
            self.sources.mkdir(
                parents=True, exist_ok=True
            )

            for key, spec in self.catalog.items():
                self.acquire(
                    key,
                    spec["url"],
                    spec["file"]
                )

    def generate(self, spec):
        stem = spec['module'].replace('.', '_')
        filename, expected, url = SOURCE_DATA[spec['source']]
        root = ET.Element('module', {'moduleId': spec['module'], 'fritzingVersion': '1.0.8'})
        sub(root, 'version', '1')
        sub(root, 'author', 'Procedural Fritzing Library')
        sub(root, 'title', spec['title'])
        sub(root, 'label', spec['label'])
        sub(root, 'date', '2026-12-29')
        sub(root, 'url', url)
        sub(root, 'description', spec['description'])
        tags = sub(root, 'tags')
        for tag in spec['tags']:
            sub(tags, 'tag', tag)
        properties = sub(root, 'properties')
        metadata = dict(spec['properties'])
        metadata.update({'source': url, 'source SHA256': expected.lower(), 'simulation': 'Unsupported', 'fabrication': 'Not applicable', 'artwork': 'Procedural representative assembly', 'qualification': 'Wiring documentation; runtime pending'})
        for key, value in metadata.items():
            sub(properties, 'property', value, name=key)
        drawings = spec['drawings']
        views = sub(root, 'views')
        for view in drawings:
            v = sub(views, view + 'View')
            layers = sub(v, 'layers', image=f'{view}/{stem}.svg')
            sub(layers, 'layer', layerId='silkscreen' if view == 'pcb' else view)
        connectors = sub(root, 'connectors')
        for i, pin in enumerate(spec['pins']):
            c = sub(connectors, 'connector', id=f'connector{i}', name=pin[0], type=pin[1])
            sub(c, 'description', pin[3])
            cv = sub(c, 'views')
            for view in ('breadboard', 'schematic'):
                v = sub(cv, view + 'View')
                sub(v, 'p', layer=view, svgId=f'connector{i}pin', terminalId=f'connector{i}terminal')
        for view, drawing in drawings.items():
            parsed = ET.fromstring(drawing)
            ids = [n.get('id') for n in parsed.iter() if n.get('id')]
            if len(ids) != len(set(ids)):
                raise RuntimeError(f'Duplicate IDs: {stem}/{view}')
            if view in ('breadboard', 'schematic'):
                for i in range(len(spec['pins'])):
                    for suffix in ('pin', 'terminal'):
                        if f'connector{i}{suffix}' not in ids:
                            raise RuntimeError(f'Missing connector{i}{suffix}: {view}')
        ET.indent(root, space='  ')
        members = {f'part.{stem}.fzp': ET.tostring(root, encoding='utf-8', xml_declaration=True)}
        for view, drawing in drawings.items():
            members[f'svg.{view}.{stem}.svg'] = drawing.encode('utf-8')
        package = self.output / (stem + '.fzpz')
        temporary = package.with_suffix('.tmp')
        with zipfile.ZipFile(temporary, 'w') as archive:
            for name, data in sorted(members.items()):
                info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, data)
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None:
                raise RuntimeError('ZIP CRC validation failed.')
            if len(archive.namelist()) != 5:
                raise RuntimeError('Unexpected archive member count.')
        status = 'CREATED'
        if package.exists():
            if package.read_bytes() == temporary.read_bytes():
                temporary.unlink()
                status = 'UNCHANGED'
            else:
                self.backup.mkdir(parents=True, exist_ok=True)
                shutil.copy2(package, self.backup / package.name)
                temporary.replace(package)
                status = 'UPDATED'
        else:
            temporary.replace(package)
        print(f"PASS: {status}: {spec['module']}")
        return {'moduleId': spec['module'], 'package': package.name, 'status': status, 'connectors': len(spec['pins']), 'sha256': sha(package), 'structural_validation': 'PASS', 'runtime_validation': 'PENDING', 'simulation': 'UNSUPPORTED', 'fabrication': 'NOT APPLICABLE'}

    def build(self, slug, title, family, pins, art, positions, width, height, properties=None, buses=None, label='J'):
        if len(pins) != len(positions):
            raise RuntimeError(f'Geometry mismatch: {slug}')
        for i, position in enumerate(positions):
            x, y, w, h = position
            if x - w / 2 < 0 or x + w / 2 > width or y - h / 2 < 0 or (y + h / 2 > height):
                raise RuntimeError(f'Endpoint outside drawing: {slug}/{i}')
            for j in range(i):
                ax, ay, aw, ah = positions[j]
                if abs(x - ax) < (w + aw) / 2 and abs(y - ay) < (h + ah) / 2:
                    raise RuntimeError(f'Overlapping endpoints: {slug}/{i}/{j}')
        breadboard = art
        for i, (x, y, w, h) in enumerate(positions):
            breadboard += endpoint(i, x, y, w, h)
        props = {'family': family, 'manufacturer': 'Generic', 'part number': slug, 'representation': 'Wiring documentation', 'dimensions': 'Representative unless explicitly stated', 'simulation': 'Unsupported'}
        props.update(properties or {})
        result = self.generate({'module': 'fcc.generic.' + slug + '.v1', 'source': 'meanwell', 'title': title, 'label': label, 'description': 'Reusable interface documentation component. Not a manufacturer-qualified PCB footprint.', 'tags': ['Generic', family, title, 'Interconnection'], 'properties': props, 'pins': pins, 'drawings': {'icon': svg(width, height, art), 'breadboard': svg(width, height, breadboard), 'schematic': schematic(title, pins, 'Documentation only'), 'pcb': pcb_documentation(title, width, height)}})
        package = self.stage / result['package']
        patch_package(package, buses)
        result['sha256'] = sha(package)
        result['source_qualification'] = 'GENERIC'
        result['electrical_buses'] = buses or {}
        self.receipts.append(result)

    def acquire(self, key, url, filename):
        target = self.sources / filename
        result = {'url': url, 'file': filename, 'status': 'PENDING'}
        try:
            if not target.exists():
                request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 FritzingLibraryResearch'})
                with urllib.request.urlopen(request, timeout=30) as response:
                    data = response.read(25 * 1024 * 1024 + 1)
                if len(data) > 25 * 1024 * 1024:
                    raise ValueError('Source exceeds size limit.')
                if filename.endswith('.pdf'):
                    if not data.startswith(b'%PDF-'):
                        raise ValueError('Response is not a PDF.')
                temp = target.with_suffix('.download')
                temp.write_bytes(data)
                temp.replace(target)
            data = target.read_bytes()
            if filename.endswith('.pdf'):
                if not data.startswith(b'%PDF-'):
                    raise ValueError('Cached source is not a PDF.')
            result.update({'status': 'ACQUIRED', 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
        except Exception as exc:
            result.update({'status': 'UNAVAILABLE', 'error': str(exc)})
        self.source_receipts[key] = result
        print('SOURCE:', key, result['status'])

    def device(self, key, slug, title, family, art, names, positions, w, h, properties, label='U'):
        spec = self.catalog[key]
        pins = [pin(name, 'male', side, 'Functional interface; physical terminal mapping pending') for name, side in names]
        props = dict(properties)
        props.update({'manufacturer': spec['manufacturer'], 'part number': spec['mpn'], 'project': spec['project'], 'manufacturer source': spec['url'], 'source acquisition': self.source_receipts[key]['status'], 'qualification': 'Project BOM identity; wiring documentation', 'physical pinout': 'Not manufacturer qualified', 'fabrication': 'Not qualified', 'simulation': 'Unsupported', 'artwork': 'Representative procedural vector'})
        if self.source_receipts[key].get('sha256'):
            props['manufacturer source SHA256'] = self.source_receipts[key]['sha256']
        self.build(slug, title, family, pins, art, positions, w, h, props, label=label)
        result = self.receipts[-1]
        package = self.stage / result['package']
        with zipfile.ZipFile(package) as z:
            members = {name: z.read(name) for name in z.namelist()}
        part = next((name for name in members if name.endswith('.fzp')))
        root = ET.fromstring(members[part])
        module = 'fcc.' + key + '.' + slug + '.v1'
        root.set('moduleId', module)
        url = root.find('url')
        if url is None:
            url = ET.SubElement(root, 'url')
        url.text = spec['url']
        description = root.find('description')
        if description is not None:
            description.text = title + '. Project-specific wiring documentation. Representative artwork and functional interfaces. Not a qualified physical pinout or PCB footprint.'
        properties_node = root.find('properties')
        for prop in list(properties_node):
            if prop.get('name') == 'source qualification':
                properties_node.remove(prop)
        ET.SubElement(properties_node, 'property', {'name': 'source qualification'}).text = 'BOM identity established; manufacturer engineering review pending'
        ET.indent(root, space='  ')
        members[part] = ET.tostring(root, encoding='utf-8', xml_declaration=True)
        temp = package.with_suffix('.tmp')
        with zipfile.ZipFile(temp, 'w') as z:
            for name, data in sorted(members.items()):
                info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
        with zipfile.ZipFile(temp) as z:
            if z.testzip() is not None:
                raise RuntimeError('Package CRC failure.')
            if len(z.namelist()) != 5:
                raise RuntimeError('Package member count failure.')
        temp.replace(package)
        result['moduleId'] = module
        result['sha256'] = hashlib.sha256(package.read_bytes()).hexdigest()
        result['source_qualification'] = 'PROJECT_BOM_DOCUMENTATION'
        result['manufacturer_source'] = self.source_receipts[key]

    def register(self, key, manufacturer, mpn, project, url, filename):
        self.catalog[key] = {'manufacturer': manufacturer, 'mpn': mpn, 'project': project, 'url': url, 'file': filename}
        self.acquire(key, url, filename)

    def simple(self, key, slug, title, family, names, art, positions, w, h, props, label='J'):
        pins = [(name, 'left' if i < (len(names) + 1) // 2 else 'right') for i, name in enumerate(names)]
        self.device(key, slug, title, family, art, pins, positions, w, h, props, label=label)

    def common_bus(self, indices):
        import hashlib
        result = self.receipts[-1]
        package = self.stage / result['package']
        with zipfile.ZipFile(package) as z:
            members = {name: z.read(name) for name in z.namelist()}
        part = next((name for name in members if name.endswith('.fzp')))
        root = ET.fromstring(members[part])
        if root.find('buses') is not None:
            raise RuntimeError('Unexpected existing buses.')
        ids = {c.get('id') for c in root.findall('./connectors/connector')}
        buses = ET.SubElement(root, 'buses')
        bus = ET.SubElement(buses, 'bus', {'id': 'common'})
        for i in indices:
            cid = f'connector{i}'
            if cid not in ids:
                raise RuntimeError('Invalid bus member.')
            ET.SubElement(bus, 'nodeMember', {'connectorId': cid})
        ET.indent(root, space='  ')
        members[part] = ET.tostring(root, encoding='utf-8', xml_declaration=True)
        temp = package.with_suffix('.tmp')
        with zipfile.ZipFile(temp, 'w') as z:
            for name, data in sorted(members.items()):
                info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
        with zipfile.ZipFile(temp) as z:
            if z.testzip() is not None:
                raise RuntimeError('Bus package CRC failure.')
        temp.replace(package)
        result['sha256'] = hashlib.sha256(package.read_bytes()).hexdigest()
        result['common_bus'] = list(indices)

def publish_hardware(batch, expected, receipt_name):
    receipts = batch.receipts
    STAGE = batch.stage
    OUT = batch.out
    BACKUP = batch.backup
    VALIDATION = batch.validation

    if len(receipts) != expected:
        raise RuntimeError(
            f"Expected {expected} components; got {len(receipts)}"
        )

    modules = [r["moduleId"] for r in receipts]

    if len(modules) != len(set(modules)):
        raise RuntimeError("Duplicate module identities.")

    # Apply qualified semiconductor models before publication.
    from integrate_semiconductor_models import (
        load_registry,
        prepare_package,
    )

    registry = load_registry(batch.root)

    for result in receipts:
        candidate = STAGE / result["package"]
        original_package = candidate.read_bytes()
        qualified = prepare_package(original_package, registry)

        if qualified is None:
            continue

        updated_package, model_receipt = qualified

        if updated_package != original_package:
            temporary = candidate.with_suffix(".spice.tmp")
            temporary.write_bytes(updated_package)
            temporary.replace(candidate)

        result["sha256"] = hashlib.sha256(
            updated_package
        ).hexdigest()

        result["semiconductor_qualification"] = {
            "part": model_receipt["part"],
            "scope": registry["scope"],
            "status": "PASS_FORWARD_DC",
            "runtime_validation": "PENDING"
        }

    # Preflight all candidate identities before promotion.

    for result in receipts:
        candidate = STAGE / result["package"]
        target = OUT / result["package"]

        if not candidate.is_file():
            raise RuntimeError(f"Missing candidate: {candidate}")

        with zipfile.ZipFile(candidate) as z:
            if z.testzip() is not None:
                raise RuntimeError(f"CRC failure: {candidate}")

            part = next(
                name for name in z.namelist()
                if name.endswith(".fzp")
            )

            module = ET.fromstring(
                z.read(part)
            ).get("moduleId")

            if module != result["moduleId"]:
                raise RuntimeError("Candidate identity mismatch.")

        if target.exists():
            with zipfile.ZipFile(target) as z:
                part = next(
                    name for name in z.namelist()
                    if name.endswith(".fzp")
                )

                old_module = ET.fromstring(
                    z.read(part)
                ).get("moduleId")

            if old_module != result["moduleId"]:
                raise RuntimeError(f"Identity collision: {target}")

    for result in receipts:
        candidate = STAGE / result["package"]
        target = OUT / result["package"]

        if target.exists():
            if target.read_bytes() == candidate.read_bytes():
                result["status"] = "UNCHANGED"
                continue

            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, BACKUP / target.name)

        temp = target.with_suffix(".publish.tmp")
        shutil.copy2(candidate, temp)
        temp.replace(target)

        result["status"] = "READY"

    receipt = VALIDATION / receipt_name

    receipt.write_text(
        json.dumps({
            "generated": len(receipts),
            "components": receipts,
            "structural_validation": "PASS",
            "manufacturer_identity": "PROJECT_BOM",
            "engineering_qualification": "PENDING",
            "runtime_validation": "PENDING",
            "fabrication_qualification": "NOT QUALIFIED"
        }, indent=2),
        encoding="utf-8"
    )

    shutil.rmtree(STAGE)

    print("PASS: Generated", len(receipts), "components.")
    print("Receipt:", receipt)
