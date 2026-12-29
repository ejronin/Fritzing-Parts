from pathlib import Path
import hashlib
import shutil
import zipfile
import xml.etree.ElementTree as ET
import sys

root = Path(sys.argv[1])
backup = Path(sys.argv[2])
destination = Path(sys.argv[3])

packages = [
    (
        "0-fcc_arduino_uno_q_4gb.fzpz",
        "fcc_arduino_uno_q_4gb.fzpz",
        "fcc.arduino.uno_q.4gb.v1",
        "Arduino UNO Q 4GB",
        196
    ),
    (
        "3-fcc_arduino_uno_q_2gb.fzpz",
        "fcc_arduino_uno_q_2gb.fzpz",
        "fcc.arduino.uno_q.2gb.v1",
        "Arduino UNO Q 2GB",
        196
    ),
    (
        "6-fcc_arduino_ventuno_q.fzpz",
        "fcc_arduino_ventuno_q.fzpz",
        "fcc.arduino.ventuno_q.v1",
        "Arduino VENTUNO Q",
        539
    )
]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

protected = {
    p: sha(p)
    for p in (root / "parts").rglob("*.fzpz")
    if not p.name.startswith("fcc_arduino_")
}

# Validate all recovery sources before writing anything.
for source, filename, module, title, count in packages:
    path = backup / source

    assert path.is_file(), f"Missing backup: {path}"

    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None, path

        definitions = [
            n for n in archive.namelist()
            if n.endswith(".fzp")
        ]

        assert len(definitions) == 1, path

        definition = ET.fromstring(
            archive.read(definitions[0])
        )

        assert definition.get("moduleId") == module
        assert definition.findtext("title") == title

        connectors = definition.findall(
            "./connectors/connector"
        )

        assert len(connectors) == count

        print("VALID BACKUP:", title, count, "contacts")

destination.mkdir(parents=True, exist_ok=True)

# Refuse to overwrite unexpected existing packages.
for source, filename, module, title, count in packages:
    target = destination / filename

    if target.exists():
        assert sha(target) == sha(backup / source), (
            f"Unexpected existing package: {target}"
        )

# Restore validated packages.
for source, filename, module, title, count in packages:
    target = destination / filename

    if not target.exists():
        shutil.copy2(backup / source, target)

    assert sha(target) == sha(backup / source)

    print("RESTORED:", target.name)

for path, expected in protected.items():
    assert sha(path) == expected

print("PASS: All three Arduino packages restored.")
print("PASS: SparkFun packages unchanged.")
