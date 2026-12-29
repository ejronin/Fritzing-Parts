import collections
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

root = Path(sys.argv[1])
kicad = Path(sys.argv[2])
fritzing = Path(sys.argv[3])

validation = root / "validation"
schemas = root / "schemas"

def write_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

def sha(path):
    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1048576), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()

def run(args, timeout=300):
    result = subprocess.run(
        [str(item) for item in args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout
    )

    return {
        "command": [str(item) for item in args],
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr
    }

print("=== FRITZING NATIVE SCHEMA INVENTORY ===")

elements = collections.Counter()
attributes = collections.defaultdict(
    collections.Counter
)
properties = collections.Counter()
examples = collections.defaultdict(list)
connector_types = collections.Counter()
layers = collections.Counter()
spice_elements = collections.Counter()

errors = []
parts = 0
spice_parts = 0

def walk(element, parent="", source=""):
    path = f"{parent}/{element.tag}"
    elements[path] += 1

    for name in element.attrib:
        attributes[path][name] += 1

    if len(examples[path]) < 3:
        examples[path].append(source)

    for child in element:
        walk(child, path, source)

for path in sorted(fritzing.rglob("*.fzp")):
    try:
        doc = ET.parse(path).getroot()

        if doc.tag != "module":
            continue

        parts += 1

        walk(
            doc,
            source=str(path.relative_to(fritzing))
        )

        for prop in doc.findall(
            "./properties/property"
        ):
            properties[
                prop.get("name", "")
            ] += 1

        for connector in doc.findall(
            "./connectors/connector"
        ):
            connector_types[
                connector.get("type", "")
            ] += 1

        for layer in doc.findall(".//layer"):
            layers[layer.get("layerId", "")] += 1

        spice = doc.find("spice")

        if spice is not None:
            spice_parts += 1

            for child in spice.iter():
                spice_elements[child.tag] += 1

    except Exception as exc:
        errors.append({
            "file": str(path),
            "error": str(exc)
        })

schema_report = {
    "parts_scanned": parts,
    "spice_parts": spice_parts,
    "parse_errors": errors,
    "elements": dict(elements),
    "attributes": {
        key: dict(value)
        for key, value in attributes.items()
    },
    "property_names": dict(properties),
    "connector_types": dict(connector_types),
    "layer_ids": dict(layers),
    "spice_elements": dict(spice_elements),
    "examples": dict(examples)
}

write_json(
    schemas / "fritzing-1.0.8-observed-schema.json",
    schema_report
)

print(f"Native components: {parts}")
print(f"SPICE components: {spice_parts}")
print(f"Distinct XML paths: {len(elements)}")
print(f"Distinct property names: {len(properties)}")
print(f"Parse errors: {len(errors)}")

print("\n--- Native top-level fields ---")

for path, count in sorted(elements.items()):
    if path.count("/") == 2:
        print(f"{path}: {count}")

print("\n--- Common inspector properties ---")

for name, count in properties.most_common(30):
    print(f"{name}: {count}")

print("\n--- Connector types ---")
print(json.dumps(connector_types, indent=2))

print("\n--- SPICE elements ---")
print(json.dumps(spice_elements, indent=2))

print("\n=== KICAD CAPABILITY INVENTORY ===")

capabilities = {}

for name, args in {
    "version": ["version"],
    "pcb": ["pcb", "--help"],
    "pcb_import": ["pcb", "import", "--help"],
    "pcb_export": ["pcb", "export", "--help"],
    "sch": ["sch", "--help"],
    "sch_import": ["sch", "import", "--help"],
    "sch_export": ["sch", "export", "--help"]
}.items():
    result = run([kicad, *args], timeout=60)
    capabilities[name] = result

    print(
        f"{name}: "
        f"exit {result['returncode']}"
    )

write_json(
    validation / "kicad-capabilities.json",
    capabilities
)

def identify(path):
    with path.open("rb") as stream:
        head = stream.read(4096)

    if head.startswith(
        bytes.fromhex("D0CF11E0A1B11AE1")
    ):
        return "OLE compound binary"

    if b"<eagle" in head.lower():
        return "Eagle XML"

    if b"(kicad_pcb" in head:
        return "KiCad PCB"

    if b"ISO-10303-21" in head:
        return "STEP"

    if head.startswith(b"PK"):
        return "ZIP"

    if b"Allegro" in head:
        return "Cadence Allegro candidate"

    return "Unidentified binary or text"

print("\n=== MANUFACTURER CAD CHARACTERIZATION ===")

records = []

for board in ("UNO-Q", "VENTUNO-Q"):
    source = (
        root / "sources" / "Arduino" /
        board / "native"
    )

    converted = (
        root / "sources" / "Arduino" /
        board / "converted"
    )

    converted.mkdir(parents=True, exist_ok=True)

    candidates = [
        path for path in source.rglob("*")
        if path.is_file()
        and not path.name.startswith("._")
        and "__MACOSX" not in path.parts
        and path.suffix.lower() in {
            ".brd", ".pcbdoc", ".schdoc",
            ".prjpcb", ".step", ".stp"
        }
    ]

    formats = collections.Counter()
    files = []
    conversions = []

    print(f"\n--- {board} ---")

    for path in sorted(candidates):
        kind = identify(path)
        formats[path.suffix.lower()] += 1

        with path.open("rb") as stream:
            signature = stream.read(64).hex()

        item = {
            "file": str(path.relative_to(root)),
            "bytes": path.stat().st_size,
            "sha256": sha(path),
            "format": kind,
            "header_hex": signature
        }

        files.append(item)

        if path.suffix.lower() not in {
            ".brd", ".pcbdoc"
        }:
            continue

        print(f"PCB: {path.name}")
        print(f"Format: {kind}")
        print(f"Size: {item['bytes']:,} bytes")
        print(f"Header: {signature}")

        if capabilities["pcb_import"]["returncode"] != 0:
            conversions.append({
                "source": str(path),
                "status": "CLI import unavailable"
            })

            print("Conversion: CLI import unavailable")
            continue

        help_text = (
            capabilities["pcb_import"]["stdout"]
            + capabilities["pcb_import"]["stderr"]
        )

        if "--output" not in help_text:
            conversions.append({
                "source": str(path),
                "status": "CLI syntax requires review"
            })

            continue

        target = converted / f"{board}.kicad_pcb"

        if target.exists():
            print("Conversion: existing output retained")

            conversions.append({
                "source": str(path),
                "target": str(target),
                "status": "existing_unqualified"
            })

            continue

        try:
            result = run([
                kicad, "pcb", "import",
                "--output", target, path
            ], timeout=600)

            valid = False

            if target.is_file():
                with target.open("rb") as stream:
                    valid = (
                        b"(kicad_pcb" in
                        stream.read(1024)
                    )

            result["source"] = str(path)
            result["target"] = str(target)

            result["status"] = (
                "converted_unqualified"
                if result["returncode"] == 0 and valid
                else "conversion_failed"
            )

            conversions.append(result)

            print(
                f"Conversion: {result['status']}"
            )

            if result["stderr"]:
                print(result["stderr"][-2000:])

        except Exception as exc:
            conversions.append({
                "source": str(path),
                "status": "conversion_failed",
                "error": str(exc)
            })

    print("Engineering files:")
    print(json.dumps(formats, indent=2))

    records.append({
        "board": board,
        "files": files,
        "format_counts": dict(formats),
        "conversions": conversions
    })

write_json(
    validation / "native-cad-characterization.json",
    records
)

print("\n=== ELECTRICAL DOCUMENT INDEX ===")

keywords = [
    "QWIIC", "JANALOG", "JDIGITAL",
    "JCTL", "JMEDIA", "JMISC",
    "JHAT", "JOMEGA", "PULL-UP",
    "PULLUP", "VDD", "VCC",
    "REGULATOR", "LEVEL SHIFT",
    "ABSOLUTE MAXIMUM", "POWER",
    "USB", "GPIO", "I2C", "CAN"
]

document_index = []

for board in ("UNO-Q", "VENTUNO-Q"):
    directory = (
        root / "sources" / "Arduino" /
        board / "extracted"
    )

    for path in sorted(
        directory.rglob("page-*.txt")
    ):
        content = path.read_text(
            encoding="utf-8"
        ).upper()

        matches = [
            keyword for keyword in keywords
            if keyword in content
        ]

        if matches:
            document_index.append({
                "board": board,
                "file": str(path.relative_to(root)),
                "keywords": matches
            })

write_json(
    validation / "electrical-document-index.json",
    document_index
)

print(f"Indexed document pages: {len(document_index)}")

print("\n=== CHARACTERIZATION COMPLETE ===")
print("No existing Fritzing components modified.")
print("No new Fritzing components installed.")
print("No additional dependencies installed.")
print("No Git commits made.")
