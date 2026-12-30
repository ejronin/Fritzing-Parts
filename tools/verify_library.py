from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
catalog = json.loads(
    (root / "catalog.json").read_text(encoding="utf-8")
)

expected = set()

for item in catalog:
    package = root / item["file"]
    expected.add(package.resolve())

    assert hashlib.sha256(
        package.read_bytes()
    ).hexdigest() == item["sha256"]

    with ZipFile(package) as archive:
        assert archive.testzip() is None

        name = next(
            n for n in archive.namelist()
            if n.endswith(".fzp")
        )

        part = ET.fromstring(archive.read(name))

        assert part.get("moduleId") == item["module_id"]

        connectors = part.findall("./connectors/connector")

        active = [
            c for c in connectors
            if c.find("./views/breadboardView/p") is not None
        ]

        assert len(active) == item[
            "selectable_breadboard_connections"
        ]

        if item["physical_contacts"] is not None:
            assert len(connectors) == (
                item["physical_contacts"]
                + item["logical_interfaces"]
            )

        for view, filename in (
            ("breadboard", "breadboard.svg"),
            ("schematic", "schematic.svg"),
            ("pcb", "footprint.svg"),
            ("icon", "icon.svg")
        ):
            member = next(
                n for n in archive.namelist()
                if n.startswith(f"svg.{view}.")
                and n.endswith(".svg")
            )

            assert (
                package.parent / filename
            ).read_bytes() == archive.read(member)

    print("PASS:", item["name"])

assert len(catalog) == 4

assert {
    p.resolve() for p in (root / "parts").rglob("*.fzpz")
} == expected

print("PASS: Exactly four approved packages")
