import collections
import hashlib
import json
import re
import sys
from pathlib import Path

import pymupdf

root = Path(sys.argv[1])
validation = root / "validation"

def load(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )

def save(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

def sha(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

report = []

for board in ("UNO-Q", "VENTUNO-Q"):
    print(f"\n=== {board} ===")

    source = root / "sources" / "Arduino" / board

    definition_path = (
        root / "definitions" / "canonical" /
        f"{board.lower()}.json"
    )

    definition = load(definition_path)

    destination = (
        validation / "pinout-reconciliation" / board
    )

    destination.mkdir(parents=True, exist_ok=True)

    documents = [
        path for path in source.rglob("*.pdf")
        if "pinout" in path.stem.lower()
    ]

    if not documents:
        raise FileNotFoundError(
            f"No official pinout for {board}"
        )

    unique_documents = {}
    for path in documents:
        unique_documents.setdefault(sha(path), path)

    evidence = []

    for digest, path in unique_documents.items():
        print(f"Official pinout: {path.name}")

        with pymupdf.open(path) as doc:
            for index, page in enumerate(doc, 1):
                blocks = []

                for block in page.get_text("dict")["blocks"]:
                    if block.get("type") != 0:
                        continue

                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            text = span["text"].strip()

                            if text:
                                blocks.append({
                                    "text": text,
                                    "bbox": list(span["bbox"]),
                                    "font": span["font"],
                                    "size": span["size"],
                                    "color": span["color"]
                                })

                evidence.append({
                    "document": path.name,
                    "sha256": digest,
                    "page": index,
                    "width": page.rect.width,
                    "height": page.rect.height,
                    "labels": blocks
                })

                prefix = (
                    f"{digest[:12]}-page-{index:02}"
                )

                preview = destination / f"{prefix}.png"

                if not preview.exists():
                    page.get_pixmap(
                        dpi=200,
                        alpha=False
                    ).save(preview)

                print(
                    f"Page {index}: "
                    f"{len(blocks)} text labels"
                )

    grouped = collections.defaultdict(list)

    for connector in definition["connectors"]:
        grouped[connector["reference"]].append({
            "connector_id": connector["connector_id"],
            "physical_identity":
                connector["physical_identity"],
            "pad": connector["pad_number"],
            "net": connector["net"],
            "layer": connector["layer"],
            "position":
                connector["board_xy_candidate"],
            "pinout_verified":
                connector["pinout_verified"]
        })

    reconciliation = []

    for reference, contacts in sorted(grouped.items()):
        print(
            f"\n{reference}: "
            f"{len(contacts)} contacts"
        )

        for contact in contacts:
            print(
                f"  {contact['pad']:8} "
                f"{contact['net'] or 'NO NET'}"
            )

        reconciliation.append({
            "reference": reference,
            "contacts": contacts,
            "official_mapping_status": "pending"
        })

    save(
        destination / "official-labels.json",
        evidence
    )

    save(
        destination / "connector-reconciliation.json",
        reconciliation
    )

    # Retain unresolved and duplicate net candidates.
    # No electrical mapping is automatically approved.

    no_net = [
        item["physical_identity"]
        for item in definition["connectors"]
        if not item["net"]
    ]

    record = {
        "board": board,
        "canonical_sha256": sha(definition_path),
        "official_documents": len(unique_documents),
        "official_pages": len(evidence),
        "contacts": len(definition["connectors"]),
        "interfaces": len(grouped),
        "contacts_without_net": no_net,
        "exceptions": definition["exceptions"],
        "pinout_verified": False,
        "geometry_verified": False
    }

    save(destination / "summary.json", record)

    report.append(record)

save(
    validation / "pinout-reconciliation-summary.json",
    report
)

print("\n=== RECONCILIATION SUMMARY ===")
print(json.dumps(report, indent=2))
print("PASS: Official pinout evidence prepared.")
print("Canonical definitions unchanged.")
print("Existing Fritzing packages unchanged.")
