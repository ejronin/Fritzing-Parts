import hashlib
import json
import shutil
import sys
import zipfile
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path

root = Path(sys.argv[1])
appdata = Path(sys.argv[2])

parts = root / "parts"
candidates = parts / "arduino-candidates"

configs = {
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

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

stamp = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

backup = root / "rollback" / f"runtime-packages-{stamp}"
backup.mkdir(parents=True, exist_ok=False)

module_ids = {
    module_id for module_id, _ in configs.values()
}

installed = {
    module_id: [] for module_id in module_ids
}

# Search the entire Fritzing application-data tree.

for path in appdata.rglob("*"):
    if not path.is_file():
        continue

    if not path.name.lower().endswith(
        (".fzp", ".fzp.xml")
    ):
        continue

    try:
        element = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        continue

    module_id = element.get("moduleId")

    if module_id in installed:
        installed[module_id].append(str(path))

# Validate every candidate before publishing.

for filename, (module_id, count) in configs.items():
    source = candidates / filename

    with zipfile.ZipFile(source) as archive:
        assert archive.testzip() is None

        fzp_name = next(
            n for n in archive.namelist()
            if n.endswith(".fzp")
        )

        definition = ET.fromstring(
            archive.read(fzp_name)
        )

        assert definition.get("moduleId") == module_id

        assert len(
            definition.findall("./connectors/connector")
        ) == count

    print(f"PASS: Validated {filename}")

# Protect unrelated packages, including SparkFun.

protected = {
    p.name: sha(p)
    for p in parts.glob("*.fzpz")
    if p.name not in configs
}

originals = {}

for filename in configs:
    target = parts / filename

    originals[filename] = target.exists()

    if target.exists():
        shutil.copy2(target, backup / filename)

results = []

try:
    for filename, (module_id, count) in configs.items():
        source = candidates / filename
        target = parts / filename

        temporary = target.with_suffix(".partial")

        shutil.copy2(source, temporary)
        temporary.replace(target)

        assert sha(source) == sha(target)

        matches = installed[module_id]

        status = (
            "IMPORT REQUIRED"
            if not matches
            else "EXISTING DEFINITION FOUND"
        )

        results.append({
            "filename": filename,
            "module_id": module_id,
            "connectors": count,
            "sha256": sha(target),
            "installed_definitions": matches,
            "installation_status": status,
            "release_status": "runtime_test_candidate"
        })

        print(f"PASS: Published {filename}")
        print(f"  {status}")

        for match in matches:
            print(f"  {match}")

    for filename, digest in protected.items():
        assert sha(parts / filename) == digest

except Exception:
    for filename, existed in originals.items():
        target = parts / filename

        if existed:
            shutil.copy2(backup / filename, target)
        else:
            target.unlink(missing_ok=True)

    print("ROLLBACK: Original packages restored.")
    raise

receipt = root / "validation" / "arduino-runtime-publication.json"

receipt.write_text(
    json.dumps({
        "packages": results,
        "rollback": str(backup),
        "other_packages_preserved": True,
        "installed_library_modified": False,
        "final_release_qualified": False
    }, indent=2),
    encoding="utf-8"
)

print()
print("PASS: All three runtime candidates published.")
print("PASS: SparkFun and unrelated packages unchanged.")
print("Destination:", parts)
print("Rollback:", backup)
print("Receipt:", receipt)
