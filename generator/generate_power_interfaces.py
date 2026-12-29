import sys
import json
import hashlib
import pathlib
import zipfile
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from xml.sax.saxutils import escape

ROOT = pathlib.Path(sys.argv[1])
OUT = ROOT / "parts/system-candidates"
SOURCES = ROOT / "sources/power"
VALIDATION = ROOT / "validation"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
BACKUP = ROOT / "rollback" / ("power-interfaces-" + STAMP)

OUT.mkdir(parents=True, exist_ok=True)
VALIDATION.mkdir(parents=True, exist_ok=True)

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

for key, (filename, expected, url) in SOURCE_DATA.items():
    actual = sha(SOURCES / filename)
    if actual.upper() != expected:
        raise RuntimeError(f"Source hash mismatch: {filename}")

def jack_art(model):
    body = rect(5, 5, 20, 18, "#262626", "#111111", 1)
    body += rect(8, 4, 14, 20, "#a5a5a5", "#777777", 1)
    body += circle(15, 14, 6.5, "#b9b9b9", "#777777")
    body += circle(15, 14, 2.75, "#161616")
    body += circle(15, 14, model["center"]/2, "#c7b27d")
    return body

def jack_views(model):
    body = jack_art(model)
    body += text(3, 3, model["mpn"], 2.4)

    body += rect(25, 8, 9, 12, "#303030", "#111111")
    body += rect(34, 9, 5, 3, "#b7b7b7", "#777777")
    body += rect(34, 16, 5, 3, "#b7b7b7", "#777777")

    body += endpoint(0, 15, 14, 7, 7)
    body += endpoint(1, 43, 10.5)
    body += endpoint(2, 43, 17.5)

    body += text(32, 7, "CENTER", 1.9)
    body += text(32, 23, "SLEEVE", 1.9)

    if model["switched"]:
        body += rect(34, 25, 5, 3, "#b7b7b7", "#777777")
        body += endpoint(3, 43, 26.5)
        body += text(30, 31, "SWITCH", 1.9)

    body += text(3, 36, "Representative assembly", 2)

    return svg(48, 39, body)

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

def generate(spec):
    stem = spec["module"].replace(".", "_")
    filename, expected, url = SOURCE_DATA[spec["source"]]

    root = ET.Element("module", {
        "moduleId": spec["module"],
        "fritzingVersion": "1.0.8"
    })

    sub(root, "version", "1")
    sub(root, "author", "Procedural Fritzing Library")
    sub(root, "title", spec["title"])
    sub(root, "label", spec["label"])
    sub(root, "date", "2026-12-29")
    sub(root, "url", url)
    sub(root, "description", spec["description"])

    tags = sub(root, "tags")
    for tag in spec["tags"]:
        sub(tags, "tag", tag)

    properties = sub(root, "properties")

    metadata = dict(spec["properties"])
    metadata.update({
        "source": url,
        "source SHA256": expected.lower(),
        "simulation": "Unsupported",
        "fabrication": "Not applicable",
        "artwork": "Procedural representative assembly",
        "qualification": "Wiring documentation; runtime pending"
    })

    for key, value in metadata.items():
        sub(properties, "property", value, name=key)

    drawings = spec["drawings"]
    views = sub(root, "views")

    for view in drawings:
        v = sub(views, view + "View")
        layers = sub(v, "layers", image=f"{view}/{stem}.svg")
        sub(layers, "layer",
            layerId="silkscreen" if view == "pcb" else view)

    connectors = sub(root, "connectors")

    for i, pin in enumerate(spec["pins"]):
        c = sub(
            connectors, "connector",
            id=f"connector{i}",
            name=pin[0],
            type=pin[1]
        )

        sub(c, "description", pin[3])
        cv = sub(c, "views")

        for view in ("breadboard", "schematic"):
            v = sub(cv, view + "View")
            sub(
                v, "p",
                layer=view,
                svgId=f"connector{i}pin",
                terminalId=f"connector{i}terminal"
            )

    for view, drawing in drawings.items():
        parsed = ET.fromstring(drawing)
        ids = [
            n.get("id") for n in parsed.iter()
            if n.get("id")
        ]

        if len(ids) != len(set(ids)):
            raise RuntimeError(f"Duplicate IDs: {stem}/{view}")

        if view in ("breadboard", "schematic"):
            for i in range(len(spec["pins"])):
                for suffix in ("pin", "terminal"):
                    if f"connector{i}{suffix}" not in ids:
                        raise RuntimeError(
                            f"Missing connector{i}{suffix}: {view}"
                        )

    ET.indent(root, space="  ")

    members = {
        f"part.{stem}.fzp":
            ET.tostring(root, encoding="utf-8",
                        xml_declaration=True)
    }

    for view, drawing in drawings.items():
        members[f"svg.{view}.{stem}.svg"] = drawing.encode("utf-8")

    package = OUT / (stem + ".fzpz")
    temporary = package.with_suffix(".tmp")

    # Deterministic archives: repeated runs produce identical bytes.
    with zipfile.ZipFile(temporary, "w") as archive:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)

    with zipfile.ZipFile(temporary) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP CRC validation failed.")
        if len(archive.namelist()) != 5:
            raise RuntimeError("Unexpected archive member count.")

    status = "CREATED"

    if package.exists():
        if package.read_bytes() == temporary.read_bytes():
            temporary.unlink()
            status = "UNCHANGED"
        else:
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(package, BACKUP / package.name)
            temporary.replace(package)
            status = "UPDATED"
    else:
        temporary.replace(package)

    print(f"PASS: {status}: {spec['module']}")

    return {
        "moduleId": spec["module"],
        "package": package.name,
        "status": status,
        "connectors": len(spec["pins"]),
        "sha256": sha(package),
        "structural_validation": "PASS",
        "runtime_validation": "PENDING",
        "simulation": "UNSUPPORTED",
        "fabrication": "NOT APPLICABLE"
    }

receipts = []

JACKS = [
    {
        "source": "samesky",
        "module": "fcc.samesky.pj_011a.system.v1",
        "manufacturer": "Same Sky",
        "mpn": "PJ-011A",
        "center": 2.0,
        "voltage": 24,
        "current": 5,
        "switched": True,
        "extra": {
            "insertion depth": "9 mm",
            "contact resistance": "30 milliohm maximum",
            "operating temperature": "-25 to +75 C",
            "mating qualification": "P1J physical fit pending"
        }
    },
    {
        "source": "tensility",
        "module": "fcc.tensility.54_00151.system.v1",
        "manufacturer": "Tensility",
        "mpn": "54-00151",
        "center": 2.1,
        "voltage": 48,
        "current": 7.5,
        "switched": False,
        "extra": {
            "jack dimensions": "5.5 x 2.1 x 17.6 mm",
            "mounting thread": "M11 x 1.0",
            "panel thickness": "1.5-4.5 mm",
            "maximum mounting torque": "0.15 Nm",
            "operating temperature": "-25 to +105 C",
            "operating current": "6 A before further thermal derating",
            "current qualification": "7.5 A maximum; 20% derating"
        }
    }
]

for model in JACKS:
    pins = [
        ("DC barrel inlet", "female", "left",
         "Logical mating interface; not an electrical net."),
        ("Center contact", "male", "right",
         "Physical center conductor."),
        ("Sleeve contact", "male", "right",
         "Physical outer conductor.")
    ]

    if model["switched"]:
        pins.append(
            ("Switched contact", "male", "right",
             "Normally closed switched terminal; state not simulated.")
        )

    props = {
        "family": "Panel Mount DC Power Jack",
        "manufacturer": model["manufacturer"],
        "part number": model["mpn"],
        "representation": "System with breakout terminals",
        "center pin": f'{model["center"]} mm',
        "rated voltage": f'{model["voltage"]} VDC',
        "maximum current": f'{model["current"]} A',
        "mounting": "Threaded panel mount",
        "internal connectivity":
            "Logical inlet does not propagate electrical nets"
    }

    props.update(model["extra"])

    receipts.append(generate({
        "module": model["module"],
        "source": model["source"],
        "title": f'{model["manufacturer"]} {model["mpn"]} (System)',
        "label": "J",
        "description":
            "Panel-mounted DC jack with a logical barrel inlet "
            "and individually accessible wiring terminals. "
            "No internal electrical simulation.",
        "tags": [
            "DC jack", "Barrel", "Panel mount",
            model["manufacturer"], model["mpn"]
        ],
        "properties": props,
        "pins": pins,
        "drawings": {
            "icon": svg(30, 28, jack_art(model)),
            "breadboard": jack_views(model),
            "schematic": schematic(
                model["mpn"], pins, "Documentation only"
            ),
            "pcb": pcb_documentation(model["mpn"], 25, 20)
        }
    }))

# Mean Well electrical wiring variants.
# Individual AC and DC conductors remain independent.
# No invented converter behavior or PE/DC-negative connection.

for voltage, current in [(5, 6), (12, 5)]:
    mpn = f"GST60A{voltage:02d}-P1J"
    power = voltage * current

    pins = [
        ("AC L", "male", "left", "AC line conductor"),
        ("AC N", "male", "left", "AC neutral conductor"),
        ("AC PE", "male", "left", "AC protective earth"),
        ("DC +", "male", "right", "P1J center positive"),
        ("DC -", "male", "right", "P1J outer negative")
    ]

    body = rect(15, 10, 125, 50, "#282828", "#111111", 3)
    body += rect(35, 18, 85, 32, "#dddddd", "#888888", 1)
    body += text(40, 25, "MEAN WELL", 4, "#b52222")
    body += text(40, 32, mpn, 3.5)
    body += text(40, 39, f"{voltage} VDC / {current} A", 3)
    body += text(40, 46, f"{power} W", 3)

    for i, y in enumerate([20, 35, 50]):
        body += line(5, y, 15, y, "#888888", 0.8)
        body += endpoint(i, 5, y, 3, 3)
        body += text(18, y+1, pins[i][0], 2.5, "#ffffff")

    for i, y in [(3, 25), (4, 45)]:
        body += line(140, y, 153, y, "#888888", 0.8)
        body += endpoint(i, 153, y, 3, 3)
        body += text(142, y-3, pins[i][0], 2.5)

    body += text(
        15, 67, "Individual conductor breakout - diagrammatic", 2.5
    )

    icon_body = rect(2, 3, 46, 24, "#282828", "#111111", 2)
    icon_body += rect(7, 7, 36, 16, "#dddddd")
    icon_body += text(10, 13, "MEAN WELL", 3, "#b52222")
    icon_body += text(10, 19, f"{voltage} V / {current} A", 3)

    receipts.append(generate({
        "module": f"fcc.meanwell.gst60a{voltage:02d}_p1j.electrical.v1",
        "source": "meanwell",
        "title": f"Mean Well {mpn} (Electrical)",
        "label": "PS",
        "description":
            "External AC/DC power supply with individual AC and DC "
            "conductors for wiring documentation. "
            "No converter simulation. No internal electrical buses.",
        "tags": ["Mean Well", mpn, "Power supply", "AC/DC"],
        "properties": {
            "family": "Mean Well GST60A Electrical",
            "manufacturer": "Mean Well",
            "part number": mpn,
            "representation": "Electrical wiring documentation",
            "input voltage": "90-264 VAC",
            "input frequency": "47-63 Hz",
            "output voltage": f"{voltage} VDC",
            "output current": f"{current} A",
            "rated power": f"{power} W",
            "dimensions": "125 x 50 x 31.5 mm",
            "AC inlet": "IEC C14",
            "DC plug": "P1J 5.5 x 2.1 x 11 mm",
            "polarity": "Center positive",
            "protective earth": "DC negative not connected to AC FG",
            "cable length": "1000 +/-50 mm",
            "terminal artwork": "Diagrammatic conductor breakout"
        },
        "pins": pins,
        "drawings": {
            "icon": svg(50, 30, icon_body),
            "breadboard": svg(160, 72, body),
            "schematic": schematic(
                mpn, pins, "No converter simulation"
            ),
            "pcb": pcb_documentation(mpn, 125, 50)
        }
    }))

receipt = VALIDATION / "power-interfaces-generation.json"

receipt.write_text(
    json.dumps({
        "generated": len(receipts),
        "components": receipts,
        "deferred": [
            {
                "part": "Pololu 4944",
                "reason": "Exact physical pin order and geometry pending"
            },
            {
                "part": "Eaton P006-006",
                "reason": "Manufacturer source returned HTTP 403"
            },
            {
                "part": "Standalone jack electrical variants",
                "reason": "Switch topology and physical terminal mapping qualification"
            }
        ]
    }, indent=2),
    encoding="utf-8"
)

print("Generated:", len(receipts))
print("Receipt:", receipt)
