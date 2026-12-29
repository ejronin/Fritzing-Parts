from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import sys

ROOT = Path(sys.argv[1])
OUT = ROOT / "parts" / "system-candidates"
OUT.mkdir(parents=True, exist_ok=True)

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

# slug, title, endpoint A, endpoint B, color, representation
CATALOG = [
    ("qwiic", "Qwiic Cable",
     "Qwiic", "Qwiic", "#202020", "cable"),

    ("usb_c", "USB-C to USB-C Cable",
     "USB-C", "USB-C", "#333333", "cable"),

    ("usb_a_c", "USB-A to USB-C Cable",
     "USB-A", "USB-C", "#333333", "cable"),

    ("usb_a_extension", "USB-A Extension Cable",
     "USB-A male", "USB-A female", "#333333", "cable"),

    ("hdmi", "HDMI Cable",
     "HDMI", "HDMI", "#202020", "cable"),

    ("ethernet", "Ethernet Cable",
     "RJ45", "RJ45", "#3065a0", "cable"),

    ("vga", "VGA Cable",
     "VGA", "VGA", "#3456a0", "cable"),

    ("audio_trs", "3.5 mm TRS Audio Cable",
     "3.5 mm TRS", "3.5 mm TRS", "#333333", "cable"),

    ("ac_power", "AC Power Cable - Generic",
     "AC supply", "AC equipment", "#202020", "cable"),

    ("usb_c_hdmi", "USB-C to HDMI Adapter",
     "USB-C", "HDMI", "#444444", "adapter")
]

def element(parent, tag, **attrs):
    return ET.SubElement(
        parent, f"{{{NS}}}{tag}",
        {k.replace("_", "-"): str(v)
         for k, v in attrs.items()}
    )

def svg_root(w, h):
    return ET.Element(f"{{{NS}}}svg", {
        "width": f"{w / 10}mm",
        "height": f"{h / 10}mm",
        "viewBox": f"0 0 {w} {h}"
    })

def label(parent, x, y, value, size=10, color="#222222"):
    node = element(
        parent, "text", x=x, y=y,
        font_size=size, fill=color,
        font_family="Arial", text_anchor="middle"
    )
    node.text = value
    return node

def plug(group, x, y, interface, reverse=False):
    # Representative connector artwork.
    # Not a dimensionally qualified connector drawing.

    if interface == "Qwiic":
        w, h = 26, 20
        fill = "#eeeeee"

    elif "USB-C" in interface:
        w, h = 24, 14
        fill = "#b8bec5"

    elif "USB-A" in interface:
        w, h = 30, 20
        fill = "#b8bec5"

    elif interface == "HDMI":
        w, h = 34, 18
        fill = "#aeb4ba"

    elif interface == "RJ45":
        w, h = 30, 24
        fill = "#c9d8df"

    elif interface == "VGA":
        w, h = 38, 24
        fill = "#4565aa"

    elif "TRS" in interface:
        w, h = 30, 8
        fill = "#b8bec5"

    else:
        w, h = 30, 24
        fill = "#444444"

    element(
        group, "rect",
        x=x-w/2, y=y-h/2,
        width=w, height=h,
        rx=3, fill=fill,
        stroke="#555555", stroke_width=1
    )

    if interface == "Qwiic":
        for i in range(4):
            element(
                group, "rect",
                x=x-9+i*5, y=y-5,
                width=3, height=10,
                fill="#c4a04a"
            )

def terminal(group, index, x, y):
    element(
        group, "circle",
        id=f"connector{index}pin",
        cx=x, cy=y, r=4,
        fill="#e2b64c",
        stroke="#333333",
        stroke_width=0.8
    )

    element(
        group, "rect",
        id=f"connector{index}terminal",
        x=x-0.5, y=y-0.5,
        width=1, height=1,
        fill="none"
    )

def breadboard(title, a, b, color, kind):
    svg = svg_root(320, 110)
    group = element(svg, "g", id="breadboard")

    if kind == "adapter":
        element(
            group, "path",
            d="M40 55 C80 55 90 55 125 55",
            stroke=color, stroke_width=8,
            fill="none"
        )

        element(
            group, "rect",
            x=125, y=32,
            width=150, height=46,
            rx=6, fill=color
        )

        label(group, 200, 59, "VIDEO ADAPTER",
              11, "#ffffff")

    else:
        element(
            group, "path",
            d="M40 55 C95 10 225 100 280 55",
            stroke=color, stroke_width=7,
            stroke_linecap="round", fill="none"
        )

    plug(group, 40, 55, a)
    plug(group, 280, 55, b, True)

    terminal(group, 0, 20, 55)
    terminal(group, 1, 300, 55)

    label(group, 160, 16, title, 12)
    label(group, 40, 94, a, 9)
    label(group, 280, 94, b, 9)

    return svg

def schematic(title, a, b, kind):
    svg = svg_root(360, 120)
    group = element(svg, "g", id="schematic")

    element(
        group, "rect",
        x=55, y=25, width=250, height=70,
        rx=4, fill="#ffffff",
        stroke="#222222", stroke_width=1.5
    )

    label(group, 180, 43, title, 12)
    label(group, 180, 61, "SYSTEM ONLY", 10)
    label(group, 100, 82, a, 10)
    label(group, 260, 82, b, 10)

    for i, x, inner in [(0, 15, 55), (1, 345, 305)]:
        element(
            group, "line",
            id=f"connector{i}pin",
            x1=x, y1=60,
            x2=inner, y2=60,
            stroke="#222222", stroke_width=2
        )

        element(
            group, "rect",
            id=f"connector{i}terminal",
            x=x-0.5, y=59.5,
            width=1, height=1,
            fill="none"
        )

    return svg

def pcb(title):
    svg = svg_root(320, 90)
    group = element(svg, "g", id="silkscreen")

    element(
        group, "rect",
        x=5, y=5, width=310, height=80,
        fill="none", stroke="#ffffff"
    )

    label(group, 160, 35, title, 12, "#ffffff")
    label(group, 160, 60, "NO PCB FOOTPRINT",
          11, "#ffffff")

    return svg

def xml_bytes(node):
    return ET.tostring(
        node, encoding="utf-8",
        xml_declaration=True
    )

def generate(entry):
    slug, title, a, b, color, kind = entry

    stem = f"fcc_system_{slug}"
    module = f"fcc.system.{slug}.v1"

    part = ET.Element("module", {
        "moduleId": module,
        "fritzingVersion": "1.0.8"
    })

    ET.SubElement(part, "version").text = "1"
    ET.SubElement(part, "title").text = title
    ET.SubElement(part, "label").text = (
        "ADP" if kind == "adapter" else "CBL"
    )
    ET.SubElement(part, "author").text = (
        "FCC Engineering Library"
    )

    description = (
        "Logical system connectivity component. "
        "Not an electrical conductor model. "
        "No SPICE or fabrication qualification. "
        "Artwork is representative, not dimensionally qualified."
    )

    if kind == "adapter":
        description += (
            " Requires compatible USB-C video output "
            "and a suitable conversion implementation."
        )

    ET.SubElement(part, "description").text = description

    tags = ET.SubElement(part, "tags")

    for tag in [
        "system", "connectivity", kind, a, b
    ]:
        ET.SubElement(tags, "tag").text = tag

    properties = ET.SubElement(part, "properties")

    metadata = {
        "family": "FCC System Connectivity",
        "variant": slug,
        "representation": "System-level",
        "endpoint A": a,
        "endpoint B": b,
        "simulation": "Not applicable",
        "fabrication": "Not applicable",
        "qualification": "Structural candidate",
        "artwork": "Representative vector",
        "electrical mapping": "None"
    }

    for key, value in metadata.items():
        ET.SubElement(
            properties, "property", {"name": key}
        ).text = value

    artwork = {
        "icon": breadboard(title, a, b, color, kind),
        "breadboard": breadboard(title, a, b, color, kind),
        "schematic": schematic(title, a, b, kind),
        "pcb": pcb(title)
    }

    icon_group = artwork["icon"].find(f"{{{NS}}}g")
    icon_group.set("id", "icon")

    views = ET.SubElement(part, "views")

    for view in artwork:
        node = ET.SubElement(views, view+"View")

        layers = ET.SubElement(node, "layers", {
            "image": f"{view}/{stem}_{view}.svg"
        })

        ET.SubElement(layers, "layer", {
            "layerId": "silkscreen" if view == "pcb" else view
        })

    connectors = ET.SubElement(part, "connectors")

    for index, name in enumerate((a, b)):
        cid = f"connector{index}"

        connector = ET.SubElement(connectors, "connector", {
            "id": cid,
            "name": name,
            "type": "female" if "female" in name else "male"
        })

        ET.SubElement(connector, "description").text = (
            "Logical interface endpoint: " + name
        )

        cv = ET.SubElement(connector, "views")

        for view in ("breadboard", "schematic"):
            node = ET.SubElement(cv, view+"View")

            ET.SubElement(node, "p", {
                "layer": view,
                "svgId": cid+"pin",
                "terminalId": cid+"terminal"
            })

    # Do not define an electrical bus between the endpoints.
    # These are documentation components, not simulated wires.

    for view in ("breadboard", "schematic"):
        ids = [
            n.get("id") for n in artwork[view].iter()
            if n.get("id")
        ]

        assert len(ids) == len(set(ids))

        for connector in connectors:
            p = connector.find(f"views/{view}View/p")
            assert p.get("svgId") in ids
            assert p.get("terminalId") in ids

    package = OUT / f"{stem}.fzpz"
    temporary = package.with_suffix(".tmp")

    with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            f"part.{stem}.fzp", xml_bytes(part)
        )

        for view, svg in artwork.items():
            archive.writestr(
                f"svg.{view}.{stem}_{view}.svg",
                xml_bytes(svg)
            )

    with ZipFile(temporary) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == 5

    temporary.replace(package)

    print(f"PASS: {title}")

    return {
        "moduleId": module,
        "title": title,
        "endpoints": [a, b],
        "kind": kind,
        "package": str(package),
        "sha256": hashlib.sha256(
            package.read_bytes()
        ).hexdigest(),
        "structural_validation": "PASS",
        "runtime_validation": "PENDING"
    }

results = [generate(entry) for entry in CATALOG]

receipt = ROOT / "validation" / "system-cables.json"
receipt.parent.mkdir(parents=True, exist_ok=True)

receipt.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

print(f"\nPASS: {len(results)} connectivity candidates generated.")
print(f"Receipt: {receipt}")
