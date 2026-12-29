from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import os
import sys

ROOT = Path(sys.argv[1])
OUT = ROOT / "parts" / "system-candidates"
VALIDATION = ROOT / "validation"
OUT.mkdir(parents=True, exist_ok=True)
VALIDATION.mkdir(parents=True, exist_ok=True)

MONITOR_SOURCE = (
    "https://www.viewsonic.com/edu/"
    "va2447-mh-24-1080p-100hz-monitor-with-freesync-hdmi-and-vga.html"
)
MONITOR_MANUAL = "https://manuals.viewsonic.com/VA2447-MH"
HUB_SOURCE = (
    "https://docs.arduino.cc/resources/datasheets/"
    "TPX00241-datasheet.pdf"
)

LAYERS = {
    "icon": ["icon"],
    "breadboard": ["breadboard"],
    "schematic": ["schematic"],
    "pcb": ["silkscreen", "copper0", "copper1"]
}

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def rect(x, y, w, h, fill, stroke="none", rx=0, sw=1):
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
        f'rx="{rx}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{sw}"/>'
    )

def line(x1, y1, x2, y2, stroke, sw=1):
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
        f'stroke="{stroke}" stroke-width="{sw}"/>'
    )

def text(x, y, value, size=10, fill="#222222",
         anchor="middle", weight="normal"):
    return (
        f'<text x="{x}" y="{y}" font-family="sans-serif" '
        f'font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" text-anchor="{anchor}">'
        f'{escape(str(value))}</text>'
    )

def circle(x, y, r, fill, stroke="none"):
    return (
        f'<circle cx="{x}" cy="{y}" r="{r}" '
        f'fill="{fill}" stroke="{stroke}"/>'
    )

def svg(w, h, body, layer, scale=1):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{w*scale}mm" height="{h*scale}mm" '
        f'viewBox="0 0 {w} {h}">'
        f'<g id="{layer}">{body}</g></svg>'
    )

def pin(i, x, y, size=2):
    return (
        f'<rect id="connector{i}pin" '
        f'x="{x-size/2}" y="{y-size/2}" '
        f'width="{size}" height="{size}" '
        'fill="#c6a45b" stroke="#333333" stroke-width="0.3"/>'
        f'<rect id="connector{i}terminal" '
        f'x="{x-0.05}" y="{y-0.05}" '
        'width="0.1" height="0.1" fill="none"/>'
    )

def monitor_art(with_pins):
    # Native landscape front projection.
    # Body and active panel use documented dimensions.
    # Stand silhouette is representative.
    b = []

    b.append(rect(10, 10, 540, 323, "#202124", "#111111", 4, 2))
    b.append(rect(16.48, 16.5, 527.04, 296.46,
                  "#17252f", "#111111", 1))

    b.append(
        '<path d="M17 17 H543 V90 L17 230 Z" '
        'fill="#ffffff" opacity="0.035"/>'
    )

    b.append(rect(12, 314, 536, 17, "#292a2c"))
    b.append(text(280, 326, "ViewSonic", 9, "#c8c8c8",
                  weight="bold"))

    for i in range(5):
        b.append(rect(505+i*7, 325, 4, 2, "#484848"))

    b.append(circle(541, 326, 1.5, "#86c7dd"))

    # Factory stand, conventional landscape orientation.
    b.append(
        '<path d="M257 333 H303 L310 397 H250 Z" '
        'fill="#292a2c" stroke="#181818"/>'
    )
    b.append(
        '<path d="M250 390 H310 L388 405 '
        'Q392 413 380 413 H180 Q168 413 172 405 Z" '
        'fill="#222325" stroke="#111111"/>'
    )

    if with_pins:
        # Accessible logical breakout of rear connections.
        b.append(rect(40, 430, 480, 57, "#e7e7e7",
                      "#a0a0a0", 4))
        b.append(text(280, 441, "REAR INTERFACES", 8))

        ports = [
            ("AC IN", 88, "ac"),
            ("HDMI", 184, "hdmi"),
            ("VGA", 280, "vga"),
            ("Audio Out", 376, "audio"),
            ("Audio In", 472, "audio")
        ]

        for i, (label, x, kind) in enumerate(ports):
            if kind == "ac":
                b.append(rect(x-17, 447, 34, 22,
                              "#292929", "#777777", 2))
                for dx, dy in [(-8, 4), (8, 4), (0, -5)]:
                    b.append(rect(x+dx-1.5, 457+dy,
                                  3, 6, "#a0a0a0"))
            elif kind == "hdmi":
                b.append(
                    f'<path d="M{x-18} 449 H{x+18} '
                    f'L{x+13} 467 H{x-13} Z" '
                    'fill="#242424" stroke="#aaaaaa" '
                    'stroke-width="2"/>'
                )
                b.append(rect(x-11, 455, 22, 3, "#b69b55"))
            elif kind == "vga":
                b.append(
                    f'<path d="M{x-23} 448 H{x+23} '
                    f'L{x+18} 468 H{x-18} Z" '
                    'fill="#3456a0" stroke="#aaaaaa" '
                    'stroke-width="2"/>'
                )
                for row in range(3):
                    for col in range(5):
                        b.append(circle(
                            x-10+col*5, 453+row*5,
                            1.1, "#c6c6c6"
                        ))
            else:
                b.append(circle(x, 458, 11, "#777777"))
                b.append(circle(x, 458, 7, "#171717"))

            b.append(text(x, 480, label, 9))
            b.append(pin(i, x, 458, 5))

        return svg(560, 497, "".join(b), "breadboard")

    return svg(560, 423, "".join(b), "icon")

def hub_art(with_pins):
    # Bottom-facing projection follows documented port arrangement.
    b = []

    # Integrated USB-C cable and plug.
    b.append(
        '<path d="M180 45 C125 45 80 45 19 45" '
        'fill="none" stroke="#222222" '
        'stroke-width="3.8" stroke-linecap="round"/>'
    )
    b.append(rect(7, 40, 14, 10, "#292929", "#111111", 2))
    b.append(rect(0.5, 41.5, 7, 7, "#bfc2c4",
                  "#777777", 1))
    b.append(rect(1.5, 43, 5, 4, "#333333", rx=1))

    # Documented enclosure dimensions: 119 x 27.8 mm.
    b.append(rect(180, 31.1, 119, 27.8,
                  "#252629", "#111111", 3, 0.6))
    b.append(rect(181, 32.1, 117, 25.8,
                  "#333538", rx=2))

    b.append(text(185, 43, "ARDUINO", 4,
                  "#eeeeee", "start", "bold"))
    b.append(text(185, 48, "USB-C Hub (8 in 1)", 3,
                  "#dddddd", "start"))
    b.append(text(185, 52, "TPX00241", 2.6,
                  "#bbbbbb", "start"))

    # Port locations follow manufacturer bottom-view grouping.
    ports = [
        ("Host USB-C", 3.5, 45, "host"),
        ("USB-C PD", 224.5, 31.1, "usbc"),
        ("USB-C Data", 240.5, 31.1, "usbc"),
        ("microSD", 255, 31.1, "tf"),
        ("SD Card", 270, 31.1, "sd"),
        ("HDMI", 220, 58.9, "hdmi"),
        ("USB-A 2.0", 242.5, 58.9, "usb2"),
        ("USB-A 3.0", 263.5, 58.9, "usb3"),
        ("Ethernet", 299, 45, "rj45")
    ]

    for i, (label, x, y, kind) in enumerate(ports):
        if kind == "usbc":
            b.append(rect(x-4.5, y-1.5, 9, 3,
                          "#aaaaaa", "#555555", 1.4))
            b.append(rect(x-3.7, y-0.9, 7.4, 1.8,
                          "#151515", rx=0.8))
        elif kind in ("sd", "tf"):
            width = 24 if kind == "sd" else 11
            b.append(rect(x-width/2, y-1, width, 2,
                          "#111111", "#888888", 0.3))
        elif kind == "hdmi":
            b.append(rect(x-7, y-2, 14, 4,
                          "#111111", "#bbbbbb", 0.5))
            b.append(rect(x-5, y-0.5, 10, 1, "#bca45b"))
        elif kind in ("usb2", "usb3"):
            b.append(rect(x-6.5, y-2, 13, 4,
                          "#111111", "#bcbcbc", 0.3))
            b.append(rect(
                x-5.5, y-0.8, 11, 1.6,
                "#2165a8" if kind == "usb3" else "#555555"
            ))
        elif kind == "rj45":
            b.append(rect(x-2, y-7, 4, 14,
                          "#151515", "#aaaaaa", 0.4))
            for j in range(8):
                b.append(line(x-1, y-4.2+j*1.2,
                              x+1, y-4.2+j*1.2,
                              "#b99b4d", 0.5))

        if with_pins:
            b.append(pin(i, x, y, 1.8))

            if kind == "host":
                b.append(text(15, 35, label, 3))
            elif kind == "rj45":
                b.append(text(298, 69, label, 3))
            elif y < 45:
                label_y = 19 if kind == "tf" else 25
                b.append(line(x, y-2, x, label_y+2,
                              "#777777", 0.3))
                b.append(text(x, label_y, label, 2.7))
            else:
                b.append(line(x, y+2, x, 66,
                              "#777777", 0.3))
                b.append(text(x, 70, label, 2.7))

    layer = "breadboard" if with_pins else "icon"
    return svg(310, 78, "".join(b), layer)

def schematic(title, ports):
    left = []
    right = []

    for i, port in enumerate(ports):
        if port["side"] == "left":
            left.append((i, port))
        else:
            right.append((i, port))

    h = max(len(left), len(right))*10+24
    w = 100
    b = [
        rect(15, 5, 70, h-10,
             "#ffffff", "#222222", 0, 0.7),
        text(50, 12, title, 3.5, weight="bold"),
        text(50, 17, "SYSTEM INTERFACES", 2.6, "#666666")
    ]

    for side, entries in [("left", left), ("right", right)]:
        for row, (i, port) in enumerate(entries):
            y = 24+row*10
            x = 3 if side == "left" else 97
            edge = 15 if side == "left" else 85
            label_x = 18 if side == "left" else 82

            b.append(line(x, y, edge, y, "#333333", 0.6))
            b.append(pin(i, x, y, 1))
            b.append(text(
                label_x, y+1, port["name"], 3,
                "#245b83",
                "start" if side == "left" else "end"
            ))

    return svg(w, h, "".join(b), "schematic")

def pcb(title):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'width="65mm" height="20mm" viewBox="0 0 65 20">'
        '<g id="silkscreen">'
        + rect(1, 1, 63, 18, "none", "#ffffff", 0, 0.5)
        + text(32.5, 8, title, 3, "#ffffff")
        + text(32.5, 14, "NO PCB FOOTPRINT", 3, "#ffffff")
        + '</g><g id="copper0"/><g id="copper1"/></svg>'
    )

def port(name, interface, description, side="left",
         gender="female"):
    return {
        "name": name,
        "interface": interface,
        "description": description,
        "side": side,
        "gender": gender
    }

PARTS = [
    {
        "stem": "fcc_viewsonic_va2447_mh_system",
        "module": "fcc.viewsonic.va2447_mh.system.v1",
        "title": "ViewSonic VA2447-MH",
        "manufacturer": "ViewSonic",
        "model": "VA2447-MH",
        "family": "System Displays",
        "source": MONITOR_SOURCE,
        "description": (
            "Landscape Full HD monitor with factory stand. "
            "Logical external interfaces for system diagrams. "
            "Rear connector breakout is representative. "
            "Not an electrical simulation or PCB component."
        ),
        "properties": {
            "resolution": "1920 x 1080",
            "panel": "23.8 inch MVA",
            "orientation": "Landscape",
            "dimensions with stand": "540 x 403 x 206 mm",
            "dimensions without stand": "540 x 323 x 48 mm",
            "active area": "527.04 x 296.46 mm",
            "weight with stand": "3.3 kg",
            "weight without stand": "2.9 kg",
            "power input": "100-240 VAC; 50-60 Hz",
            "typical power": "23 W current specification",
            "maximum power": "27 W current specification",
            "standby power": "0.3 W",
            "refresh rate": "75 or 100 Hz; revision dependent",
            "VESA": "100 x 100 mm",
            "manual": MONITOR_MANUAL,
            "artwork qualification": (
                "Dimensioned front projection; "
                "representative stand and rear breakout"
            )
        },
        "ports": [
            port("AC IN", "AC power", "100-240 VAC input"),
            port("HDMI", "HDMI", "HDMI 1.4 video/audio input"),
            port("VGA", "VGA", "Analog video input"),
            port("Audio Out", "3.5 mm TRS",
                 "Analog audio output", "right"),
            port("Audio In", "3.5 mm TRS",
                 "Analog audio input")
        ],
        "art": monitor_art
    },
    {
        "stem": "fcc_arduino_tpx00241_system",
        "module": "fcc.arduino.tpx00241.system.v1",
        "title": "Arduino USB-C Hub (8 in 1)",
        "manufacturer": "Arduino",
        "model": "TPX00241",
        "family": "System USB Hubs",
        "source": HUB_SOURCE,
        "description": (
            "Arduino USB-C expansion hub with integrated "
            "host cable. Nine logical interfaces including "
            "the host connection. System documentation only."
        ),
        "properties": {
            "dimensions": "119 x 27.8 x 16 mm",
            "cable length": "175 mm",
            "weight": "60 g",
            "power delivery": "65 W",
            "USB-C data": "480 Mbps",
            "USB-A 2.0": "480 Mbps",
            "USB-A 3.0": "5 Gbps",
            "HDMI": "3840 x 2160 at 30 Hz maximum",
            "Ethernet": "100 Mbps",
            "artwork qualification": (
                "Dimensioned enclosure; representative "
                "port graphics and cable projection"
            )
        },
        "ports": [
            port("Host USB-C", "USB-C",
                 "Integrated host cable", gender="male"),
            port("USB-C PD", "USB-C PD",
                 "65 W power delivery input"),
            port("USB-C Data", "USB-C",
                 "USB data, 480 Mbps", "right"),
            port("microSD", "microSD",
                 "Removable storage interface", "right"),
            port("SD Card", "SD",
                 "Removable storage interface", "right"),
            port("HDMI", "HDMI",
                 "HDMI Type-A output", "right"),
            port("USB-A 2.0", "USB-A",
                 "480 Mbps USB interface", "right"),
            port("USB-A 3.0", "USB-A",
                 "5 Gbps USB interface", "right"),
            port("Ethernet", "RJ45",
                 "100 Mbps Ethernet interface", "right")
        ],
        "art": hub_art
    }
]

def generate(part):
    stem = part["stem"]
    ports = part["ports"]

    module = ET.Element("module", {
        "moduleId": part["module"],
        "fritzingVersion": "1.0.8"
    })

    metadata = {
        "version": "1",
        "author": "FCC Component Library",
        "title": part["title"],
        "label": part["model"],
        "description": part["description"],
        "url": part["source"]
    }

    for key, value in metadata.items():
        ET.SubElement(module, key).text = value

    tags = ET.SubElement(module, "tags")

    for value in [
        part["manufacturer"], part["model"],
        part["family"], "system", "logical interface"
    ]:
        ET.SubElement(tags, "tag").text = value

    props = ET.SubElement(module, "properties")

    properties = {
        "family": part["family"],
        "variant": part["model"],
        "manufacturer": part["manufacturer"],
        "part number": part["model"],
        "representation": "System-level logical interfaces",
        "logical endpoints": str(len(ports)),
        "simulation": "Not supported",
        "PCB fabrication": "Not supported",
        "source": part["source"],
        "runtime qualification": "Pending",
        **part["properties"]
    }

    for key, value in properties.items():
        ET.SubElement(props, "property", {
            "name": key
        }).text = value

    views = ET.SubElement(module, "views")

    for view, layer_ids in LAYERS.items():
        node = ET.SubElement(views, f"{view}View")
        layers = ET.SubElement(node, "layers", {
            "image": f"{view}/{stem}_{view}.svg"
        })

        for layer in layer_ids:
            ET.SubElement(layers, "layer", {
                "layerId": layer
            })

    connectors = ET.SubElement(module, "connectors")

    for i, p in enumerate(ports):
        connector = ET.SubElement(connectors, "connector", {
            "id": f"connector{i}",
            "name": p["name"],
            "type": p["gender"]
        })

        ET.SubElement(connector, "description").text = (
            f'{p["interface"]}: {p["description"]}. '
            'Logical interface only; not a conductor-level net.'
        )

        cv = ET.SubElement(connector, "views")

        for view in ("breadboard", "schematic"):
            node = ET.SubElement(cv, f"{view}View")
            ET.SubElement(node, "p", {
                "layer": view,
                "svgId": f"connector{i}pin",
                "terminalId": f"connector{i}terminal"
            })

    artwork = {
        "icon": part["art"](False),
        "breadboard": part["art"](True),
        "schematic": schematic(part["model"], ports),
        "pcb": pcb(part["model"])
    }

    # Validate SVG structure and every referenced endpoint.
    for view, content in artwork.items():
        root = ET.fromstring(content)

        ids = [
            n.get("id") for n in root.iter()
            if n.get("id")
        ]

        require(
            len(ids) == len(set(ids)),
            f"{stem}: duplicate SVG IDs in {view}"
        )

        for layer in LAYERS[view]:
            require(layer in ids, f"Missing layer: {layer}")

        if view in ("breadboard", "schematic"):
            for i in range(len(ports)):
                for suffix in ("pin", "terminal"):
                    require(
                        f"connector{i}{suffix}" in ids,
                        f"{stem}: unresolved connector {i}"
                    )

    ET.indent(module, space="    ")
    fzp = ET.tostring(
        module, encoding="utf-8", xml_declaration=True
    )

    generated = ROOT / "generated" / stem
    generated.mkdir(parents=True, exist_ok=True)
    (generated / f"{stem}.fzp").write_bytes(fzp)

    for view, content in artwork.items():
        folder = generated / view
        folder.mkdir(exist_ok=True)
        (folder / f"{stem}_{view}.svg").write_text(
            content, encoding="utf-8"
        )

    package = OUT / f"{stem}.fzpz"
    temporary = package.with_suffix(".tmp")

    with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
        archive.writestr(f"part.{stem}.fzp", fzp)

        for view, content in artwork.items():
            archive.writestr(
                f"svg.{view}.{stem}_{view}.svg", content
            )

    with ZipFile(temporary) as archive:
        require(archive.testzip() is None, "ZIP CRC failure")
        require(len(archive.namelist()) == 5,
                "Incorrect package file count")

    os.replace(temporary, package)

    result = {
        "title": part["title"],
        "moduleId": part["module"],
        "package": str(package),
        "sha256": hashlib.sha256(
            package.read_bytes()
        ).hexdigest(),
        "logical_endpoints": len(ports),
        "source": part["source"],
        "structural_validation": "PASS",
        "runtime_validation": "PENDING"
    }

    print(
        f'PASS: {part["title"]}: '
        f'{len(ports)} logical endpoints'
    )

    return result

results = [generate(part) for part in PARTS]

receipt = VALIDATION / "system-peripherals.json"
receipt.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

print("PASS: Both peripheral packages generated.")
print(f"Receipt: {receipt}")
