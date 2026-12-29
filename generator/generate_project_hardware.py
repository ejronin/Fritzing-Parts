import sys
import pathlib
import json
import shutil
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ROOT = pathlib.Path(sys.argv[1])
OUT = ROOT / "parts/system-candidates"
VALIDATION = ROOT / "validation"

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
BACKUP = ROOT / "rollback" / ("project-hardware-" + STAMP)

engine = ROOT / "generator/generate_project_devices.py"
source = engine.read_text(encoding="utf-8-sig")

boundary = "\nw, h = 86.5, 86.5"

if boundary not in source:
    raise RuntimeError("Project device engine contract changed.")

ns = {
    "__name__": "shared_project_engine",
    "__file__": str(engine)
}

exec(
    compile(source.split(boundary, 1)[0], str(engine), "exec"),
    ns
)

rect = ns["rect"]
circle = ns["circle"]
text = ns["text"]
line = ns["line"]
board = ns["board"]
chip = ns["chip"]
device = ns["device"]
terminal_row = ns["terminal_row"]
receipts = ns["receipts"]
STAGE = ns["STAGE"]

CATALOG = ns["CATALOG"]
acquire = ns["acquire"]

def register(key, manufacturer, mpn, project, url, filename):
    CATALOG[key] = {
        "manufacturer": manufacturer,
        "mpn": mpn,
        "project": project,
        "url": url,
        "file": filename
    }

    acquire(key, url, filename)

def simple(
    key, slug, title, family, names,
    art, positions, w, h, props, label="J"
):
    pins = [
        (name, "left" if i < (len(names)+1)//2 else "right")
        for i, name in enumerate(names)
    ]

    device(
        key, slug, title, family,
        art, pins, positions, w, h,
        props, label=label
    )

def common_bus(indices):
    import hashlib

    result = receipts[-1]
    package = STAGE / result["package"]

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

    if root.find("buses") is not None:
        raise RuntimeError("Unexpected existing buses.")

    ids = {
        c.get("id")
        for c in root.findall("./connectors/connector")
    }

    buses = ET.SubElement(root, "buses")
    bus = ET.SubElement(buses, "bus", {"id": "common"})

    for i in indices:
        cid = f"connector{i}"

        if cid not in ids:
            raise RuntimeError("Invalid bus member.")

        ET.SubElement(
            bus, "nodeMember",
            {"connectorId": cid}
        )

    ET.indent(root, space="  ")

    members[part] = ET.tostring(
        root, encoding="utf-8", xml_declaration=True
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
            raise RuntimeError("Bus package CRC failure.")

    temp.replace(package)

    result["sha256"] = hashlib.sha256(
        package.read_bytes()
    ).hexdigest()

    result["common_bus"] = list(indices)

# =====================================================
# 1. Arduino Nano Every
# =====================================================

register(
    "arduino", "Arduino", "ABX00028", "RX-0",
    "https://docs.arduino.cc/resources/datasheets/ABX00028-datasheet.pdf",
    "arduino-abx00028.pdf"
)

w, h = 18, 45

art = rect(
    0.3, 0.3, 17.4, 44.4,
    "#247b88", "#18535c", 0.5
)

art += rect(
    5, 0.5, 8, 6,
    "#bbbbbb", "#666666", 0.5
)

art += chip(5, 17, 8, 8, "4809")

left = [
    "D13", "3.3V", "AREF", "A0", "A1",
    "A2", "A3", "A4", "A5", "A6",
    "A7", "5V", "RESET", "GND", "VIN"
]

right = [
    "D12", "D11", "D10", "D9", "D8",
    "D7", "D6", "D5", "D4", "D3",
    "D2", "GND", "RESET", "RX0", "TX1"
]

pins = []
positions = []

for side, names, x in [
    ("left", left, 1.5),
    ("right", right, 16.5)
]:
    for i, name in enumerate(names):
        y = 5+i*2.54

        art += circle(
            x, y, 0.85, "#c8a34b", "#886b30"
        )

        art += circle(
            x, y, 0.3, "#333333"
        )

        pins.append((name, side))
        positions.append((x, y, 1.5, 1.5))

device(
    "arduino",
    "nano_every_abx00028_functional",
    "Arduino Nano Every ABX00028",
    "Microcontroller Boards",
    art, pins, positions, w, h,
    {
        "microcontroller": "ATmega4809",
        "nominal board dimensions": "45 x 18 mm",
        "logic voltage": "5 V",
        "clock": "20 MHz",
        "flash": "48 KB",
        "SRAM": "6 KB",
        "EEPROM": "256 bytes",
        "header contacts": "30",
        "header pitch": "2.54 mm",
        "USB": "Micro-B",
        "header installation": "Without supplied headers",
        "USB interface coverage": "Artwork only",
        "pinout qualification": "Pending source comparison"
    }
)

# =====================================================
# 2. WAGO 221-415
# =====================================================

register(
    "wago", "WAGO", "221-415", "HydroHerb",
    "https://www.wago.com/us/wire-splicing-connectors/compact-splicing-connector/p/221-415",
    "wago-221-415.html"
)

w, h = 29.8, 18.3

art = rect(
    0.3, 0.3, w-0.6, h-0.6,
    "#d1d1d1", "#888888", 0.5
)

positions = []

for i in range(5):
    x = 3.5+i*5.7

    art += rect(
        x-2, 2, 4, 9,
        "#ef7d22", "#a54d10", 0.4
    )

    art += circle(
        x, 15, 1.5, "#333333"
    )

    positions.append((x, 15, 2.8, 2.8))

simple(
    "wago", "221_415_functional",
    "WAGO 221-415 Five-Way Splicing Connector",
    "Wire Distribution Connectors",
    [f"Terminal {i}" for i in range(1, 6)],
    art, positions, w, h,
    {
        "terminal count": "5",
        "BOM dimensions": "29.8 x 18.3 x 8.15 mm",
        "topology": "Common conductor",
        "connection method": "Lever-operated spring clamp"
    }
)

common_bus(range(5))

# =====================================================
# 3. Same Sky TB010-508-02BE
# =====================================================

register(
    "samesky", "Same Sky", "TB010-508-02BE", "RX-0",
    "https://www.sameskydevices.com/product/resource/tb010-508.pdf",
    "samesky-tb010-508.pdf"
)

w, h = 12, 12

art = rect(
    0.5, 0.5, 11, 11,
    "#347c49", "#245c35", 0.5
)

positions = []

for x in (3.46, 8.54):
    art += circle(
        x, 4, 1.8, "#cccccc", "#666666"
    )

    art += line(
        x-1.2, 4, x+1.2, 4,
        "#555555", 0.4
    )

    art += rect(
        x-1.5, 8, 3, 2, "#222222"
    )

    positions.append((x, 9, 2.5, 2))

simple(
    "samesky", "tb010_508_02be_functional",
    "Same Sky TB010-508-02BE Terminal Block",
    "Screw Terminal Blocks",
    ["Terminal 1", "Terminal 2"],
    art, positions, w, h,
    {
        "terminal count": "2",
        "nominal pitch": "5.08 mm",
        "BOM current rating": "20 A",
        "topology": "Independent terminals"
    }
)

# =====================================================
# 4. SCHURTER FPG1 fuseholder
# =====================================================

register(
    "schurter", "SCHURTER", "3101.0015", "HydroHerb",
    "https://www.schurter.com/en/datasheet/FPG1",
    "schurter-fpg1.html"
)

w, h = 55, 20

art = rect(
    5, 4, 42, 12,
    "#252525", "#555555", 1
)

art += rect(
    4, 2, 10, 16,
    "#444444", "#777777", 1
)

art += rect(47, 6, 6, 3, "#bbbbbb")
art += rect(47, 11, 6, 3, "#bbbbbb")

simple(
    "schurter", "3101_0015_fpg1_functional",
    "SCHURTER FPG1 3101.0015 Panel Fuseholder",
    "Fuseholders",
    ["Terminal 1", "Terminal 2"],
    art, [(51, 7.5, 3, 2.5), (51, 12.5, 3, 2.5)],
    w, h,
    {
        "fuse format": "5 x 20 mm",
        "mounting": "Panel",
        "BOM ingress rating": "IP40",
        "BOM maximum panel thickness": "6 mm",
        "fuse state": "Not simulated"
    },
    label="FH"
)

# =====================================================
# 5-6. SCHURTER FSM cartridge fuses
# =====================================================

for mpn, current in [
    ("0034.2516", "1 A"),
    ("0034.2522", "4 A")
]:
    register(
        "schurter", "SCHURTER", mpn, "HydroHerb",
        "https://www.schurter.com/en/datasheet/FSM_5x20",
        "schurter-fsm.html"
    )

    w, h = 22, 7

    art = rect(
        1, 1, 20, 5,
        "#e2e6e6", "#888888", 0.5
    )

    art += rect(1, 1, 4, 5, "#bbbbbb")
    art += rect(17, 1, 4, 5, "#bbbbbb")
    art += text(7, 4.5, current, 2)

    simple(
        "schurter",
        mpn.replace(".", "_")+"_functional",
        f"SCHURTER FSM {mpn} - {current}",
        "Cartridge Fuses",
        ["Terminal 1", "Terminal 2"],
        art, [(3, 3.5, 3, 4), (19, 3.5, 3, 4)],
        w, h,
        {
            "BOM rated current": current,
            "BOM DC voltage rating": "125 V DC",
            "fuse dimensions": "5 x 20 mm",
            "characteristic": "Medium time lag",
            "project qualification": "Bench validation pending",
            "thermal and clearing behavior": "Not simulated"
        },
        label="F"
    )

# =====================================================
# 7. Keystone 3544-2
# =====================================================

register(
    "keystone", "Keystone Electronics", "3544-2", "RX-0",
    "https://www.keystone-europe.com/wp-content/uploads/2025/08/fuse-clips-contacts-holders.pdf",
    "keystone-fuseholders.pdf"
)

w, h = 24, 24

art = rect(
    4, 3, 16, 15,
    "#292929", "#111111", 0.5
)

art += rect(7, 6, 10, 5, "#111111")
art += rect(7, 18, 2, 4, "#bbbbbb")
art += rect(15, 18, 2, 4, "#bbbbbb")

simple(
    "keystone", "3544_2_functional",
    "Keystone 3544-2 MINI Blade Fuseholder",
    "Fuseholders",
    ["Terminal 1", "Terminal 2"],
    art, [(8, 21, 2, 2), (16, 21, 2, 2)],
    w, h,
    {
        "fuse format": "MINI blade",
        "mounting": "Vertical PCB",
        "physical footprint": "Pending drawing review",
        "fuse state": "Not simulated"
    },
    label="FH"
)

# =====================================================
# 8-10. Littelfuse 297-series fuses
# =====================================================

register(
    "littelfuse", "Littelfuse", "297 Series", "RX-0",
    "https://www.littelfuse.com/",
    "littelfuse-manufacturer.html"
)

for amps, color in [
    (1, "#333333"),
    (2, "#888888"),
    (5, "#d6ad77")
]:
    w, h = 14, 18

    art = rect(
        1.5, 1, 11, 10,
        color, "#555555", 0.5
    )

    art += text(
        5, 7, str(amps), 3, "#ffffff"
    )

    art += rect(3, 11, 2, 5, "#bbbbbb")
    art += rect(9, 11, 2, 5, "#bbbbbb")

    simple(
        "littelfuse", f"297_series_{amps}a_functional",
        f"Littelfuse 297 Series MINI Fuse - {amps} A",
        "Blade Fuses",
        ["Terminal 1", "Terminal 2"],
        art, [(4, 15, 2, 2), (10, 15, 2, 2)],
        w, h,
        {
            "BOM rated current": f"{amps} A",
            "series": "297",
            "format": "MINI blade",
            "exact ordering suffix": "Pending",
            "source specificity": "Manufacturer homepage only",
            "project qualification": "Candidate fuse rating",
            "thermal behavior": "Not simulated"
        },
        label="F"
    )

# =====================================================
# 11-15. JST PH vertical headers
# =====================================================

for count in (2, 3, 4, 5, 10):
    mpn = f"B{count}B-PH-K-S(LF)(SN)"

    register(
        "jst", "JST", mpn, "RX-0",
        "https://www.jst.com/wp-content/uploads/2021/09/ePH.pdf",
        "jst-ph-series.pdf"
    )

    w, h = count*2+6, 10

    art = rect(
        1, 1, w-2, 8,
        "#eeeeea", "#999999", 0.4
    )

    art += rect(
        2, 3, w-4, 4,
        "#c9c9c4", "#999999", 0.3
    )

    positions = []

    for i in range(count):
        x = 4+i*2

        art += rect(
            x-0.4, 4, 0.8, 2,
            "#c6a14d", "#886b30"
        )

        art += text(
            x-0.4, 2.5, str(i+1), 1
        )

        positions.append((x, 5, 1.2, 2))

    simple(
        "jst", f"b{count}b_ph_k_s_functional",
        f"JST {mpn} Header",
        "JST PH Connectors",
        [f"Pin {i+1}" for i in range(count)],
        art, positions, w, h,
        {
            "contact count": str(count),
            "nominal pitch": "2.0 mm",
            "series": "PH",
            "mounting": "Vertical through-hole",
            "mating housing": f"PHR-{count}",
            "topology": "Independent contacts",
            "pin numbering orientation": "Pending drawing review"
        }
    )

# =====================================================
# 16-19. Kingbright through-hole LEDs
# =====================================================

for mpn, diameter, color_name, color in [
    ("WP7104QWC/D", 3, "White", "#eeeeee"),
    ("WP7113QWC/D", 5, "White", "#eeeeee"),
    ("WP710A10ID", 3, "Red", "#c93434"),
    ("WP710A10YD", 3, "Yellow", "#e5c73c")
]:
    register(
        "kingbright", "Kingbright", mpn, "RX-0",
        "https://www.kingbrightusa.com/",
        "kingbright-manufacturer.html"
    )

    w, h = 12, 20
    x = 6
    r = diameter/2

    art = (
        f'<path d="M {x-r} 10 V 5 '
        f'A {r} {r} 0 0 1 {x+r} 5 V 10 Z" '
        f'fill="{color}" stroke="#888888" '
        'stroke-width="0.2"/>'
    )

    art += rect(
        x-r-0.3, 9.5, diameter+0.6, 1,
        color, "#888888", 0.2
    )

    art += line(
        4.73, 10.5, 4.73, 18,
        "#bbbbbb", 0.5
    )

    art += line(
        7.27, 10.5, 7.27, 16,
        "#bbbbbb", 0.5
    )

    slug = mpn.lower().replace("/", "_")

    simple(
        "kingbright", slug+"_functional",
        f"Kingbright {mpn} - {diameter} mm {color_name} LED",
        "Through-Hole LEDs",
        ["Anode", "Cathode"],
        art, [(4.73, 18, 1.2, 2), (7.27, 16, 1.2, 2)],
        w, h,
        {
            "BOM lens diameter": f"{diameter} mm",
            "BOM emission color": color_name,
            "polarity": "Anode and cathode",
            "source specificity": "Manufacturer homepage only",
            "forward voltage": "Pending exact datasheet",
            "rated current": "Pending exact datasheet",
            "SPICE model": "Pending electrical qualification"
        },
        label="D"
    )

# =====================================================
# Validate and promote the complete batch
# =====================================================

if len(receipts) != 19:
    raise RuntimeError(
        f"Expected 19 components; got {len(receipts)}"
    )

modules = [r["moduleId"] for r in receipts]

if len(modules) != len(set(modules)):
    raise RuntimeError("Duplicate module identities.")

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

receipt = VALIDATION / "project-hardware-generation.json"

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
