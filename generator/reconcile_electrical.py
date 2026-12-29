import collections
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1])
kicad = Path(sys.argv[2])
validation = root / "validation"
definitions = root / "definitions" / "extracted"

def save(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

def load(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )

def run(args, timeout=300):
    result = subprocess.run(
        [str(arg) for arg in args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout
    )

    return {
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr
    }

connector_pattern = re.compile(
    r"^(?:J[A-Z]*|CN[A-Z]*|CON[A-Z]*|"
    r"QWIIC|JFAN|JBTN|JSPI)"
    r"(?:\d+(?:_\d+)?)?$",
    re.I
)

semiconductor_pattern = re.compile(
    r"^(?:U|IC|Q|D|LED)\d",
    re.I
)

report = []
model_inventory = collections.defaultdict(list)

for board in ("UNO-Q", "VENTUNO-Q"):
    print(f"\n=== {board} ===")

    data = load(
        definitions / f"{board.lower()}-pcb.json"
    )

    source = (
        root / "sources" / "Arduino" / board
    )

    connectors = []
    unresolved = []
    missing_values = []
    passive_inventory = []

    for fp in data["footprints"]:
        ref = fp["reference"]
        value = fp["value"]

        if connector_pattern.fullmatch(ref):
            connectors.append(fp)

        elif re.match(r"^J", ref, re.I):
            unresolved.append(fp)

        if semiconductor_pattern.match(ref):
            if value.strip():
                model_inventory[value].append({
                    "board": board,
                    "reference": ref,
                    "pads": fp["pads"]
                })
            else:
                missing_values.append(ref)

        if re.match(r"^[RCL]\d", ref, re.I):
            passive_inventory.append({
                "reference": ref,
                "value": value,
                "pads": fp["pads"]
            })

    print(f"Connector candidates: {len(connectors)}")

    for fp in sorted(
        connectors,
        key=lambda item: item["reference"]
    ):
        print(
            f"\n{fp['reference']} | "
            f"{fp['value'] or 'VALUE UNAVAILABLE'} | "
            f"{fp['layer']} | "
            f"{len(fp['pads'])} pads"
        )

        for pad in fp["pads"]:
            if not pad["number"]:
                continue

            print(
                f"  {pad['number']:8} "
                f"{pad['net'] or 'NO NET'}"
            )

    print(
        f"\nUnresolved connector references: "
        f"{len(unresolved)}"
    )

    print(
        f"Semiconductors missing values: "
        f"{len(missing_values)}"
    )

    # Extract targeted reference evidence from
    # manufacturer schematic documents.
    evidence = []

    references = set(missing_values)

    references.update(
        item["reference"]
        for item in passive_inventory
        if not item["value"]
    )

    for path in sorted(
        (source / "extracted").rglob("page-*.txt")
    ):
        if "schematic" not in str(path).lower():
            continue

        lines = path.read_text(
            encoding="utf-8"
        ).splitlines()

        for index, line in enumerate(lines):
            tokens = set(re.findall(
                r"\b[A-Z]+\d+(?:_\d+)?\b",
                line
            ))

            matches = sorted(
                tokens.intersection(references)
            )

            if not matches:
                continue

            evidence.append({
                "file": str(path.relative_to(root)),
                "line": index + 1,
                "references": matches,
                "context": lines[
                    max(0, index - 4):
                    index + 5
                ]
            })

    # Preserve BOM and manufacturing CSV data
    # without assuming it contains part values.
    csv_inventory = []

    for path in sorted(
        (source / "native").rglob("*.csv")
    ):
        if (
            path.name.startswith("._")
            or "__MACOSX" in path.parts
        ):
            continue

        try:
            with path.open(
                encoding="utf-8-sig",
                errors="replace",
                newline=""
            ) as stream:
                rows = list(csv.reader(stream))

            csv_inventory.append({
                "file": str(path.relative_to(root)),
                "row_count": len(rows),
                "sample": rows[:5]
            })

        except Exception as exc:
            csv_inventory.append({
                "file": str(path),
                "error": str(exc)
            })

    record = {
        "board": board,
        "connectors": connectors,
        "unresolved_connectors": unresolved,
        "semiconductors_missing_values": missing_values,
        "passive_inventory": passive_inventory,
        "manufacturer_reference_evidence": evidence,
        "manufacturing_csv_inventory": csv_inventory,
        "pin_mapping_qualified": False
    }

    save(
        definitions /
        f"{board.lower()}-electrical-candidates.json",
        record
    )

    report.append({
        "board": board,
        "connector_candidates": len(connectors),
        "unresolved_connectors": len(unresolved),
        "missing_semiconductor_values": len(
            missing_values
        ),
        "passive_components": len(
            passive_inventory
        ),
        "reference_evidence_records": len(evidence),
        "manufacturing_csv_files": len(csv_inventory)
    })

    print(
        f"Manufacturer reference evidence: "
        f"{len(evidence)} records"
    )

    for item in csv_inventory:
        print(
            "Manufacturing CSV:",
            item["file"]
        )
        print(json.dumps(
            item.get("sample", []),
            ensure_ascii=False
        ))

print("\n=== UNIQUE SPICE MODEL CANDIDATES ===")

models = []

for mpn, instances in sorted(
    model_inventory.items()
):
    models.append({
        "manufacturer_part_number": mpn,
        "instance_count": len(instances),
        "instances": instances,
        "model_status": "not_acquired",
        "qualification_status": "pending"
    })

    print(f"{mpn:40} {len(instances):4}")

save(
    definitions / "semiconductor-model-inventory.json",
    models
)

# Convert the VENTUNO Q schematic sheets.
# Start with Qwiic, power and expansion interfaces.

print("\n=== VENTUNO Q SCHEMATIC CONVERSION ===")

source = (
    root / "sources" / "Arduino" /
    "VENTUNO-Q"
)

destination = source / "converted" / "schematics"
destination.mkdir(parents=True, exist_ok=True)

priority = {
    "QWIIC",
    "HEADERS_UNO",
    "HEADERS_JCTL",
    "HEADERS_JHAT",
    "HEADERS_JMEDIA_JMISC",
    "HEADERS_JOMEGA",
    "POWER",
    "POWER_DCDC_SOM",
    "POWER_REGULATORS_CARRIER",
    "TRANSLATOR_4CH",
    "TRANSLATOR_8CH",
    "CAN_PHY",
    "USB_PD_CONTROLLER",
    "LOAD_SWITCH_5V",
    "STM32"
}

help_result = run([
    kicad, "sch", "import", "--help"
])

help_text = (
    help_result["stdout"] +
    help_result["stderr"]
)

conversions = []

if (
    help_result["returncode"] == 0
    and "--output" in help_text
):
    for path in sorted(
        (source / "native").rglob("*.SchDoc")
    ):
        if path.stem.upper() not in priority:
            continue

        target = (
            destination /
            f"{path.stem}.kicad_sch"
        )

        if target.exists():
            result = {
                "source": str(path),
                "target": str(target),
                "status": "existing_unqualified"
            }

        else:
            try:
                result = run([
                    kicad, "sch", "import",
                    "--output", target, path
                ], timeout=300)

                result["source"] = str(path)
                result["target"] = str(target)

                valid = (
                    target.is_file()
                    and "(kicad_sch" in
                    target.read_text(
                        encoding="utf-8",
                        errors="replace"
                    )[:1024]
                )

                result["status"] = (
                    "converted_unqualified"
                    if result["returncode"] == 0
                    and valid
                    else "conversion_failed"
                )

            except Exception as exc:
                result = {
                    "source": str(path),
                    "target": str(target),
                    "status": "conversion_failed",
                    "error": str(exc)
                }

        conversions.append(result)

        print(
            f"{path.stem}: "
            f"{result['status']}"
        )

        if result.get("stderr"):
            print(result["stderr"][-500:])

else:
    print("Schematic import syntax requires review.")

save(
    validation / "ventuno-schematic-conversion.json",
    conversions
)

save(
    validation / "electrical-reconciliation-summary.json",
    {
        "boards": report,
        "unique_semiconductor_models": len(models),
        "schematic_conversions": conversions,
        "existing_components_modified": False
    }
)

print("\n=== SUMMARY ===")
print(json.dumps(report, indent=2))
print(f"Unique semiconductor models: {len(models)}")
print(f"Schematic conversion records: {len(conversions)}")
print("Existing Fritzing packages unchanged.")
print("PASS: Inventory and reconciliation stage completed.")
