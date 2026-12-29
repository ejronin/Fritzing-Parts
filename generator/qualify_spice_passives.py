import sys
import pathlib
import zipfile
import hashlib
import json
import io
import os
import shutil
import datetime
import xml.etree.ElementTree as ET

MODELS = {
    "fcc.yageo.rc0603fr_071k5l_functional.v1":
        ("R", "1500", "resistance", "1500 ohm"),
    "fcc.yageo.rc0603fr_071kl_functional.v1":
        ("R", "1000", "resistance", "1000 ohm"),
    "fcc.yageo.rc0603fr_07330rl_functional.v1":
        ("R", "330", "resistance", "330 ohm"),
    "fcc.yageo.cfr_25jb_52_330r_functional.v1":
        ("R", "330", "resistance", "330 ohm"),
    "fcc.yageo.cfr_25jb_52_1k_functional.v1":
        ("R", "1000", "resistance", "1000 ohm"),
    "fcc.panasonic.eeu_fr1a102_functional.v1":
        ("C", "0.001", "capacitance", "1000 uF")
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def property_set(root, name, value):
    props = root.find("properties")

    if props is None:
        props = ET.SubElement(root, "properties")

    matches = [
        p for p in props.findall("property")
        if p.get("name", "").casefold() == name.casefold()
    ]

    if len(matches) > 1:
        raise RuntimeError(f"Duplicate property: {name}")

    if matches:
        matches[0].text = value
    else:
        ET.SubElement(
            props, "property", {"name": name}
        ).text = value

def property_get(root, name):
    for p in root.findall("./properties/property"):
        if p.get("name", "").casefold() == name.casefold():
            return p.text or ""

    return None

def contract(root):
    return [
        ET.tostring(c, encoding="unicode")
        for c in root.findall("./connectors/connector")
    ]

def atomic_write(path, data):
    temporary = path.with_name(path.name + ".tmp")

    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def prepare_passives(ROOT, CANONICAL):
    if not CANONICAL.is_dir():
        raise RuntimeError("Canonical library not found.")

    plans = {}
    receipts = []

    # Preflight every target before modifying any package.

    for path in sorted(CANONICAL.rglob("*.fzpz")):
        original = path.read_bytes()

        with zipfile.ZipFile(io.BytesIO(original)) as z:
            if z.testzip() is not None:
                raise RuntimeError(f"Invalid ZIP: {path}")

            names = z.namelist()

            if len(names) != len(set(names)):
                raise RuntimeError(f"Duplicate ZIP entries: {path}")

            parts = [
                name for name in names
                if name.endswith(".fzp")
            ]

            if len(parts) != 1:
                raise RuntimeError(f"Invalid FZP count: {path}")

            fzp_name = parts[0]
            root = ET.fromstring(z.read(fzp_name))
            module = root.get("moduleId")

            if module not in MODELS:
                continue

            if module in plans:
                raise RuntimeError(f"Duplicate module: {module}")

            entries = {
                name: z.read(name)
                for name in names
            }

        kind, value, prop, expected = MODELS[module]

        if property_get(root, prop) != expected:
            raise RuntimeError(
                f"Unexpected nominal value: {module}"
            )

        connectors = root.findall("./connectors/connector")

        if [c.get("id") for c in connectors] != [
            "connector0", "connector1"
        ]:
            raise RuntimeError(
                f"Unexpected connector contract: {module}"
            )

        expected_names = (
            ["Terminal 1", "Terminal 2"]
            if kind == "R"
            else ["Positive", "Negative"]
        )

        if [c.get("name") for c in connectors] != expected_names:
            raise RuntimeError(
                f"Unexpected connector mapping: {module}"
            )

        old_contract = contract(root)

        # Fixed SI values avoid unit-parser ambiguity.
        # These packages represent exact nominal part numbers.

        line = (
            kind
            + "{instanceTitle} "
            + "{net connector0} "
            + "{net connector1} "
            + value
        )

        if kind == "C":
            line += " IC=0"

        existing = root.findall("./spice")

        if existing:
            if (
                len(existing) != 1
                or existing[0].findtext("line") != line
                or len(existing[0]) != 1
            ):
                raise RuntimeError(
                    f"Existing different SPICE model: {module}"
                )

            receipts.append({
                "moduleId": module,
                "status": "UNCHANGED",
                "package": str(path.relative_to(ROOT)),
                "sha256": sha(original),
                "spice_line": line
            })

            plans[module] = None
            continue

        spice = ET.SubElement(root, "spice")
        ET.SubElement(spice, "line").text = line

        property_set(
            root, "simulation",
            "Nominal analytical model"
        )

        property_set(
            root, "SPICE model",
            "Original analytical primitive"
        )

        property_set(
            root, "SPICE qualification",
            "Structural validation; simulator runtime pending"
        )

        property_set(
            root, "SPICE parameter basis",
            "Existing BOM nominal value; manufacturer review pending"
        )

        limitations = (
            "Nominal resistance only; excludes tolerance, "
            "temperature coefficient, parasitics and failure"
            if kind == "R"
            else
            "Ideal capacitance only; excludes ESR, ESL, "
            "leakage, tolerance, reverse polarity damage "
            "and voltage-dependent failure"
        )

        property_set(root, "SPICE limitations", limitations)

        if contract(root) != old_contract:
            raise RuntimeError(
                f"Connector contract changed: {module}"
            )

        if root.get("moduleId") != module:
            raise RuntimeError("Module identity changed.")

        entries[fzp_name] = ET.tostring(
            root,
            encoding="utf-8",
            xml_declaration=True
        )

        buffer = io.BytesIO()

        with zipfile.ZipFile(buffer, "w") as z:
            for name, data in entries.items():
                info = zipfile.ZipInfo(
                    name, (2026, 12, 29, 0, 0, 0)
                )

                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)

        updated = buffer.getvalue()

        with zipfile.ZipFile(io.BytesIO(updated)) as z:
            if z.testzip() is not None:
                raise RuntimeError("Generated package failed CRC.")

            check = ET.fromstring(z.read(fzp_name))

            if check.findtext("./spice/line") != line:
                raise RuntimeError("SPICE verification failed.")

            if contract(check) != old_contract:
                raise RuntimeError("Connector verification failed.")

            with zipfile.ZipFile(io.BytesIO(original)) as old:
                for name in names:
                    if name != fzp_name:
                        if z.read(name) != old.read(name):
                            raise RuntimeError(
                                f"Artwork changed: {name}"
                            )

        plans[module] = {
            "path": path,
            "original": original,
            "updated": updated
        }

        receipts.append({
            "moduleId": module,
            "status": "UPDATED",
            "package": str(path.relative_to(ROOT)),
            "old_sha256": sha(original),
            "sha256": sha(updated),
            "spice_line": line,
            "limitations": limitations,
            "runtime_validation": "PENDING"
        })

    missing = set(MODELS) - set(plans)

    if missing:
        raise RuntimeError(
            "Missing modules: " + ", ".join(sorted(missing))
        )

    return plans, receipts

def main():
    ROOT = pathlib.Path(sys.argv[1])
    CANONICAL = ROOT / "canonical-library" / "parts"
    VALIDATION = ROOT / "validation"

    STAMP = datetime.datetime.now(
        datetime.timezone.utc
    ).strftime("%Y%m%dT%H%M%S%fZ")

    BACKUP = ROOT / "rollback" / f"spice-passives-{STAMP}"

    plans, receipts = prepare_passives(ROOT, CANONICAL)

    changes = [
        p for p in plans.values()
        if p is not None
    ]

    VALIDATION.mkdir(parents=True, exist_ok=True)
    BACKUP.mkdir(parents=True, exist_ok=True)

    # Save all rollback copies before publication.

    for plan in changes:
        relative = plan["path"].relative_to(ROOT)
        destination = BACKUP / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(plan["original"])

        if sha(destination.read_bytes()) != sha(plan["original"]):
            raise RuntimeError("Backup verification failed.")

    applied = []

    try:
        for plan in changes:
            path = plan["path"]

            if path.read_bytes() != plan["original"]:
                raise RuntimeError(
                    f"Concurrent package modification: {path}"
                )

            atomic_write(path, plan["updated"])
            applied.append(plan)

            if path.read_bytes() != plan["updated"]:
                raise RuntimeError(
                    f"Publication verification failed: {path}"
                )

        report = {
            "batch": "SPICE-01",
            "status": "PASS",
            "model_count": len(MODELS),
            "updated": len(changes),
            "unchanged": len(MODELS) - len(changes),
            "model_type": "Nominal analytical primitives",
            "manufacturer_qualification": "PENDING",
            "runtime_validation": "PENDING",
            "installed_library_modified": False,
            "original_candidate_packages_modified": False,
            "catalog_reconciliation": "PENDING",
            "generator_integration": "PENDING",
            "backup": str(BACKUP),
            "components": receipts
        }

        report_path = (
            VALIDATION / "spice-passives-qualification.json"
        )

        atomic_write(
            report_path,
            json.dumps(report, indent=2).encode("utf-8")
        )

    except Exception:
        for plan in reversed(applied):
            atomic_write(plan["path"], plan["original"])

        raise

    print(json.dumps(report, indent=2))
    print("PASS: Six nominal SPICE models processed.")
    print("Installed Fritzing library remains unchanged.")


if __name__ == "__main__":
    main()
