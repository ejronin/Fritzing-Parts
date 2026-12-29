from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
from datetime import datetime, timezone
import hashlib
import json
import os
import shutil
import sys

ROOT = Path(sys.argv[1])
INSTALLED = (
    Path(os.environ["APPDATA"])
    / "Fritzing" / "Fritzing" / "local_parts" / "user"
)
CANDIDATES = ROOT / "parts" / "system-candidates"
VALIDATION = ROOT / "validation"

STAMP = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

BACKUP = ROOT / "rollback" / (
    "system-connector-geometry-" + STAMP
)

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

EXPECTED = {
    "fcc.arduino.uno_q.2gb.system.v1": 4,
    "fcc.arduino.uno_q.4gb.system.v1": 4,
    "fcc.arduino.ventuno_q.system.v1": 13,
    "fcc.fcc_as7343_qwiic.system.v1": 2,
    "fcc.fcc_veml7700_qwiic.system.v1": 2
}

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def tag(name):
    return f"{{{NS}}}{name}"

def local_name(node):
    return node.tag.rsplit("}", 1)[-1]

def digest(data):
    return hashlib.sha256(data).hexdigest()

def number(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")

def xml_bytes(node):
    return ET.tostring(
        node, encoding="utf-8", xml_declaration=True
    )

def index_svg(root):
    result = {}

    for node in root.iter():
        identity = node.get("id")

        if identity:
            require(
                identity not in result,
                f"Duplicate SVG ID: {identity}"
            )
            result[identity] = node

    return result

def parents(root):
    return {
        child: parent
        for parent in root.iter()
        for child in parent
    }

def assert_untransformed(node, parent_map):
    current = node

    while current is not None:
        require(
            not current.get("transform"),
            "Unexpected transformed connector geometry: "
            + str(node.get("id"))
        )
        current = parent_map.get(current)

def bounds(node, parent_map):
    assert_untransformed(node, parent_map)

    kind = local_name(node)

    if kind == "circle":
        x = float(node.get("cx"))
        y = float(node.get("cy"))
        r = float(node.get("r"))
        return x-r, y-r, x+r, y+r

    if kind == "rect":
        x = float(node.get("x", "0"))
        y = float(node.get("y", "0"))
        w = float(node.get("width"))
        h = float(node.get("height"))
        return x, y, x+w, y+h

    if kind == "ellipse":
        x = float(node.get("cx"))
        y = float(node.get("cy"))
        rx = float(node.get("rx"))
        ry = float(node.get("ry"))
        return x-rx, y-ry, x+rx, y+ry

    raise RuntimeError(
        f"Unsupported connector geometry: {kind}"
    )

def original_part(module):
    folder = INSTALLED / module
    matches = list(folder.glob("*.fzp"))

    require(
        len(matches) == 1,
        f"Expected one original FZP: {module}"
    )

    path = matches[0]
    root = ET.parse(path).getroot()

    require(
        root.get("moduleId") == module,
        f"Original identity mismatch: {module}"
    )

    image = root.find(
        "./views/breadboardView/layers"
    ).get("image")

    svg_path = path.parent / image
    svg = ET.parse(svg_path).getroot()

    return root, svg

def connector_group(connector, sensor):
    if sensor:
        value = connector.get("name", "")
    else:
        value = connector.findtext("description", "")

    return value.split(";", 1)[0].split(".", 1)[0].strip()

def get_pin(connector):
    pin = connector.find("./views/breadboardView/p")

    require(
        pin is not None,
        f"Missing breadboard pin: {connector.get('id')}"
    )

    return pin

def repair_package(package, files, part_name, part):
    module = part.get("moduleId")
    original_module = module.replace(".system.v1", ".v1")
    sensor = "sparkfun" in module or "qwiic" in module

    original, original_svg = original_part(original_module)

    original_index = index_svg(original_svg)
    original_parents = parents(original_svg)

    original_connectors = original.findall(
        "./connectors/connector"
    )

    image = part.find(
        "./views/breadboardView/layers"
    ).get("image")

    svg_name = "svg." + image.replace("/", ".", 1)

    require(svg_name in files, f"Missing {svg_name}")

    svg = ET.fromstring(files[svg_name])
    svg_index = index_svg(svg)

    layer = svg_index.get("breadboard")

    require(layer is not None, "Missing breadboard layer")
    require(not layer.get("transform"),
            "Transformed breadboard layer")

    repaired = []

    for connector in part.findall("./connectors/connector"):
        description = connector.findtext("description", "")

        if not description.startswith("Logical cable interface "):
            continue

        group = description.split(
            "Logical cable interface ", 1
        )[1].split(";", 1)[0].strip()

        members = [
            c for c in original_connectors
            if connector_group(c, sensor) == group
        ]

        require(
            len(members) > 1,
            f"{module}: incomplete group {group}"
        )

        boxes = []

        for member in members:
            original_pin = get_pin(member).get("svgId")

            require(
                original_pin in original_index,
                f"Missing original pin: {original_pin}"
            )

            boxes.append(bounds(
                original_index[original_pin],
                original_parents
            ))

        x0 = min(b[0] for b in boxes)
        y0 = min(b[1] for b in boxes)
        x1 = max(b[2] for b in boxes)
        y1 = max(b[3] for b in boxes)

        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2

        # Usability margin around the original contact group.
        width = max(x1-x0+0.8, 2.0)
        height = max(y1-y0+0.8, 2.0)

        vx, vy, vw, vh = map(
            float, svg.get("viewBox").split()
        )

        left = max(vx, cx-width/2)
        top = max(vy, cy-height/2)
        right = min(vx+vw, cx+width/2)
        bottom = min(vy+vh, cy+height/2)

        require(
            left < right and top < bottom,
            f"Invalid region: {module} {group}"
        )

        pin = get_pin(connector)
        identity = connector.get("id")

        new_pin = identity + "pin"
        new_terminal = identity + "terminal"

        # Remove a previous generated overlay if rerunning.
        for existing_id in (new_pin, new_terminal):
            existing = svg_index.get(existing_id)

            if existing is not None:
                parent = parents(svg)[existing]
                parent.remove(existing)

        # Preserve the original contact as decorative artwork.
        old_pin_id = pin.get("svgId")

        if old_pin_id != new_pin:
            old_node = svg_index.get(old_pin_id)

            require(
                old_node is not None,
                f"Missing inherited pin: {old_pin_id}"
            )

            old_node.set(
                "id", "artwork_logical_" + old_pin_id
            )

        # One visible socket-level attachment region.
        ET.SubElement(layer, tag("rect"), {
            "id": new_pin,
            "x": number(left),
            "y": number(top),
            "width": number(right-left),
            "height": number(bottom-top),
            "rx": "0.2",
            "fill": "#68b7d4",
            "fill-opacity": "0.16",
            "stroke": "#e7d08a",
            "stroke-width": "0.18"
        })

        # Visible center marker, decorative only.
        marker_id = identity + "_logical_marker"
        marker = index_svg(svg).get(marker_id)

        if marker is not None:
            parents(svg)[marker].remove(marker)

        ET.SubElement(layer, tag("circle"), {
            "id": marker_id,
            "cx": number(cx),
            "cy": number(cy),
            "r": "0.45",
            "fill": "#e7d08a",
            "stroke": "#333333",
            "stroke-width": "0.1"
        })

        # Explicit terminal at the logical socket center.
        ET.SubElement(layer, tag("rect"), {
            "id": new_terminal,
            "x": number(cx-0.05),
            "y": number(cy-0.05),
            "width": "0.1",
            "height": "0.1",
            "fill": "none",
            "stroke": "none"
        })

        pin.set("svgId", new_pin)
        pin.set("terminalId", new_terminal)

        repaired.append({
            "connector": identity,
            "name": connector.get("name"),
            "group": group,
            "physical_contacts": len(members),
            "terminal": [cx, cy],
            "attachment_region": [
                left, top, right-left, bottom-top
            ]
        })

    require(
        len(repaired) == EXPECTED[module],
        f"{module}: expected {EXPECTED[module]} repairs, "
        f"got {len(repaired)}"
    )

    # Validate all breadboard references, including GPIO.
    final_index = index_svg(svg)
    used = set()

    for connector in part.findall("./connectors/connector"):
        pin = get_pin(connector)
        identity = pin.get("svgId")

        require(
            identity in final_index,
            f"Unresolved connector: {identity}"
        )

        require(
            identity not in used,
            f"Shared attachment region: {identity}"
        )

        used.add(identity)

        terminal = pin.get("terminalId")

        if terminal:
            require(
                terminal in final_index,
                f"Unresolved terminal: {terminal}"
            )

    files[part_name] = xml_bytes(part)
    files[svg_name] = xml_bytes(svg)

    return files, {
        "module": module,
        "package": str(package),
        "interfaces_repaired": len(repaired),
        "interfaces": repaired
    }

def main():
    staged = []
    found = set()

    for package in sorted(CANDIDATES.glob("*.fzpz")):
        with ZipFile(package) as archive:
            require(
                archive.testzip() is None,
                f"Corrupt package: {package}"
            )

            files = {
                name: archive.read(name)
                for name in archive.namelist()
            }

        names = [
            name for name in files
            if name.startswith("part.")
            and name.endswith(".fzp")
        ]

        require(
            len(names) == 1,
            f"Invalid package: {package}"
        )

        part_name = names[0]
        part = ET.fromstring(files[part_name])
        module = part.get("moduleId")

        if module not in EXPECTED:
            continue

        require(module not in found,
                f"Duplicate module: {module}")

        found.add(module)

        before_ids = [
            c.get("id")
            for c in part.findall("./connectors/connector")
        ]

        original_files = dict(files)

        files, result = repair_package(
            package, files, part_name, part
        )

        after = ET.fromstring(files[part_name])
        after_ids = [
            c.get("id")
            for c in after.findall("./connectors/connector")
        ]

        require(
            before_ids == after_ids,
            f"Connector identity changed: {module}"
        )

        require(
            set(files) == set(original_files),
            f"Archive structure changed: {module}"
        )

        changed = [
            name for name in files
            if files[name] != original_files[name]
        ]

        require(
            all(
                name == part_name
                or name.startswith("svg.breadboard.")
                for name in changed
            ),
            f"Unexpected view modification: {module}"
        )

        result["changed_archive_entries"] = changed
        staged.append((package, files, result))

    require(
        found == set(EXPECTED),
        f"Missing modules: {set(EXPECTED)-found}"
    )

    require(
        sum(r["interfaces_repaired"] for _, _, r in staged)
        == 25,
        "Incorrect total interface count"
    )

    BACKUP.mkdir(parents=True, exist_ok=False)
    committed = []

    try:
        for package, files, result in staged:
            backup = BACKUP / package.name
            shutil.copy2(package, backup)

            result["original_sha256"] = digest(
                package.read_bytes()
            )

            temporary = BACKUP / (
                package.name + ".tmp"
            )

            with ZipFile(
                temporary, "w", ZIP_DEFLATED
            ) as archive:
                for name, data in files.items():
                    archive.writestr(name, data)

            with ZipFile(temporary) as archive:
                require(
                    archive.testzip() is None,
                    f"CRC failure: {package}"
                )

            os.replace(temporary, package)
            committed.append((backup, package))

            result["revised_sha256"] = digest(
                package.read_bytes()
            )

            print(
                f'PASS: {result["module"]}: '
                f'{result["interfaces_repaired"]} '
                'logical interfaces repaired'
            )

    except Exception:
        for backup, package in reversed(committed):
            shutil.copy2(backup, package)
        raise

    receipt = {
        "status": "PASS",
        "components_repaired": len(staged),
        "logical_interfaces_repaired": 25,
        "backup": str(BACKUP),
        "runtime_validation": "PENDING",
        "components": [r for _, _, r in staged]
    }

    path = VALIDATION / "system-connector-repair.json"

    path.write_text(
        json.dumps(receipt, indent=2),
        encoding="utf-8"
    )

    print("PASS: All 25 logical interfaces repaired.")
    print(f"Backup: {BACKUP}")
    print(f"Receipt: {path}")

if __name__ == "__main__":
    main()
