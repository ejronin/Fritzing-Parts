from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET
import sys

root = Path(sys.argv[1])

old = "fcc_arduino_uno_q_4gb"
new = "fcc_arduino_uno_q_4gb"

stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
backup = root / "rollback" / ("arduino-naming-" + stamp)
backup.mkdir(parents=True)

pattern = re.compile(
    r"fcc_arduino_uno_q_4gb(?![A-Za-z0-9_])"
)

titles = {
    "fcc.arduino.uno_q.4gb.v1": "Arduino UNO Q 4GB",
    "fcc.arduino.uno_q.2gb.v1": "Arduino UNO Q 2GB",
    "fcc.arduino.ventuno_q.v1": "Arduino VENTUNO Q",
}

changes = []
created = []

def save_backup(path):
    target = backup / path.relative_to(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
    changes.append((path, target))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def replace_stem(text):
    return pattern.sub(new, text)

sources = [
    root / "Repair-FCC-Arduino.ps1",
    *sorted((root / "generator").glob("*.py"))
]

protected = {
    p: digest(p)
    for p in (root / "parts").rglob("*.fzpz")
    if not p.name.startswith("fcc_arduino_")
}

try:
    for path in sources:
        original = path.read_text(encoding="utf-8-sig")
        updated = replace_stem(original)

        if path.name in (
            "Repair-FCC-Arduino.ps1",
            "repair_arduino_v3.py"
        ):
            anchor = "        bb,icon,body=artwork("

            insertion = (
                "        settext(f,'title',"
                "'Arduino UNO Q '+ram.replace(' ','') "
                "if b=='uno-q' else 'Arduino VENTUNO Q')\n"
            )

            if insertion not in updated:
                assert updated.count(anchor) == 1, path
                updated = updated.replace(
                    anchor, insertion + anchor, 1
                )

        if original != updated:
            save_backup(path)
            path.write_text(updated, encoding="utf-8")
            print("UPDATED SOURCE:", path.name)

    for path in sorted((root / "parts").rglob("*.fzpz")):
        if not path.name.startswith("fcc_arduino_"):
            continue

        destination = path.with_name(
            replace_stem(path.name)
        )

        if destination != path and destination.exists():
            raise RuntimeError(
                f"Destination already exists: {destination}"
            )

        temporary = path.with_suffix(".fzpz.naming-tmp")

        with zipfile.ZipFile(path) as src:
            members = src.namelist()

            definitions = [
                name for name in members
                if name.endswith(".fzp")
            ]

            assert len(definitions) == 1, path

            definition = ET.fromstring(
                src.read(definitions[0])
            )

            module = definition.get("moduleId")
            assert module in titles, module

            connector_ids = [
                c.get("id")
                for c in definition.findall(
                    "./connectors/connector"
                )
            ]

            title = definition.find("title")
            assert title is not None
            title.text = titles[module]

            with zipfile.ZipFile(
                temporary,
                "w",
                zipfile.ZIP_DEFLATED,
                compresslevel=9
            ) as dst:
                for name in members:
                    data = src.read(name)

                    if name == definitions[0]:
                        data = ET.tostring(
                            definition,
                            encoding="utf-8",
                            xml_declaration=True
                        )

                    if name.endswith((".fzp", ".svg")):
                        data = replace_stem(
                            data.decode("utf-8")
                        ).encode("utf-8")

                    dst.writestr(
                        replace_stem(name), data
                    )

        with zipfile.ZipFile(temporary) as check:
            assert check.testzip() is None

            fzp = next(
                n for n in check.namelist()
                if n.endswith(".fzp")
            )

            verified = ET.fromstring(check.read(fzp))

            assert verified.get("moduleId") == module
            assert verified.findtext("title") == titles[module]

            assert [
                c.get("id")
                for c in verified.findall(
                    "./connectors/connector"
                )
            ] == connector_ids

        save_backup(path)

        if destination != path:
            created.append(destination)

        temporary.replace(destination)

        if destination != path:
            path.unlink()

        print(
            "UPDATED PACKAGE:",
            destination.name,
            "|", titles[module],
            "|", len(connector_ids), "contacts"
        )

    for folder in (root / "parts", root / "models"):
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue

            if path.suffix == ".fzpz":
                continue

            renamed = replace_stem(path.name)

            if renamed == path.name:
                continue

            destination = path.with_name(renamed)

            if destination.exists():
                raise RuntimeError(
                    f"Destination already exists: {destination}"
                )

            save_backup(path)
            created.append(destination)
            path.rename(destination)

            print("RENAMED:", destination.name)

    for path, expected in protected.items():
        assert digest(path) == expected, path

    manifest = {
        "operation": "Arduino variant naming migration",
        "module_ids_preserved": True,
        "connector_ids_preserved": True,
        "non_arduino_packages_preserved": True,
        "titles": titles,
        "backups": [
            {"original": str(p), "backup": str(b)}
            for p, b in changes
        ],
        "created": [str(p) for p in created],
        "runtime_qualified": False
    }

    (backup / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8"
    )

    print("\nPASS: Naming migration")
    print("Rollback:", backup)

except BaseException:
    for path in reversed(created):
        path.unlink(missing_ok=True)

    for path, saved in reversed(changes):
        shutil.copy2(saved, path)

    print("FAILED: Original files restored.")
    raise
