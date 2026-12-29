from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import uuid

parser = argparse.ArgumentParser()
parser.add_argument("--root", required=True)
parser.add_argument("--installed", required=True)
parser.add_argument("--mine", required=True)
parser.add_argument("--source", required=True)
parser.add_argument("--preview", action="store_true")
parser.add_argument("--rollback", action="store_true")
args = parser.parse_args()

ROOT = Path(args.root).resolve()
INSTALLED = Path(args.installed).resolve()
MINE = Path(args.mine).resolve()
SOURCE = Path(args.source).resolve()
ROLLBACK = ROOT / "rollback"
VALIDATION = ROOT / "validation"

ROLLBACK.mkdir(parents=True, exist_ok=True)
VALIDATION.mkdir(parents=True, exist_ok=True)

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def file_sha(path):
    return sha(path.read_bytes())

def xml_bytes(node):
    ET.indent(node, space="    ")
    return ET.tostring(
        node, encoding="utf-8",
        xml_declaration=True
    )

def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(
        path.name + "." + uuid.uuid4().hex + ".tmp"
    )
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)

def safe_reference(reference):
    path = PurePosixPath(reference)

    require(
        len(path.parts) == 2
        and path.parts[0] in {
            "icon", "breadboard", "schematic", "pcb"
        }
        and re.fullmatch(
            r"[A-Za-z0-9_.-]+\.svg", path.parts[1]
        ),
        f"Unsafe SVG reference: {reference}"
    )

    return path

def connector_ids(part):
    ids = [
        c.get("id")
        for c in part.findall("connectors/connector")
    ]

    require(
        None not in ids and len(ids) == len(set(ids)),
        "Missing or duplicate connector IDs"
    )

    return set(ids)

def installed_index():
    index = {}

    for path in INSTALLED.rglob("*.fzp"):
        part = ET.parse(path).getroot()
        module = part.get("moduleId")

        require(module, f"Missing module ID: {path}")
        require(
            module not in index,
            f"Duplicate installed module: {module}"
        )

        index[module] = path

    return index

def read_package(package):
    with ZipFile(package) as archive:
        require(
            archive.testzip() is None,
            f"Corrupt package: {package}"
        )

        names = archive.namelist()

        require(
            len(names) == len(set(names)),
            f"Duplicate archive entries: {package}"
        )

        definitions = [
            n for n in names
            if n.startswith("part.") and n.endswith(".fzp")
        ]

        require(
            len(definitions) == 1,
            f"Expected one FZP: {package}"
        )

        fzp_name = definitions[0]
        filename = fzp_name.removeprefix("part.")

        require(
            re.fullmatch(r"[A-Za-z0-9_.-]+\.fzp", filename),
            f"Unsafe FZP filename: {filename}"
        )

        part = ET.fromstring(archive.read(fzp_name))
        module = part.get("moduleId")

        require(
            module and re.fullmatch(
                r"fcc\.[A-Za-z0-9_.-]+", module
            ),
            f"Invalid FCC module ID: {module}"
        )

        connector_ids(part)

        artwork = {}
        svg_ids = {}

        for view in (
            "icon", "breadboard", "schematic", "pcb"
        ):
            layers = part.find(f"views/{view}View/layers")

            require(
                layers is not None,
                f"{module}: missing {view} view"
            )

            reference = safe_reference(layers.get("image", ""))

            require(
                reference.parts[0] == view,
                f"{module}: incorrect SVG view directory"
            )

            entry = f"svg.{view}.{reference.name}"

            require(
                entry in names,
                f"{module}: missing {entry}"
            )

            data = archive.read(entry)
            svg = ET.fromstring(data)

            require(
                svg.tag.split("}")[-1] == "svg",
                f"{module}: invalid SVG"
            )

            ids = [
                n.get("id") for n in svg.iter()
                if n.get("id")
            ]

            require(
                len(ids) == len(set(ids)),
                f"{module}: duplicate SVG IDs in {view}"
            )

            svg_ids[view] = set(ids)
            artwork[view] = (reference, data)

        for connector in part.findall("connectors/connector"):
            for view in ("breadboard", "schematic", "pcb"):
                pins = connector.findall(
                    f"views/{view}View/p"
                )

                for pin in pins:
                    for attribute in ("svgId", "terminalId"):
                        value = pin.get(attribute)

                        if value:
                            require(
                                value in svg_ids[view],
                                f"{module}: unresolved "
                                f"{view} {attribute}={value}"
                            )

        return {
            "module": module,
            "filename": filename,
            "part": part,
            "artwork": artwork,
            "package": package,
            "package_sha256": file_sha(package)
        }

def snapshot(path, backup, index):
    exists = path.is_file()
    stored = None

    if exists:
        stored = backup / "files" / f"{index:05d}.bak"
        stored.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, stored)

    return {
        "path": str(path),
        "existed": exists,
        "backup": str(stored) if stored else None,
        "original_sha256": file_sha(path) if exists else None
    }

def restore(records):
    for record in reversed(records):
        path = Path(record["path"]).resolve()

        require(
            path == MINE or path.is_relative_to(INSTALLED),
            f"Rollback path outside approved locations: {path}"
        )

        if record["existed"]:
            data = Path(record["backup"]).read_bytes()

            require(
                sha(data) == record["original_sha256"],
                f"Backup integrity failure: {path}"
            )

            atomic_write(path, data)

        else:
            path.unlink(missing_ok=True)

def rollback_latest():
    journals = sorted(
        ROLLBACK.glob("fritzing-publish-*/journal.json"),
        reverse=True
    )

    for journal in journals:
        state = json.loads(journal.read_text(encoding="utf-8"))

        if state["status"] != "COMMITTED":
            continue

        # Refuse to overwrite changes made after publication.
        for record in state["files"]:
            path = Path(record["path"])

            require(
                path.is_file()
                and file_sha(path) == record["published_sha256"],
                f"File changed after publication: {path}"
            )

        restore(state["files"])
        state["status"] = "ROLLED_BACK"

        atomic_write(
            journal,
            json.dumps(state, indent=2).encode("utf-8")
        )

        print(f"PASS: Restored {journal.parent}")
        return

    raise RuntimeError("No committed publication to roll back")

require(INSTALLED.is_dir(), "Installed parts directory missing")
require(MINE.is_file(), "Mine bin missing")

if args.rollback:
    rollback_latest()
    sys.exit(0)

require(SOURCE.is_dir(), f"Source directory missing: {SOURCE}")

packages = sorted(SOURCE.glob("*.fzpz"))
require(packages, "No candidate packages found")

existing = installed_index()
mine = ET.parse(MINE).getroot()
instances = mine.find("instances")

require(instances is not None, "Mine bin has no instances")

mine_ids = [
    node.get("moduleIdRef")
    for node in instances.findall("instance")
]

require(
    len(mine_ids) == len(set(mine_ids)),
    "Mine bin already contains duplicate module IDs"
)

original_mine_ids = set(mine_ids)
seen = set()
writes = {}
results = []

for package in packages:
    candidate = read_package(package)
    module = candidate["module"]
    part = candidate["part"]

    require(
        module not in seen,
        f"Duplicate candidate module: {module}"
    )

    seen.add(module)

    if module in existing:
        fzp_path = existing[module]
        old_part = ET.parse(fzp_path).getroot()

        require(
            connector_ids(old_part) == connector_ids(part),
            f"Incompatible connector ID change: {module}"
        )

        operation = "UPDATE"

        # Preserve the existing installed artwork filenames.
        for view, (_, data) in candidate["artwork"].items():
            old_layers = old_part.find(
                f"views/{view}View/layers"
            )

            require(
                old_layers is not None,
                f"Existing view missing: {module}/{view}"
            )

            reference = safe_reference(
                old_layers.get("image", "")
            )

            part.find(
                f"views/{view}View/layers"
            ).set("image", str(reference))

            destination = fzp_path.parent.joinpath(
                *reference.parts
            )

            writes[destination] = data

    else:
        directory = INSTALLED / module
        fzp_path = directory / candidate["filename"]
        operation = "INSTALL"

        for reference, data in candidate["artwork"].values():
            destination = directory.joinpath(*reference.parts)
            writes[destination] = data

    writes[fzp_path] = xml_bytes(part)

    if module not in mine_ids:
        instance = ET.SubElement(instances, "instance", {
            "moduleIdRef": module,
            "path": fzp_path.as_posix()
        })

        views = ET.SubElement(instance, "views")
        icon = ET.SubElement(views, "iconView", {
            "layer": "icon"
        })

        ET.SubElement(icon, "geometry", {
            "x": "-1", "y": "-1", "z": "0"
        })

        mine_ids.append(module)

    results.append({
        "moduleId": module,
        "title": part.findtext("title"),
        "operation": operation,
        "installed_fzp": str(fzp_path),
        "package": str(package),
        "package_sha256": candidate["package_sha256"],
        "connectors": len(connector_ids(part))
    })

    print(f"{operation}: {part.findtext('title')}")

require(
    original_mine_ids.issubset(set(mine_ids)),
    "Existing Mine entries would be lost"
)

if set(mine_ids) != original_mine_ids:
    writes[MINE] = xml_bytes(mine)

for path in writes:
    require(
        path.resolve() == MINE
        or path.resolve().is_relative_to(INSTALLED),
        f"Invalid destination: {path}"
    )

# Skip unchanged files for efficient repeat publication.
writes = {
    path: data for path, data in writes.items()
    if not path.is_file() or file_sha(path) != sha(data)
}

print(f"\nValidated packages: {len(results)}")
print(f"Files requiring changes: {len(writes)}")

if args.preview:
    print("PASS: Preview complete. No installed files modified.")
    sys.exit(0)

if not writes:
    print("PASS: Library already current.")
    sys.exit(0)

stamp = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

backup = ROLLBACK / f"fritzing-publish-{stamp}"
backup.mkdir(parents=True, exist_ok=False)

journal = backup / "journal.json"
records = []

for index, (path, data) in enumerate(writes.items()):
    record = snapshot(path, backup, index)
    record["published_sha256"] = sha(data)
    records.append(record)

state = {
    "status": "PREPARED",
    "files": records,
    "components": results
}

def save_journal():
    atomic_write(
        journal,
        json.dumps(state, indent=2).encode("utf-8")
    )

save_journal()

try:
    for path, data in writes.items():
        atomic_write(path, data)

    for record in records:
        require(
            file_sha(Path(record["path"]))
            == record["published_sha256"],
            f"Publication hash mismatch: {record['path']}"
        )

    final_index = installed_index()

    for result in results:
        require(
            result["moduleId"] in final_index,
            f"Missing installed module: {result['moduleId']}"
        )

    final_mine = ET.parse(MINE).getroot()

    final_ids = [
        node.get("moduleIdRef")
        for node in final_mine.findall("instances/instance")
    ]

    require(
        len(final_ids) == len(set(final_ids)),
        "Duplicate Mine entries after publication"
    )

    require(
        original_mine_ids.union(seen).issubset(set(final_ids)),
        "Missing Mine entries after publication"
    )

    state["status"] = "COMMITTED"
    save_journal()

except BaseException:
    restore(records)
    state["status"] = "ROLLED_BACK"
    save_journal()
    raise

receipt = {
    "status": "PASS",
    "backup": str(backup),
    "components": results,
    "changed_files": len(writes),
    "mine_entries": len(final_ids),
    "runtime_validation": "PENDING"
}

atomic_write(
    VALIDATION / "fritzing-publication.json",
    json.dumps(receipt, indent=2).encode("utf-8")
)

print("\nPASS: Publication committed.")
print(f"Components published: {len(results)}")
print(f"Mine entries: {len(final_ids)}")
print(f"Rollback: {backup}")
print("Runtime validation remains pending.")
