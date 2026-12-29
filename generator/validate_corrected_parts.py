import hashlib
import json
import sys
import zipfile
import xml.etree.ElementTree as ET

from pathlib import Path

root = Path(sys.argv[1])
parts = root / "parts" / "arduino-candidates"

expected = {
    "fcc_arduino_uno_q_4gb.fzpz": (
        "fcc.arduino.uno_q.4gb.v1", 196
    ),
    "fcc_arduino_uno_q_2gb.fzpz": (
        "fcc.arduino.uno_q.2gb.v1", 196
    ),
    "fcc_arduino_ventuno_q.fzpz": (
        "fcc.arduino.ventuno_q.v1", 539
    )
}

results = []

for filename, (module_id, count) in expected.items():
    path = parts / filename

    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None, filename

        names = archive.namelist()

        fzp_name = next(
            n for n in names if n.endswith(".fzp")
        )

        fzp = ET.fromstring(archive.read(fzp_name))

        assert fzp.attrib["moduleId"] == module_id

        connectors = fzp.findall("./connectors/connector")

        assert len(connectors) == count

        ids = [c.attrib["id"] for c in connectors]

        assert len(ids) == len(set(ids))

        views = {}

        for view in (
            "breadboard", "schematic", "pcb", "icon"
        ):
            name = next(
                n for n in names
                if n.startswith(f"svg.{view}.")
            )

            svg = ET.fromstring(archive.read(name))

            svg_ids = [
                e.attrib["id"]
                for e in svg.iter()
                if "id" in e.attrib
            ]

            assert len(svg_ids) == len(set(svg_ids)), (
                filename, view, "duplicate SVG IDs"
            )

            available = set(svg_ids)
            checked = 0

            for connector in connectors:
                for pin in connector.findall(
                    f"./views/{view}View/p"
                ):
                    for attribute in ("svgId", "terminalId"):
                        target = pin.get(attribute)

                        if target:
                            assert target in available, (
                                filename, view, target
                            )
                            checked += 1

            views[view] = {
                "svg_elements": sum(1 for _ in svg.iter()),
                "references_checked": checked,
                "valid": True
            }

        result = {
            "filename": filename,
            "module_id": module_id,
            "connectors": count,
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(
                path.read_bytes()
            ).hexdigest(),
            "views": views,
            "structural_validation": True,
            "runtime_qualified": False
        }

        results.append(result)

        print(
            f"PASS: {filename} | "
            f"{count} connectors | four valid SVG views"
        )

receipt = root / "validation" / "arduino-corrected-validation.json"

receipt.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

print("\nPASS: All corrected packages structurally valid.")
print("Receipt:", receipt)
