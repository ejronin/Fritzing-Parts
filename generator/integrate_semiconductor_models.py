from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib
import io
import json
import re
import sys
import tempfile

def normalize(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_registry(root):
    path = root / "definitions/extracted/qualified-semiconductor-models.json"
    registry = json.loads(path.read_text(encoding="utf-8-sig"))

    for model in registry["models"]:
        source = root / model["source"]

        if sha(source.read_bytes()) != model["source_sha256"]:
            raise RuntimeError(f"Source hash mismatch: {source}")

        if model["status"] != "PASS_FORWARD_DC":
            raise RuntimeError(f"Unqualified model: {model['part']}")

    return registry

def identify(module, registry):
    key = normalize(module)

    matches = []

    for model in registry["models"]:
        part = model["part"]

        if part.lower() == "1n5400-series":
            match = "onsemi" in key and "1n5408g" in key
        else:
            match = "kingbright" in key and normalize(part) in key

        if match:
            matches.append(model)

    if len(matches) > 1:
        raise RuntimeError(f"Ambiguous model: {module}")

    return matches[0] if matches else None

def set_property(part, name, value):
    properties = part.find("properties")

    if properties is None:
        properties = ET.SubElement(part, "properties")

    matches = [
        p for p in properties.findall("property")
        if p.get("name", "").casefold() == name.casefold()
    ]

    if len(matches) > 1:
        raise RuntimeError(f"Duplicate property: {name}")

    node = matches[0] if matches else ET.SubElement(
        properties, "property", {"name": name}
    )

    node.text = str(value)

def connector_contract(part):
    return ET.tostring(part.find("connectors"))

def prepare_package(original, registry):
    with ZipFile(io.BytesIO(original)) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Package CRC failure")

        names = archive.namelist()

        if len(names) != len(set(names)):
            raise RuntimeError("Duplicate archive entries")

        members = {name: archive.read(name) for name in names}

    fzp_names = [n for n in members if n.endswith(".fzp")]

    if len(fzp_names) != 1:
        raise RuntimeError("Invalid FZP count")

    fzp = fzp_names[0]
    part = ET.fromstring(members[fzp])
    module = part.get("moduleId", "")

    model = identify(module, registry)

    if model is None:
        return None

    connectors = part.findall("./connectors/connector")

    if len(connectors) != 2:
        raise RuntimeError(f"Invalid diode connector count: {module}")

    polarity = {}

    for connector in connectors:
        name = normalize(connector.get("name", ""))

        if name in {"anode", "a"}:
            role = "anode"
        elif name in {"cathode", "k"}:
            role = "cathode"
        else:
            raise RuntimeError(
                f"Unrecognized diode polarity: {module}: {name}"
            )

        if role in polarity:
            raise RuntimeError(f"Duplicate polarity: {module}")

        polarity[role] = connector.get("id")

    if set(polarity) != {"anode", "cathode"}:
        raise RuntimeError(f"Incomplete polarity: {module}")

    statement = model["spice_model"]

    match = re.fullmatch(
        r"\.model\s+([A-Za-z0-9_]+)\s+D\s*\(.+\)",
        statement.strip(),
        flags=re.I
    )

    if not match:
        raise RuntimeError(f"Invalid model statement: {module}")

    model_name = match.group(1)

    line = (
        "D{instanceTitle} "
        + "{net " + polarity["anode"] + "} "
        + "{net " + polarity["cathode"] + "} "
        + model_name
    )

    contract = connector_contract(part)

    existing = part.findall("spice")

    if existing:
        if (
            len(existing) != 1
            or existing[0].findtext("line") != line
            or existing[0].findtext("model") != statement
        ):
            raise RuntimeError(
                f"Refusing to overwrite different SPICE model: {module}"
            )
    else:
        spice = ET.SubElement(part, "spice")
        ET.SubElement(spice, "line").text = line
        ET.SubElement(spice, "model").text = statement

    low, high = model["fit_current_range_A"]

    properties = {
        "simulation": "Forward DC diode model",
        "SPICE model": model_name,
        "SPICE qualification": "ngspice PASS; forward DC at 25 C",
        "SPICE parameter basis": "Manufacturer datasheet curve fit",
        "SPICE source": Path(model["source"]).name,
        "SPICE source SHA256": model["source_sha256"],
        "SPICE qualified current range": f"{low:.8g} to {high:.8g} A",
        "SPICE temperature": "25 C",
        "SPICE limitations": (
            "Reverse behavior, capacitance, recovery, "
            "temperature dependence and self-heating unqualified"
        ),
        "SPICE runtime qualification": "Fritzing runtime pending"
    }

    for name, value in properties.items():
        set_property(part, name, value)

    if connector_contract(part) != contract:
        raise RuntimeError(f"Connector contract changed: {module}")

    members[fzp] = ET.tostring(
        part, encoding="utf-8", xml_declaration=True
    )

    buffer = io.BytesIO()

    with ZipFile(buffer, "w") as archive:
        for name, data in sorted(members.items()):
            info = ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, data)

    updated = buffer.getvalue()

    with ZipFile(io.BytesIO(updated)) as archive:
        if archive.testzip() is not None:
            raise RuntimeError(f"Generated CRC failure: {module}")

        check = ET.fromstring(archive.read(fzp))

        assert check.get("moduleId") == module
        assert connector_contract(check) == contract
        assert check.findtext("./spice/line") == line
        assert check.findtext("./spice/model") == statement

        with ZipFile(io.BytesIO(original)) as previous:
            for name in names:
                if name != fzp:
                    assert archive.read(name) == previous.read(name)

    return updated, {
        "module_id": module,
        "part": model["part"],
        "polarity": polarity,
        "spice_line": line,
        "spice_model": statement,
        "artwork_preserved": True,
        "connector_contract_preserved": True,
        "sha256": sha(updated)
    }

def main(root):
    registry = load_registry(root)

    plans = []
    coverage = set()

    for directory in (
        root / "parts",
        root / "canonical-library"
    ):
        for path in sorted(directory.rglob("*.fzpz")):
            original = path.read_bytes()
            result = prepare_package(original, registry)

            if result is None:
                continue

            updated, receipt = result

            receipt["package"] = path.relative_to(root).as_posix()
            receipt["status"] = (
                "UNCHANGED" if original == updated else "UPDATED"
            )

            if directory.name == "canonical-library":
                coverage.add(receipt["part"])

            plans.append((path, original, updated, receipt))

    expected = {m["part"] for m in registry["models"]}

    if coverage != expected:
        raise RuntimeError(
            f"Canonical model coverage incomplete: {expected - coverage}"
        )

    backup = Path(tempfile.mkdtemp(prefix="SG-semiconductor-integration-"))
    written = []

    try:
        for path, original, updated, receipt in plans:
            if original == updated:
                continue

            saved = backup / path.relative_to(root)
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(original)

            temporary = path.with_suffix(".integration.tmp")
            temporary.write_bytes(updated)
            temporary.replace(path)

            written.append((path, original))

        report = {
            "qualified_models": len(coverage),
            "packages_processed": len(plans),
            "packages_updated": len(written),
            "scope": registry["scope"],
            "runtime_qualification": "PENDING",
            "exceptions": registry["exceptions"],
            "results": [p[3] for p in plans]
        }

        evidence = root / "validation/semiconductor-package-integration.json"
        evidence.write_text(
            json.dumps(report, indent=2),
            encoding="utf-8"
        )

    except Exception:
        for path, original in reversed(written):
            path.write_bytes(original)
        raise

    for _, _, _, receipt in plans:
        print(
            f"PASS: {receipt['part']} | "
            f"{receipt['status']} | {receipt['package']}"
        )

    print("\nQualified models integrated:", len(coverage))
    print("Packages processed:", len(plans))
    print("Packages updated:", len(written))
    print("PASS: Artwork preserved")
    print("PASS: Connector identities preserved")
    print("PASS: Source hashes verified")
    print("PASS: Diode polarity verified")
    print("Backup:", backup)

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())