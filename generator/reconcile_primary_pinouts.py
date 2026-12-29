import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import fitz

ROOT = Path(sys.argv[1])
CANONICAL = ROOT / "definitions" / "canonical"
VALIDATION = ROOT / "validation"
ARTWORK = ROOT / "previews" / "manufacturer-artwork"

ARTWORK.mkdir(parents=True, exist_ok=True)

STAMP = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

BACKUP = ROOT / "rollback" / f"pinout-{STAMP}"
BACKUP.mkdir(parents=True, exist_ok=False)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_json(path, data):
    temp = path.with_suffix(".partial")
    temp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    temp.replace(path)

def mapping(reference, names):
    return {
        f"{reference}.{i}": name
        for i, name in enumerate(names, 1)
    }

ANALOG = [
    "BOOT", "IOREF", "RESET", "3V3",
    "5V", "GND", "GND", "VIN",
    "A0 / D14", "A1 / D15", "A2 / D16",
    "A3 / D17", "A4 / D18", "A5 / D19"
]

DIGITAL = [
    *[f"D{i}" for i in range(14)],
    "GND", "AREF", "D20 / SDA", "D21 / SCL"
]

UNO_MAPPING = {
    **mapping("JANALOG1", ANALOG),
    **mapping("JDIGITAL1", DIGITAL),
    **mapping("QWIIC1", [
        "GND", "3V3", "I2C4 SDA", "I2C4 SCL"
    ]),
    **mapping("JSPI1", [
        "MISO", "5V", "SCK",
        "MOSI", "RESET", "GND"
    ]),
    **mapping("JCTL1", [
        "GND", "USB BOOT", "VOL DOWN",
        "SOC UART TX", "VOL UP",
        "SOC UART RX", "GND",
        "PMIC RESET", "1V8", "VBUS DISABLE"
    ])
}

VENT_MAPPING = {
    **mapping("J13", [
        "GND", "3V3", "I2C3 SDA", "I2C3 SCL"
    ])
}

CONFIGS = [
    {
        "file": "uno-q.json",
        "directory": "UNO-Q",
        "sku": "ABX00162",
        "mapping": UNO_MAPPING,
        "metadata": {
            "manufacturer": "Arduino",
            "processor": "Qualcomm QRB2210",
            "dc_input_voltage": "7-24 V",
            "qwiic_voltage": "3.3 V",
            "qwiic_interface": "I2C4",
            "jctl_logic_voltage": "1.8 V",
            "mcu_gpio_logic_voltage": "3.3 V",
            "analog_exceptions": (
                "A0 and A1 are not 5 V tolerant"
            ),
            "spi_sharing": (
                "JSPI and JDIGITAL share SPI2"
            )
        },
        # Normalized crop of official pinout page 1.
        # This is artwork extraction, not CAD registration.
        "crop": (0.324, 0.111, 0.570, 0.565)
    },
    {
        "file": "ventuno-q.json",
        "directory": "VENTUNO-Q",
        "sku": "ABX00181",
        "mapping": VENT_MAPPING,
        "metadata": {
            "manufacturer": "Arduino",
            "processor": "Qualcomm Dragonwing IQ-8275",
            "dc_input_voltage": "7-24 V",
            "recommended_dc_input": "12-24 V",
            "qwiic_voltage": "3.3 V",
            "qwiic_interface": "I2C3",
            "qwiic_current_limit": "2.8 A",
            "jctl_logic_voltage": "1.8 V",
            "ethernet": "2.5 GbE",
            "usb_a_current": "1.8 A per connector",
            "uart_bridge_requirement": "Open drain"
        },
        "crop": (0.224, 0.240, 0.824, 0.707)
    }
]

def locate_pinout(config):
    folder = (
        ROOT / "sources" / "Arduino"
        / config["directory"] / "downloads"
    )

    candidates = list(
        folder.rglob("*full-pinout.pdf")
    )

    matches = [
        p for p in candidates
        if config["sku"].lower() in p.name.lower()
    ]

    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one official pinout: {folder}"
        )

    return matches[0]

def domain_for(contact, config):
    ref = contact["reference"]
    name = contact.get("display_name") or ""

    if name == "GND":
        return "Ground"

    if name == "3V3":
        return "3.3 V supply"

    if name == "5V":
        return "5 V supply"

    if name == "VIN":
        return "DC input 7-24 V"

    if name == "1V8":
        return "1.8 V supply"

    if ref in {"JCTL", "JCTL1"}:
        return "1.8 V control interface"

    if ref in {"QWIIC1", "J13"}:
        if "SDA" in name or "SCL" in name:
            return "3.3 V I2C"

    if ref in {"JANALOG1", "JDIGITAL1"}:
        if name.startswith(("A", "D")):
            if name not in {"AREF"}:
                return "3.3 V MCU GPIO"

    return contact.get("voltage_domain")

def extract_artwork(config, source):
    stem = config["directory"].lower()

    svg_path = ARTWORK / f"{stem}-reference.svg"
    png_path = ARTWORK / f"{stem}-reference.png"

    with fitz.open(source) as doc:
        page = doc[0]
        bounds = page.rect
        x0, y0, x1, y1 = config["crop"]

        clip = fitz.Rect(
            bounds.x0 + bounds.width * x0,
            bounds.y0 + bounds.height * y0,
            bounds.x0 + bounds.width * x1,
            bounds.y0 + bounds.height * y1
        )

        # Create a cropped vector PDF in memory.
        cropped = fitz.open()

        dest = cropped.new_page(
            width=clip.width,
            height=clip.height
        )

        dest.show_pdf_page(
            dest.rect,
            doc,
            0,
            clip=clip
        )

        svg_path.write_text(
            dest.get_svg_image(text_as_path=True),
            encoding="utf-8"
        )

        dest.get_pixmap(dpi=300).save(png_path)

        cropped.close()

    return {
        "svg": str(svg_path),
        "png": str(png_path),
        "source": str(source),
        "source_sha256": sha(source),
        "source_page": 1,
        "normalized_crop": config["crop"],
        "license": "CC BY-SA 4.0",
        "attribution": "Arduino",
        "modification": "Cropped official pinout artwork",
        "cad_registration_verified": False,
        "artwork_qualified": False
    }

def reconcile(config):
    path = CANONICAL / config["file"]
    definition = json.loads(
        path.read_text(encoding="utf-8-sig")
    )

    source = locate_pinout(config)

    shutil.copy2(path, BACKUP / path.name)

    before = [
        (
            c["physical_identity"],
            c["connector_id"],
            c.get("net"),
            c["board_xy_candidate"]
        )
        for c in definition["connectors"]
    ]

    updated = []
    unmatched = set(config["mapping"])

    for contact in definition["connectors"]:
        identity = contact["physical_identity"]

        if identity not in config["mapping"]:
            continue

        contact["display_name"] = (
            config["mapping"][identity]
        )

        contact["voltage_domain"] = domain_for(
            contact, config
        )

        contact["pinout_evidence"] = {
            "document": source.name,
            "source_sha256": sha(source),
            "method": (
                "Official pinout illustration "
                "and CAD contact mapping"
            ),
            "status": "reference_reconciled_candidate"
        }

        # Do not claim independent verification.
        contact["pinout_verified"] = False

        updated.append(identity)
        unmatched.discard(identity)

    if unmatched:
        raise RuntimeError(
            f"Unmatched contacts: {sorted(unmatched)}"
        )

    after = [
        (
            c["physical_identity"],
            c["connector_id"],
            c.get("net"),
            c["board_xy_candidate"]
        )
        for c in definition["connectors"]
    ]

    assert before == after

    definition.setdefault("metadata", {}).update(
        config["metadata"]
    )

    definition["manufacturer_artwork"] = (
        extract_artwork(config, source)
    )

    definition["pinout_revision"] = 2

    definition["pinout_status"] = (
        "partial_reference_reconciliation"
    )

    write_json(path, definition)

    return {
        "board": config["directory"],
        "total_contacts": len(definition["connectors"]),
        "updated_labels": len(updated),
        "remaining_contacts": (
            len(definition["connectors"]) - len(updated)
        ),
        "identities_preserved": True,
        "coordinates_preserved": True,
        "nets_preserved": True,
        "pinout_qualified": False,
        "artwork": definition["manufacturer_artwork"],
        "definition_sha256": sha(path)
    }

results = []

try:
    for config in CONFIGS:
        result = reconcile(config)
        results.append(result)

        print(
            f"PASS: {result['board']} | "
            f"{result['updated_labels']} labels updated | "
            f"{result['remaining_contacts']} remaining"
        )

except Exception:
    for config in CONFIGS:
        original = BACKUP / config["file"]

        if original.exists():
            shutil.copy2(
                original,
                CANONICAL / config["file"]
            )

    raise

report = {
    "revision": 2,
    "status": "partial_reconciliation",
    "boards": results,
    "rollback": str(BACKUP),
    "final_release_authorized": False
}

write_json(
    VALIDATION / "arduino-pinout-revision-2.json",
    report
)

print("PASS: Connector identities preserved.")
print("PASS: Electrical nets preserved.")
print("PASS: Corrected coordinates preserved.")
print("PASS: Manufacturer vector references extracted.")
print("Artwork:", ARTWORK)
print("Rollback:", BACKUP)
