import copy
import hashlib
import json
import shutil
import sys
import zipfile
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(sys.argv[1])
PARTS = ROOT / "parts" / "arduino-candidates"
ART = ROOT / "previews" / "manufacturer-artwork"
PREVIEWS = ROOT / "previews" / "fritzing-artwork"
VALIDATION = ROOT / "validation"

PREVIEWS.mkdir(parents=True, exist_ok=True)

SVG = "http://www.w3.org/2000/svg"

ET.register_namespace("", SVG)
ET.register_namespace(
    "xlink", "http://www.w3.org/1999/xlink"
)

STAMP = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

BACKUP = ROOT / "rollback" / f"vector-artwork-{STAMP}"
BACKUP.mkdir(parents=True, exist_ok=False)

CONFIGS = [
    {
        "board": "uno-q",
        "stems": [
            "fcc_arduino_uno_q_4gb",
            "fcc_arduino_uno_q_2gb"
        ],
        "bounds": [0, -68.58, 53.34, 0],
        "rotation": 0,
        "color": "#087986"
    },
    {
        "board": "ventuno-q",
        "stems": [
            "fcc_arduino_ventuno_q"
        ],
        "bounds": [
            98.501095, 25.0036,
            198.501095, 185.0036
        ],
        "rotation": 90,
        "color": "#00999e"
    }
]

def tag(name):
    return f"{{{SVG}}}{name}"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def xml_bytes(element):
    return ET.tostring(
        element,
        encoding="utf-8",
        xml_declaration=True
    )

def load_json(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )

def point(contact, config):
    x, y = contact["board_xy_candidate"]

    x0, y0, x1, y1 = config["bounds"]

    if config["rotation"] == 0:
        return x - x0, y - y0

    if config["rotation"] == 90:
        return y1 - y, x - x0

    raise ValueError("Unsupported rotation")

def dimensions(config):
    x0, y0, x1, y1 = config["bounds"]

    w = x1 - x0
    h = y1 - y0

    if config["rotation"] == 90:
        return h, w

    return w, h

def artwork(config):
    source = ART / f"{config['board']}-reference.svg"

    original = ET.parse(source).getroot()

    width, height = dimensions(config)

    root = ET.Element(
        tag("svg"),
        {
            "version": "1.1",
            "width": f"{width}mm",
            "height": f"{height}mm",
            "viewBox": f"0 0 {width} {height}"
        }
    )

    metadata = ET.SubElement(root, tag("metadata"))

    metadata.text = (
        "Artwork derived from official Arduino "
        "pinout illustrations. "
        "Modified for Fritzing. "
        "Registration candidate; not fabrication qualified."
    )

    group = ET.SubElement(
        root,
        tag("g"),
        {"id": "breadboard"}
    )

    # Retain the original vector elements and clipping.
    # The nested viewport scales the illustration
    # to the nominal physical board dimensions.
    nested = copy.deepcopy(original)

    nested.set("x", "0")
    nested.set("y", "0")
    nested.set("width", str(width))
    nested.set("height", str(height))
    nested.set("preserveAspectRatio", "none")

    group.append(nested)

    return root, group

def load_connector_map(stem):
    path = PARTS / f"{stem}.connector-map.json"

    data = load_json(path)

    if isinstance(data, dict):
        if "connectors" in data:
            data = data["connectors"]
        elif "mapping" in data:
            data = data["mapping"]

    if isinstance(data, dict):
        if all(
            isinstance(v, str)
            for v in data.values()
        ):
            return data

    if isinstance(data, list):
        return {
            row["physical_identity"]: row["fritzing_id"]
            for row in data
        }

    raise RuntimeError(
        f"Unrecognized connector map structure: {path}"
    )

def build_views(config, definition, mapping, fzp):
    root, group = artwork(config)

    debug = copy.deepcopy(root)

    overlay = ET.SubElement(
        debug,
        tag("g"),
        {"id": "registration-overlay"}
    )

    contacts = {
        c["physical_identity"]: c
        for c in definition["connectors"]
    }

    by_id = {
        fritzing_id: contacts[identity]
        for identity, fritzing_id in mapping.items()
    }

    expected = set()
    width, height = dimensions(config)

    for connector in fzp.findall(
        "./connectors/connector"
    ):
        connector_id = connector.attrib["id"]

        contact = by_id[connector_id]

        pin = connector.find(
            "./views/breadboardView/p"
        )

        if pin is None:
            raise RuntimeError(
                f"Missing breadboard pin: {connector_id}"
            )

        svg_id = pin.attrib["svgId"]

        x, y = point(contact, config)

        if not (
            -0.5 <= x <= width + 0.5
            and -0.5 <= y <= height + 0.5
        ):
            raise RuntimeError(
                f"Contact outside nominal board: "
                f"{contact['physical_identity']}"
            )

        sizes = contact.get("pad_size") or []

        try:
            radius = min(
                0.65,
                max(0.12, min(map(float, sizes)) / 2)
            )
        except (TypeError, ValueError):
            radius = 0.2

        # Invisible electrical target in normal view.
        ET.SubElement(
            group,
            tag("circle"),
            {
                "id": svg_id,
                "cx": str(x),
                "cy": str(y),
                "r": str(radius),
                "fill": "#ffffff",
                "fill-opacity": "0.001",
                "stroke": "none"
            }
        )

        expected.add(svg_id)

        # Separate registration visualization.
        front = contact.get("layer") == "F.Cu"

        color = "#ff304f" if front else "#00d9ff"

        marker = ET.SubElement(
            overlay,
            tag("circle"),
            {
                "cx": str(x),
                "cy": str(y),
                "r": str(radius),
                "fill": "none",
                "stroke": color,
                "stroke-width": "0.15"
            }
        )

        title = ET.SubElement(marker, tag("title"))

        title.text = (
            f"{contact['physical_identity']} "
            f"{contact['display_name']}"
        )

    actual = [
        element.attrib["id"]
        for element in root.iter()
        if "id" in element.attrib
    ]

    if len(actual) != len(set(actual)):
        raise RuntimeError("Duplicate SVG element IDs")

    if not expected.issubset(actual):
        raise RuntimeError("Missing connector SVG IDs")

    icon, icon_group = artwork(config)

    icon_group.set("id", "icon")

    return root, icon, debug, len(expected)

def update_package(config, definition, stem):
    package = PARTS / f"{stem}.fzpz"

    shutil.copy2(package, BACKUP / package.name)

    mapping = load_connector_map(stem)

    with zipfile.ZipFile(package) as source:
        members = {
            name: source.read(name)
            for name in source.namelist()
        }

    fzp_name = f"part.{stem}.fzp"
    fzp = ET.fromstring(members[fzp_name])

    breadboard, icon, debug, count = build_views(
        config, definition, mapping, fzp
    )

    breadboard_name = f"svg.breadboard.{stem}.svg"
    icon_name = f"svg.icon.{stem}.svg"

    members[breadboard_name] = xml_bytes(breadboard)
    members[icon_name] = xml_bytes(icon)

    (PREVIEWS / f"{stem}-breadboard.svg").write_bytes(
        members[breadboard_name]
    )

    (PREVIEWS / f"{stem}-registration.svg").write_bytes(
        xml_bytes(debug)
    )

    temporary = package.with_suffix(".partial")

    with zipfile.ZipFile(
        temporary,
        "w",
        zipfile.ZIP_DEFLATED,
        compresslevel=9
    ) as output:
        for name, data in members.items():
            output.writestr(name, data)

    with zipfile.ZipFile(temporary) as check:
        assert check.testzip() is None

        for name in check.namelist():
            ET.fromstring(check.read(name))

        assert check.read(fzp_name) == members[fzp_name]

    temporary.replace(package)

    result = {
        "filename": package.name,
        "contacts": count,
        "module_id": fzp.attrib.get("moduleId"),
        "sha256": sha(package),
        "bytes": package.stat().st_size,
        "vector_artwork_integrated": True,
        "connector_registration_qualified": False,
        "runtime_qualified": False,
        "artwork_qualified": False
    }

    print(
        f"PASS: {package.name} | "
        f"{count} electrical targets | "
        f"{package.stat().st_size:,} bytes"
    )

    return result

results = []

try:
    for config in CONFIGS:
        definition = load_json(
            ROOT / "definitions" / "canonical"
            / f"{config['board']}.json"
        )

        for stem in config["stems"]:
            results.append(
                update_package(config, definition, stem)
            )

except Exception:
    for original in BACKUP.glob("*.fzpz"):
        shutil.copy2(original, PARTS / original.name)

    raise

report = {
    "packages": results,
    "rollback": str(BACKUP),
    "installed_library_modified": False,
    "final_release_qualified": False
}

receipt = VALIDATION / "arduino-vector-artwork.json"

receipt.write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)

print("PASS: Manufacturer vector artwork integrated.")
print("PASS: Existing module and connector IDs preserved.")
print("Previews:", PREVIEWS)
print("Rollback:", BACKUP)
print("Receipt:", receipt)
