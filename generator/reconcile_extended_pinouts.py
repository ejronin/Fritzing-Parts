import hashlib
import json
import shutil
import sys
import zipfile

from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(sys.argv[1])
CANONICAL = ROOT / "definitions" / "canonical"
VALIDATION = ROOT / "validation"

STAMP = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

BACKUP = ROOT / "rollback" / f"header-reconciliation-{STAMP}"
BACKUP.mkdir(parents=True, exist_ok=False)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_json(path, data):
    temporary = path.with_suffix(".partial")
    temporary.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    temporary.replace(path)

# Physical contact number, CAD net and candidate public label.
# Net assertions prevent silently applying a reversed pinout.

ANALOG = [
    ("BOOT0", "BOOT"),
    ("+3V3_LIMITED", "IOREF"),
    ("NRST", "RESET"),
    ("+3V3_LIMITED", "3V3"),
    ("+5V_LIMITED", "5V"),
    ("GND", "GND"),
    ("GND", "GND"),
    ("NetD2_2", "VIN"),
    ("PA4", "A0 / D14"),
    ("PA5", "A1 / D15"),
    ("PE12", "A2 / D16"),
    ("PE13", "A3 / D17"),
    ("PE14", "A4 / D18"),
    ("PE15", "A5 / D19")
]

DIGITAL = [
    ("PB11", "D0 / RX"),
    ("PB10", "D1 / TX"),
    ("PB0", "D2"),
    ("PB1", "D3"),
    ("PB6", "D4"),
    ("PB5", "D5"),
    ("PB2", "D6"),
    ("PB3", "D7"),
    ("PB4", "D8"),
    ("PB7", "D9"),
    ("PB12", "D10 / CS"),
    ("PB15", "D11 / MOSI"),
    ("PB14", "D12 / MISO"),
    ("PB13", "D13 / SCK"),
    ("GND", "GND"),
    ("NetC107_2", "AREF"),
    ("PH12", "D20 / SDA"),
    ("PH11", "D21 / SCL")
]

SPI = [
    ("PF14", "MISO"),
    ("+5V_LIMITED", "5V"),
    ("PC10", "SCK"),
    ("PC12", "MOSI"),
    ("NRST", "RESET"),
    ("GND", "GND")
]

def build_mapping(reference, rows):
    return {
        f"{reference}.{index}": {
            "net": net,
            "label": label
        }
        for index, (net, label) in enumerate(rows, 1)
    }

VENT_MAPPING = {
    **build_mapping("JANALOG", ANALOG),
    **build_mapping("JDIGITAL", DIGITAL),
    **build_mapping("JSPI", SPI)
}

def identity_snapshot(definition):
    return [
        (
            c["physical_identity"],
            c["connector_id"],
            c.get("net"),
            c["board_xy_candidate"]
        )
        for c in definition["connectors"]
    ]

def reconcile(filename):
    path = CANONICAL / filename
    shutil.copy2(path, BACKUP / filename)

    definition = json.loads(
        path.read_text(encoding="utf-8-sig")
    )

    original = identity_snapshot(definition)

    mapping = (
        VENT_MAPPING
        if filename == "ventuno-q.json"
        else {}
    )

    pending = set(mapping)
    updated = 0
    cad_labels = 0
    exceptions = []

    for contact in definition["connectors"]:
        identity = contact["physical_identity"]
        net = contact.get("net") or ""

        if identity in mapping:
            expected = mapping[identity]

            if net != expected["net"]:
                exceptions.append({
                    "identity": identity,
                    "expected_net": expected["net"],
                    "actual_net": net
                })
                continue

            contact["display_name"] = expected["label"]

            contact["pinout_evidence"] = {
                "method": "Explicit CAD net assertion",
                "expected_net": expected["net"],
                "status": "candidate_public_label"
            }

            if contact["reference"] == "JSPI":
                contact["interface"] = "SPI header"

            contact["pinout_verified"] = False

            pending.discard(identity)
            updated += 1

        elif not contact.get("display_name"):
            contact["display_name"] = net or identity

            contact["pinout_evidence"] = {
                "method": "Manufacturer CAD net",
                "status": "cad_label_only"
            }

            cad_labels += 1

        contact["description"] = (
            f"{contact['display_name']} | "
            f"Physical contact: {identity} | "
            f"CAD net: {net or 'unassigned'}"
        )

        if net == "GND":
            contact["voltage_domain"] = "Ground"

    if exceptions or pending:
        raise RuntimeError(
            json.dumps({
                "board": filename,
                "net_mismatches": exceptions,
                "unresolved_mapping": sorted(pending)
            }, indent=2)
        )

    assert original == identity_snapshot(definition)

    definition["pinout_revision"] = 3
    definition["pinout_status"] = (
        "primary_headers_and_cad_labels"
    )

    write_json(path, definition)

    result = {
        "board": filename,
        "contacts": len(definition["connectors"]),
        "primary_labels_updated": updated,
        "additional_cad_labels": cad_labels,
        "identities_preserved": True,
        "nets_preserved": True,
        "coordinates_preserved": True,
        "pinout_qualified": False,
        "sha256": sha(path)
    }

    print(json.dumps(result, indent=2))

    return result

results = []

try:
    for filename in ("uno-q.json", "ventuno-q.json"):
        results.append(reconcile(filename))

except Exception:
    for original in BACKUP.glob("*.json"):
        shutil.copy2(original, CANONICAL / original.name)
    raise

write_json(
    VALIDATION / "arduino-pinout-revision-3.json",
    {
        "boards": results,
        "rollback": str(BACKUP),
        "final_release_qualified": False
    }
)

# Collect only the evidence needed for visual composition.
archive = VALIDATION / "arduino-artwork-review.zip"

with zipfile.ZipFile(
    archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6
) as output:

    for folder, pattern in [
        ("previews/populated-board", "*.png"),
        ("previews/manufacturer-artwork", "*.svg"),
        ("previews/manufacturer-artwork", "*.png"),
        ("previews/normalized-artwork", "Edge.Cuts.svg"),
        ("previews/normalized-artwork", "F.SilkS.svg"),
        ("definitions/canonical", "*.json")
    ]:
        for path in sorted((ROOT / folder).rglob(pattern)):
            output.write(
                path,
                path.relative_to(ROOT).as_posix()
            )

    for name in (
        "cad-artwork-normalization.json",
        "arduino-pinout-revision-3.json",
        "populated-board-rendering.json"
    ):
        path = VALIDATION / name

        output.write(
            path,
            path.relative_to(ROOT).as_posix()
        )

with zipfile.ZipFile(archive) as check:
    assert check.testzip() is None
    print("Archive members:", len(check.namelist()))

print("PASS: Artwork evidence collected.")
print("Archive:", archive)
print("Bytes:", archive.stat().st_size)
print("SHA256:", sha(archive))
