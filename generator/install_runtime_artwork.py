import hashlib
import json
import shutil
import sys
import zipfile
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path

root = Path(sys.argv[1])
installed = Path(sys.argv[2])
parts = root / "parts" / "arduino-candidates"

configs = {
    "fcc_arduino_uno_q_4gb": "fcc.arduino.uno_q.4gb.v1",
    "fcc_arduino_uno_q_2gb": "fcc.arduino.uno_q.2gb.v1",
    "fcc_arduino_ventuno_q": "fcc.arduino.ventuno_q.v1"
}

stamp = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

backup = root / "rollback" / f"runtime-install-v2-{stamp}"
backup.mkdir(parents=True, exist_ok=False)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def connectors(element):
    return {
        c.get("id")
        for c in element.findall("./connectors/connector")
    }

def locate_definition(module_id):
    matches = []

    for path in installed.rglob("*"):
        if not path.is_file():
            continue

        if not (
            path.name.lower().endswith(".fzp")
            or path.name.lower().endswith(".fzp.xml")
        ):
            continue

        try:
            definition = ET.parse(path).getroot()
        except (ET.ParseError, OSError):
            continue

        if definition.get("moduleId") == module_id:
            matches.append((path, definition))

    return matches

def locate_svg(fzp_path, module_id, view, image):
    image = image.replace("\\", "/")
    filename = image.rsplit("/", 1)[-1]

    bases = [
        fzp_path.parent,
        installed / module_id
    ]

    candidates = set()

    for base in bases:
        for relative in (
            image,
            f"svg/{image}",
            f"svg/{view}/{filename}",
            f"{view}/{filename}"
        ):
            path = base / relative

            if path.is_file():
                candidates.add(path.resolve())

    if not candidates:
        for path in installed.rglob(filename):
            if not path.is_file():
                continue

            if (
                module_id in path.parts
                and view in path.parts
            ):
                candidates.add(path.resolve())

    if len(candidates) != 1:
        raise RuntimeError(
            f"Cannot uniquely resolve {module_id}/{view}: "
            f"{image}; matches={list(map(str, candidates))}"
        )

    return next(iter(candidates))

plans = {}
results = []

# Resolve and validate every destination before writing anything.

for stem, module_id in configs.items():
    package = parts / f"{stem}.fzpz"
    matches = locate_definition(module_id)

    if not matches:
        directory = installed / module_id

        if directory.exists() and any(directory.iterdir()):
            print(f"UNRESOLVED EXISTING DIRECTORY: {directory}")

            for path in directory.rglob("*"):
                print(" ", path.relative_to(directory))

            raise RuntimeError(
                "Existing module directory contains no "
                "recognizable matching FZP definition."
            )

        results.append({
            "module_id": module_id,
            "status": "requires_import",
            "package": str(package)
        })

        print(f"IMPORT REQUIRED: {stem}")
        continue

    if len(matches) != 1:
        raise RuntimeError(
            f"Multiple definitions for {module_id}: "
            f"{[str(p) for p, _ in matches]}"
        )

    fzp_path, old = matches[0]

    print(f"FOUND: {module_id}")
    print(f"  Definition: {fzp_path}")

    with zipfile.ZipFile(package) as archive:
        assert archive.testzip() is None

        new = ET.fromstring(
            archive.read(f"part.{stem}.fzp")
        )

        assert new.get("moduleId") == module_id
        assert connectors(old) == connectors(new)

        targets = []

        for view in (
            "breadboard", "schematic", "pcb", "icon"
        ):
            layers = old.find(
                f"./views/{view}View/layers"
            )

            if layers is None or not layers.get("image"):
                raise RuntimeError(
                    f"Missing view: {module_id}/{view}"
                )

            target = locate_svg(
                fzp_path,
                module_id,
                view,
                layers.get("image")
            )

            data = archive.read(
                f"svg.{view}.{stem}.svg"
            )

            svg = ET.fromstring(data)

            svg_ids = {
                e.get("id")
                for e in svg.iter()
                if e.get("id")
            }

            for connector in old.findall(
                "./connectors/connector"
            ):
                for pin in connector.findall(
                    f"./views/{view}View/p"
                ):
                    for attr in ("svgId", "terminalId"):
                        required = pin.get(attr)

                        if required:
                            assert required in svg_ids, (
                                module_id, view, required
                            )

            if target in plans:
                if plans[target] != data:
                    raise RuntimeError(
                        f"Conflicting SVG destination: {target}"
                    )
            else:
                plans[target] = data

            targets.append({
                "view": view,
                "path": str(target),
                "sha256": sha(data)
            })

        results.append({
            "module_id": module_id,
            "status": "update_planned",
            "definition": str(fzp_path),
            "definition_sha256": sha(fzp_path.read_bytes()),
            "views": targets,
            "runtime_qualified": False
        })

# Back up all resolved destinations before modification.

manifest = []

for index, target in enumerate(plans):
    saved = backup / f"{index:03d}-{target.name}"

    shutil.copy2(target, saved)

    manifest.append({
        "original": str(target),
        "backup": str(saved),
        "original_sha256": sha(saved.read_bytes())
    })

(backup / "manifest.json").write_text(
    json.dumps(manifest, indent=2),
    encoding="utf-8"
)

try:
    for target, data in plans.items():
        temporary = target.with_suffix(".fcc-partial")

        temporary.write_bytes(data)
        temporary.replace(target)

        assert sha(target.read_bytes()) == sha(data)

        print(f"PASS: Updated {target.name}")

    for result in results:
        if result["status"] == "update_planned":
            definition = Path(result["definition"])

            assert sha(definition.read_bytes()) == (
                result["definition_sha256"]
            )

            result["status"] = "artwork_updated"

except Exception:
    for entry in manifest:
        shutil.copy2(
            entry["backup"],
            entry["original"]
        )

    print("ROLLBACK: Original artwork restored.")
    raise

receipt = root / "validation" / "arduino-runtime-installation.json"

receipt.write_text(
    json.dumps({
        "components": results,
        "rollback": str(backup),
        "svg_files_updated": len(plans),
        "final_release_qualified": False
    }, indent=2),
    encoding="utf-8"
)

print(f"PASS: {len(plans)} SVG files updated.")
print("PASS: Existing FZP definitions preserved.")
print("Rollback:", backup)
print("Receipt:", receipt)
