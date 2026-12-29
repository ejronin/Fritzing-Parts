import sys
import json
import pathlib
import hashlib
import zipfile
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ROOT = pathlib.Path(sys.argv[1])
OUT = ROOT / "parts/system-candidates"
VALIDATION = ROOT / "validation"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
BACKUP = ROOT / "rollback" / ("power-distribution-" + STAMP)

# Reuse the existing validated generation engine without
# executing its previous component production batch.

engine = ROOT / "generator/generate_power_interfaces.py"
source = engine.read_text(encoding="utf-8-sig")
boundary = "\nreceipts = []"

if boundary not in source:
    raise RuntimeError("Existing generator contract changed.")

namespace = {
    "__name__": "shared_power_engine",
    "__file__": str(engine)
}

exec(
    compile(source.split(boundary, 1)[0], str(engine), "exec"),
    namespace
)

svg = namespace["svg"]
rect = namespace["rect"]
circle = namespace["circle"]
text = namespace["text"]
line = namespace["line"]
endpoint = namespace["endpoint"]
schematic = namespace["schematic"]
pcb_documentation = namespace["pcb_documentation"]
generate = namespace["generate"]

# These are generic wiring-documentation components.
# Manufacturer-specific qualification remains separate.
# No unsupported current ratings or footprints are assigned.

CATALOG = [
    {
        "id": "ac_wall_outlet",
        "title": "AC Wall Outlet - NEMA 5-15R",
        "kind": "outlet",
        "pins": ["AC receptacle"],
        "gender": ["female"],
        "family": "AC Power Distribution",
        "label": "AC",
        "properties": {
            "interface": "NEMA 5-15R",
            "representation": "Logical system interface"
        }
    },
    {
        "id": "ac_power_strip_6",
        "title": "AC Power Strip - Six Outlets",
        "kind": "strip",
        "pins": ["AC input"] + [
            f"Outlet {i}" for i in range(1, 7)
        ],
        "gender": ["male"] + ["female"] * 6,
        "family": "AC Power Distribution",
        "label": "PS",
        "properties": {
            "outlet count": "6",
            "representation": "Logical system interfaces",
            "internal connectivity": "Not electrically modeled"
        }
    },
    {
        "id": "iec_c13_power_cord",
        "title": "AC Power Cord - NEMA 5-15P to IEC C13",
        "kind": "cable",
        "pins": ["NEMA 5-15P", "IEC C13"],
        "gender": ["male", "female"],
        "family": "Power Cables",
        "label": "W",
        "properties": {
            "connector A": "NEMA 5-15P",
            "connector B": "IEC C13",
            "representation": "Logical cable",
            "internal connectivity": "Not electrically modeled"
        }
    },
    {
        "id": "usb_c_pd_supply",
        "title": "USB-C PD Power Supply - Generic",
        "kind": "adapter",
        "pins": ["AC input", "USB-C PD output"],
        "gender": ["male", "female"],
        "family": "USB Power Supplies",
        "label": "PS",
        "properties": {
            "output interface": "USB-C Power Delivery",
            "supported profiles": "Unspecified",
            "rated power": "Model dependent",
            "representation": "Logical system interfaces"
        }
    },
    {
        "id": "lever_distribution_5",
        "title": "Lever Wire Distribution Connector - Five Position",
        "kind": "lever",
        "pins": [f"Terminal {i}" for i in range(1, 6)],
        "gender": ["female"] * 5,
        "family": "Wire Distribution Connectors",
        "label": "J",
        "properties": {
            "terminal count": "5",
            "topology": "Common conductor",
            "representation": "Electrical wiring documentation"
        },
        "common_bus": True
    },
    {
        "id": "terminal_block_2",
        "title": "Screw Terminal Block - Two Position",
        "kind": "terminal",
        "pins": ["Terminal 1", "Terminal 2"],
        "gender": ["female", "female"],
        "family": "Screw Terminal Blocks",
        "label": "J",
        "properties": {
            "terminal count": "2",
            "topology": "Independent terminals",
            "representation": "Electrical wiring documentation"
        }
    },
    {
        "id": "fuseholder_panel_5x20",
        "title": "Panel Fuseholder - 5 x 20 mm",
        "kind": "fuseholder",
        "pins": ["Terminal 1", "Terminal 2"],
        "gender": ["male", "male"],
        "family": "Fuseholders",
        "label": "FH",
        "properties": {
            "fuse size": "5 x 20 mm",
            "mounting": "Panel",
            "internal connectivity": "Fuse state not modeled",
            "representation": "Electrical wiring documentation"
        }
    },
    {
        "id": "fuseholder_mini_blade",
        "title": "MINI Blade Fuseholder - Vertical",
        "kind": "bladeholder",
        "pins": ["Terminal 1", "Terminal 2"],
        "gender": ["male", "male"],
        "family": "Fuseholders",
        "label": "FH",
        "properties": {
            "fuse format": "MINI blade",
            "internal connectivity": "Fuse state not modeled",
            "representation": "Electrical wiring documentation"
        }
    },
    {
        "id": "fuse_5x20",
        "title": "Cartridge Fuse - 5 x 20 mm",
        "kind": "fuse",
        "pins": ["Terminal 1", "Terminal 2"],
        "gender": ["male", "male"],
        "family": "Cartridge Fuses",
        "label": "F",
        "properties": {
            "dimensions": "5 x 20 mm",
            "current rating": "Unspecified",
            "time-current characteristic": "Unspecified",
            "representation": "Electrical wiring documentation"
        }
    },
    {
        "id": "fuse_mini_blade",
        "title": "MINI Blade Fuse - Generic",
        "kind": "blade",
        "pins": ["Terminal 1", "Terminal 2"],
        "gender": ["male", "male"],
        "family": "Blade Fuses",
        "label": "F",
        "properties": {
            "fuse format": "MINI blade",
            "current rating": "Unspecified",
            "representation": "Electrical wiring documentation"
        }
    }
]

def receptacle(x, y):
    return (
        circle(x, y, 6, "#eeeeee", "#777777")
        + rect(x-3, y-3, 1.5, 4, "#222222")
        + rect(x+1.5, y-3, 1.5, 4, "#222222")
        + circle(x, y+3, 1.2, "#222222")
    )

def screw(x, y):
    return (
        circle(x, y, 2.5, "#c6c6c6", "#666666")
        + line(x-1.7, y, x+1.7, y, "#555555", 0.5)
    )

def artwork(spec):
    kind = spec["kind"]
    n = len(spec["pins"])
    positions = []
    body = ""

    if kind == "outlet":
        w, h = 30, 44
        body = rect(3, 3, 24, 38, "#eeeeee", "#aaaaaa", 2)
        body += receptacle(15, 22)
        positions = [(15, 22, 10, 10)]

    elif kind == "strip":
        w, h = 120, 32
        body = rect(13, 5, 104, 22, "#e6e6e6", "#777777", 3)
        body += line(3, 16, 13, 16, "#222222", 2)
        positions = [(3, 16, 3, 3)]

        for i in range(6):
            x = 23 + i * 16
            body += receptacle(x, 16)
            positions.append((x, 16, 10, 10))

    elif kind == "cable":
        w, h = 100, 30

        body = rect(4, 8, 16, 14, "#222222", "#555555", 2)
        body += rect(1, 10, 4, 2, "#bbbbbb")
        body += rect(1, 18, 4, 2, "#bbbbbb")
        body += line(20, 15, 78, 15, "#222222", 3)
        body += rect(78, 7, 18, 16, "#222222", "#555555", 2)

        for x, y in [(89, 11), (89, 19), (83, 15)]:
            body += rect(x, y, 2, 2, "#555555")

        positions = [(5, 15, 7, 12), (92, 15, 7, 12)]

    elif kind == "adapter":
        w, h = 64, 48

        body = rect(12, 5, 40, 38, "#eeeeee", "#999999", 3)
        body += rect(5, 13, 8, 3, "#bbbbbb")
        body += rect(5, 29, 8, 3, "#bbbbbb")
        body += rect(48, 19, 8, 7, "#999999", "#555555", 1)
        body += rect(49, 21, 6, 3, "#222222", "#666666", 1)
        body += text(20, 25, "USB-C PD", 3)
        positions = [(7, 23, 6, 22), (53, 23, 6, 5)]

    elif kind == "lever":
        w, h = 36, 25

        body = rect(3, 3, 30, 19, "#cccccc", "#888888", 1)

        for i in range(n):
            x = 6 + i*6
            body += rect(x-2, 5, 4, 10, "#ef7d22", "#a54d10", 0.5)
            body += circle(x, 19, 1.5, "#333333")
            positions.append((x, 19, 3, 3))

    elif kind == "terminal":
        w, h = 20, 20
        body = rect(3, 3, 14, 14, "#347c49", "#245c35", 1)

        for i in range(n):
            x = 7 + i*6
            body += screw(x, 8)
            body += rect(x-2, 13, 4, 3, "#222222")
            positions.append((x, 15, 3, 3))

    elif kind == "fuseholder":
        w, h = 48, 24
        body = rect(8, 6, 32, 12, "#222222", "#555555", 2)
        body += rect(6, 4, 9, 16, "#444444", "#777777", 1)
        body += rect(3, 10, 5, 4, "#bbbbbb")
        body += rect(40, 10, 5, 4, "#bbbbbb")
        positions = [(4, 12, 3, 3), (44, 12, 3, 3)]

    elif kind == "bladeholder":
        w, h = 30, 24
        body = rect(5, 3, 20, 14, "#222222", "#555555", 1)
        body += rect(8, 6, 14, 5, "#111111")

        for x in (10, 20):
            body += rect(x-1, 17, 2, 5, "#bbbbbb")
            positions.append((x, 21, 2.5, 2.5))

    elif kind == "fuse":
        w, h = 24, 9
        body = rect(2, 2, 20, 5, "#d6e6e8", "#888888", 1)
        body += rect(2, 2, 4, 5, "#bcbcbc", "#777777")
        body += rect(18, 2, 4, 5, "#bcbcbc", "#777777")
        body += line(6, 4.5, 18, 4.5, "#777777", 0.3)
        positions = [(4, 4.5, 3, 4), (20, 4.5, 3, 4)]

    elif kind == "blade":
        w, h = 22, 25
        body = rect(4, 3, 14, 13, "#b9b9b9", "#777777", 1)

        for x in (7, 15):
            body += rect(x-1.5, 16, 3, 6, "#bbbbbb")
            positions.append((x, 21, 3, 3))

    else:
        raise RuntimeError(f"Unknown artwork type: {kind}")

    if len(positions) != n:
        raise RuntimeError("Connector geometry count mismatch.")

    icon = svg(w, h, body)

    for i, (x, y, pw, ph) in enumerate(positions):
        body += endpoint(i, x, y, pw, ph)

    return icon, svg(w, h, body), w, h

def add_common_bus(package):
    # Only used for the explicitly common five-way
    # distribution connector. Never used for fuses,
    # independent terminals, or logical cable interfaces.

    with zipfile.ZipFile(package) as z:
        members = {name: z.read(name) for name in z.namelist()}

    part = next(name for name in members if name.endswith(".fzp"))
    root = ET.fromstring(members[part])

    if root.find("buses") is not None:
        raise RuntimeError("Unexpected existing bus declaration.")

    buses = ET.SubElement(root, "buses")
    bus = ET.SubElement(buses, "bus", {"id": "common"})

    for connector in root.findall("./connectors/connector"):
        ET.SubElement(
            bus, "nodeMember",
            {"connectorId": connector.get("id")}
        )

    ET.indent(root, space="  ")
    members[part] = ET.tostring(
        root, encoding="utf-8", xml_declaration=True
    )

    temp = package.with_suffix(".bus.tmp")

    with zipfile.ZipFile(temp, "w") as z:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)

    with zipfile.ZipFile(temp) as z:
        if z.testzip() is not None:
            raise RuntimeError("Bus archive validation failed.")

        check = ET.fromstring(z.read(part))
        assert len(check.findall("./buses/bus/nodeMember")) == 5

    temp.replace(package)

# Generic designs do not have manufacturer datasheet hashes.
# Remove the source fields inherited from the previous engine.

def qualify_generic(package):
    with zipfile.ZipFile(package) as z:
        members = {name: z.read(name) for name in z.namelist()}

    part = next(name for name in members if name.endswith(".fzp"))
    root = ET.fromstring(members[part])

    url = root.find("url")
    if url is not None:
        root.remove(url)

    properties = root.find("properties")

    for prop in list(properties):
        if prop.get("name") in ("source", "source SHA256"):
            properties.remove(prop)

    ET.SubElement(
        properties, "property",
        {"name": "source qualification"}
    ).text = "Generic design; no manufacturer-specific claim"

    ET.indent(root, space="  ")
    members[part] = ET.tostring(
        root, encoding="utf-8", xml_declaration=True
    )

    temp = package.with_suffix(".generic.tmp")

    with zipfile.ZipFile(temp, "w") as z:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)

    with zipfile.ZipFile(temp) as z:
        if z.testzip() is not None:
            raise RuntimeError("Generic archive validation failed.")

    temp.replace(package)

# Stage all new packages before touching the candidate directory.

stage = ROOT / "validation" / "power-distribution-stage"
stage.mkdir(parents=True, exist_ok=True)

namespace["OUT"] = stage
namespace["BACKUP"] = BACKUP

receipts = []

for spec in CATALOG:
    icon, breadboard, w, h = artwork(spec)

    pins = [
        (
            name,
            spec["gender"][i],
            "left" if i == 0 else "right",
            "Documentation connector: " + name
        )
        for i, name in enumerate(spec["pins"])
    ]

    props = dict(spec["properties"])
    props.update({
        "family": spec["family"],
        "manufacturer": "Generic",
        "part number": spec["id"],
        "manufacturer qualification": "Not model-specific"
    })

    module = "fcc.generic." + spec["id"] + ".v1"

    result = generate({
        "module": module,
        "source": "meanwell",
        "title": spec["title"],
        "label": spec["label"],
        "description":
            "Generic procedural wiring documentation component. "
            "Not a qualified manufacturer-specific footprint.",
        "tags": ["Generic", spec["family"], spec["title"]],
        "properties": props,
        "pins": pins,
        "drawings": {
            "icon": icon,
            "breadboard": breadboard,
            "schematic": schematic(
                spec["title"], pins, "Documentation only"
            ),
            "pcb": pcb_documentation(spec["title"], w, h)
        }
    })

    package = stage / result["package"]

    qualify_generic(package)

    if spec.get("common_bus"):
        add_common_bus(package)

    result["sha256"] = hashlib.sha256(
        package.read_bytes()
    ).hexdigest()

    result["source_qualification"] = "GENERIC"
    result["common_bus"] = bool(spec.get("common_bus"))
    receipts.append(result)

# All packages have passed structural validation.
# Promote only changed packages and preserve rollback copies.

for result in receipts:
    source_package = stage / result["package"]
    target = OUT / result["package"]

    if target.exists():
        if target.read_bytes() == source_package.read_bytes():
            result["status"] = "UNCHANGED"
            continue

        BACKUP.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, BACKUP / target.name)

    temp = target.with_suffix(".publish.tmp")
    shutil.copy2(source_package, temp)
    temp.replace(target)

    result["status"] = "READY"

receipt = VALIDATION / "power-distribution-generation.json"

receipt.write_text(
    json.dumps({
        "generated": len(receipts),
        "components": receipts,
        "qualification": "Generic wiring documentation",
        "manufacturer_specific_qualification": "Pending",
        "runtime_validation": "Pending"
    }, indent=2),
    encoding="utf-8"
)

print("PASS: Generated", len(receipts), "components.")
print("Receipt:", receipt)
