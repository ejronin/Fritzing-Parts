import sys
import json
import hashlib
import zipfile
import pathlib
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from xml.sax.saxutils import escape

ROOT = pathlib.Path(sys.argv[1])
OUT = ROOT / "parts" / "system-candidates"
VALIDATION = ROOT / "validation"
SOURCE = ROOT / "sources" / "power" / "meanwell-gst60a.pdf"

OUT.mkdir(parents=True, exist_ok=True)
VALIDATION.mkdir(parents=True, exist_ok=True)

EXPECTED_HASH = (
    "7FEEE0CF68D1BEBF76D391F94ABEA327"
    "496BA0FA186541E239139DCFD4FFCBB0"
)

source_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()

if source_hash.upper() != EXPECTED_HASH:
    raise RuntimeError("Manufacturer source hash changed.")

SOURCE_URL = (
    "https://www.meanwell.com/Upload/PDF/"
    "GST60A/GST60A-SPEC.PDF"
)

MODELS = [
    {
        "mpn": "GST60A05-P1J",
        "voltage": 5,
        "current": 6,
        "power": 30,
        "efficiency": 85.5,
        "tolerance": 5,
        "project": "RX-0",
    },
    {
        "mpn": "GST60A12-P1J",
        "voltage": 12,
        "current": 5,
        "power": 60,
        "efficiency": 89.5,
        "tolerance": 3,
        "project": "HydroHerb",
    },
]

def svg(w, h, body):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{w}mm" height="{h}mm" '
        f'viewBox="0 0 {w} {h}">'
        + body + "</svg>"
    )

def rect(x, y, w, h, fill, stroke="none", rx=0):
    return (
        f'<rect x="{x}" y="{y}" width="{w}" '
        f'height="{h}" rx="{rx}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="0.25"/>'
    )

def label(x, y, value, size=3, color="#ffffff"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" '
        f'font-family="sans-serif" fill="{color}">'
        f'{escape(str(value))}</text>'
    )

def endpoint(i, x, y, w=5, h=5):
    return (
        f'<rect id="connector{i}pin" '
        f'x="{x-w/2}" y="{y-h/2}" '
        f'width="{w}" height="{h}" rx="0.4" '
        'fill="#287ab0" fill-opacity="0.22" '
        'stroke="#e4b750" stroke-width="0.25"/>'
        f'<circle cx="{x}" cy="{y}" r="0.6" '
        'fill="#e4b750"/>'
        f'<rect id="connector{i}terminal" '
        f'x="{x-0.05}" y="{y-0.05}" '
        'width="0.1" height="0.1" fill="none" '
        'stroke="none"/>'
    )

def breadboard(m):
    body = rect(12, 10, 125, 50, "#242629", "#111111", 3)
    body += rect(14, 12, 121, 46, "#303337", "#444444", 2)

    # IEC C14 inlet: representative physical artwork.
    body += rect(5, 25, 15, 20, "#111111", "#777777", 1)
    body += rect(7, 28, 11, 14, "#080808", "#555555", 1)

    for x, y in [(10, 31), (15, 31), (12.5, 38)]:
        body += rect(x-0.6, y-1.5, 1.2, 3, "#b8b8b8")

    # Identification plate.
    body += rect(33, 19, 80, 32, "#dddddd", "#999999", 1)
    body += label(37, 25, "MEAN WELL", 4, "#b52222")
    body += label(37, 31, m["mpn"], 3.5, "#202020")
    body += label(37, 36, "INPUT: 90-264 VAC", 3, "#202020")
    body += label(
        37, 41,
        f'OUTPUT: {m["voltage"]} VDC / {m["current"]} A',
        3, "#202020"
    )
    body += label(
        37, 46,
        f'{m["power"]} W | Center positive',
        3, "#202020"
    )

    body += '<circle cx="126" cy="19" r="1.3" fill="#409b45"/>'

    # Cable is diagrammatically shortened.
    body += rect(137, 31, 7, 8, "#151515", "#444444", 1)
    body += (
        '<path d="M144 35 C165 35 158 62 180 62 '
        'S197 35 215 35" fill="none" '
        'stroke="#151515" stroke-width="3"/>'
    )

    # DC barrel plug.
    body += rect(215, 30, 16, 10, "#252525", "#555555", 1)
    body += rect(231, 32.25, 11, 5.5, "#bbbbbb", "#777777")
    body += rect(239, 33.95, 3, 2.1, "#333333")

    body += endpoint(0, 12.5, 35, 11, 14)
    body += endpoint(1, 239, 35, 6, 5.5)

    body += label(3, 7, "IEC C14", 3, "#666666")
    body += label(205, 25, "P1J DC OUT", 3, "#666666")
    body += label(
        147, 73, "1000 mm cable (shortened in view)",
        2.5, "#777777"
    )

    return svg(250, 78, body)

def schematic(m):
    body = rect(12, 8, 76, 42, "#ffffff", "#333333", 1)
    body += label(17, 15, "AC/DC POWER SUPPLY", 3, "#222222")
    body += label(17, 21, m["mpn"], 3, "#222222")
    body += label(17, 29, "90-264 VAC", 3, "#222222")
    body += label(
        17, 36,
        f'{m["voltage"]} VDC / {m["current"]} A',
        3, "#222222"
    )
    body += label(17, 43, "Logical interfaces only", 2.5, "#555555")

    body += (
        '<path d="M3 29 H12 M88 29 H97" '
        'stroke="#555555" stroke-width="0.4"/>'
    )

    body += endpoint(0, 3, 29, 3, 3)
    body += endpoint(1, 97, 29, 3, 3)

    return svg(100, 58, body)

def icon(m):
    body = rect(2, 4, 46, 22, "#303337", "#111111", 2)
    body += rect(8, 8, 34, 14, "#dddddd", "#999999", 1)
    body += label(10, 13, "MEAN WELL", 3, "#b52222")
    body += label(
        10, 19,
        f'{m["voltage"]}V / {m["current"]}A',
        3.5, "#222222"
    )
    return svg(50, 30, body)

def pcb(m):
    body = (
        '<g id="silkscreen">'
        + rect(1, 1, 125, 50, "none", "#ffffff")
        + label(5, 10, m["mpn"], 4)
        + label(5, 18, "EXTERNAL DEVICE - NO PCB FOOTPRINT", 3)
        + "</g>"
    )
    return svg(127, 52, body)

def sub(parent, tag, value=None, **attributes):
    node = ET.SubElement(parent, tag, attributes)
    if value is not None:
        node.text = str(value)
    return node

def generate(m):
    stem = "fcc_meanwell_" + m["mpn"].lower().replace("-", "_")
    stem += "_system"

    module_id = (
        "fcc.meanwell."
        + m["mpn"].lower().replace("-", "_")
        + ".system.v1"
    )

    root = ET.Element(
        "module",
        {"moduleId": module_id, "fritzingVersion": "1.0.8"}
    )

    sub(root, "version", "1")
    sub(root, "author", "Procedural Fritzing Library")
    sub(root, "title", f'Mean Well {m["mpn"]} (System)')
    sub(root, "label", "PS")
    sub(root, "date", "2026-12-29")
    sub(root, "url", SOURCE_URL)

    sub(
        root, "description",
        "External isolated AC/DC power supply. "
        "Logical cable interfaces only. "
        "No electrical simulation or fabrication footprint."
    )

    tags = sub(root, "tags")
    for tag in [
        "Mean Well", "GST60A", "AC/DC", "Power supply",
        "IEC C14", "P1J", "System", m["mpn"]
    ]:
        sub(tags, "tag", tag)

    properties = sub(root, "properties")

    values = {
        "family": "Mean Well GST60A System",
        "manufacturer": "Mean Well",
        "part number": m["mpn"],
        "representation": "System",
        "qualification": "Documentation only",
        "input voltage": "90-264 VAC",
        "input frequency": "47-63 Hz",
        "output voltage": f'{m["voltage"]} VDC',
        "output current": f'{m["current"]} A',
        "rated power": f'{m["power"]} W',
        "efficiency typical": f'{m["efficiency"]}%',
        "voltage tolerance": f'+/-{m["tolerance"]}%',
        "line regulation": "+/-1%",
        "ripple and noise": "120 mV peak-to-peak",
        "dimensions": "125 x 50 x 31.5 mm",
        "mass": "305 g",
        "AC inlet": "IEC C14",
        "DC plug": "P1J 5.5 x 2.1 x 11 mm",
        "polarity": "Center positive",
        "DC cable": "1000 +/-50 mm",
        "protective earth": "DC negative not connected to AC FG",
        "operating temperature": "-30 to +70 C; derating applies",
        "protection": "Short circuit, overload, overvoltage, overtemperature",
        "datasheet revision": "2026-04-03",
        "source SHA256": source_hash,
        "source": SOURCE_URL,
        "artwork": "Procedural; cable length diagrammatically shortened",
        "simulation": "Unsupported",
        "fabrication": "Not applicable",
    }

    for key, value in values.items():
        sub(properties, "property", value, name=key)

    drawings = {
        "icon": icon(m),
        "breadboard": breadboard(m),
        "schematic": schematic(m),
        "pcb": pcb(m),
    }

    views = sub(root, "views")

    for view in drawings:
        v = sub(views, view + "View")
        layers = sub(v, "layers", image=f"{view}/{stem}.svg")
        sub(
            layers, "layer",
            layerId="silkscreen" if view == "pcb" else view
        )

    connectors = sub(root, "connectors")

    interfaces = [
        ("IEC C14 AC IN", "male",
         "Logical mains inlet; L, N and PE are not individual nets."),
        ("P1J DC OUT", "male",
         "Logical center-positive DC plug; not an electrical net."),
    ]

    for i, (name, gender, description) in enumerate(interfaces):
        connector = sub(
            connectors, "connector",
            id=f"connector{i}", name=name, type=gender
        )

        sub(connector, "description", description)
        cv = sub(connector, "views")

        for view in ("breadboard", "schematic"):
            v = sub(cv, view + "View")
            sub(
                v, "p",
                layer=view,
                svgId=f"connector{i}pin",
                terminalId=f"connector{i}terminal"
            )

    # Validate all referenced SVG IDs.
    for view, drawing in drawings.items():
        parsed = ET.fromstring(drawing)
        ids = [
            node.attrib["id"]
            for node in parsed.iter()
            if "id" in node.attrib
        ]

        if len(ids) != len(set(ids)):
            raise RuntimeError(f"Duplicate SVG IDs: {view}")

        if view in ("breadboard", "schematic"):
            for i in range(2):
                for suffix in ("pin", "terminal"):
                    assert f"connector{i}{suffix}" in ids

    package = OUT / (stem + ".fzpz")
    temporary = package.with_suffix(".tmp")

    ET.indent(root, space="  ")

    with zipfile.ZipFile(
        temporary, "w", zipfile.ZIP_DEFLATED
    ) as archive:

        archive.writestr(
            f"part.{stem}.fzp",
            ET.tostring(root, encoding="utf-8",
                        xml_declaration=True)
        )

        for view, drawing in drawings.items():
            archive.writestr(
                f"svg.{view}.{stem}.svg",
                drawing.encode("utf-8")
            )

    with zipfile.ZipFile(temporary) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == 5

    if package.exists():
        if package.read_bytes() == temporary.read_bytes():
            temporary.unlink()
        else:
            backup = ROOT / "rollback" / "meanwell-generation"
            backup.mkdir(parents=True, exist_ok=True)

            stamp = datetime.now(timezone.utc).strftime(
                "%Y%m%dT%H%M%S%fZ"
            )

            (backup / f"{stamp}-{package.name}").write_bytes(
                package.read_bytes()
            )

            temporary.replace(package)
    else:
        temporary.replace(package)

    print("PASS:", module_id)

    return {
        "moduleId": module_id,
        "package": package.name,
        "project": m["project"],
        "logical_endpoints": 2,
        "source_sha256": source_hash,
        "package_sha256": hashlib.sha256(
            package.read_bytes()
        ).hexdigest(),
        "structural_validation": "PASS",
        "runtime_validation": "PENDING",
        "simulation": "NOT SUPPORTED",
        "fabrication": "NOT APPLICABLE",
    }

receipts = [generate(m) for m in MODELS]

receipt = VALIDATION / "meanwell-power-generation.json"

receipt.write_text(
    json.dumps(receipts, indent=2),
    encoding="utf-8"
)

print("Generated:", len(receipts))
print("Receipt:", receipt)
