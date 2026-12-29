import ast
import collections
import hashlib
import json
import math
import shutil
import sys
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path

root = Path(sys.argv[1])
validation = root / "validation"
canonical = root / "definitions" / "canonical"

stamp = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

rollback = root / "rollback" / stamp
rollback.mkdir(parents=True, exist_ok=False)

parser_file = (
    root / "legacy" / "generator" /
    "extract_kicad.py"
)

tree = ast.parse(
    parser_file.read_text(encoding="utf-8-sig")
)

selected = []

for node in tree.body:
    if isinstance(node, (
        ast.Import,
        ast.ImportFrom,
        ast.FunctionDef
    )):
        selected.append(node)

    elif isinstance(node, ast.Assign):
        if any(
            isinstance(target, ast.Name)
            and target.id == "TOKEN"
            for target in node.targets
        ):
            selected.append(node)

namespace = {
    "__name__": "geometry_repair",
    "__file__": str(parser_file)
}

exec(
    compile(
        ast.Module(body=selected, type_ignores=[]),
        str(parser_file),
        "exec"
    ),
    namespace
)

parse = namespace["parse_sexpr"]

def children(node, name):
    return [
        item for item in node
        if isinstance(item, list)
        and item
        and item[0] == name
    ]

def child(node, name):
    matches = children(node, name)
    return matches[0] if matches else None

def load(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )

def save(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")

    temp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    temp.replace(path)

def sha(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

def reference(fp):
    for prop in children(fp, "property"):
        if len(prop) >= 3 and prop[1] == "Reference":
            return prop[2]

    for text in children(fp, "fp_text"):
        if len(text) >= 3 and text[1] == "reference":
            return text[2]

    return None

def placement(fp):
    transform = child(fp, "transform")

    if transform is not None:
        translate = child(transform, "translate")
        rotate = child(transform, "rotate")
        scale = child(transform, "scale")

        unknown = [
            item[0] for item in transform[1:]
            if isinstance(item, list)
            and item
            and item[0] not in {
                "translate", "rotate", "scale"
            }
        ]

        if unknown:
            raise ValueError(
                f"Unsupported transform: {unknown}"
            )

        if translate is None:
            raise ValueError("Missing translation")

        return {
            "x": float(translate[1]),
            "y": float(translate[2]),
            "rotation": float(rotate[1]) if rotate else 0,
            "sx": float(scale[1]) if scale else 1,
            "sy": float(scale[2]) if scale else 1,
            "format": "transform"
        }

    at = child(fp, "at")

    if at is None:
        raise ValueError("Missing footprint placement")

    return {
        "x": float(at[1]),
        "y": float(at[2]),
        "rotation": float(at[3]) if len(at) > 3 else 0,
        "sx": 1,
        "sy": 1,
        "format": "legacy_at"
    }

def transform_point(x, y, p):
    x *= p["sx"]
    y *= p["sy"]

    angle = math.radians(p["rotation"])
    c = math.cos(angle)
    s = math.sin(angle)

    return [
        round(p["x"] + x*c + y*s, 8),
        round(p["y"] - x*s + y*c, 8)
    ]

def distance(a, b):
    return math.hypot(
        a[0] - b[0],
        a[1] - b[1]
    )

# Deterministic transformation regression tests.
p = {
    "x": 50.8, "y": -5.08,
    "rotation": 90, "sx": 1, "sy": 1
}

assert distance(
    transform_point(2.54, 0, p),
    [50.8, -7.62]
) < 1e-8

p["rotation"] = 180

assert distance(
    transform_point(2.54, 0, p),
    [48.26, -5.08]
) < 1e-8

p["rotation"] = 0
p["sx"] = -1

assert distance(
    transform_point(2.54, 0, p),
    [48.26, -5.08]
) < 1e-8

print("PASS: Transformation regression tests")

def preview(board, contacts):
    points = [
        item["board_xy_candidate"]
        for item in contacts
    ]

    xmin = min(p[0] for p in points) - 4
    ymin = min(p[1] for p in points) - 4
    xmax = max(p[0] for p in points) + 4
    ymax = max(p[1] for p in points) + 4

    width = xmax - xmin
    height = ymax - ymin

    svg = ET.Element("svg", {
        "xmlns": "http://www.w3.org/2000/svg",
        "width": f"{width}mm",
        "height": f"{height}mm",
        "viewBox": f"{xmin} {ymin} {width} {height}"
    })

    ET.SubElement(svg, "rect", {
        "x": str(xmin),
        "y": str(ymin),
        "width": str(width),
        "height": str(height),
        "fill": "#ffffff"
    })

    groups = collections.defaultdict(list)

    for item in contacts:
        x, y = item["board_xy_candidate"]
        back = item["layer"].startswith("B.")

        circle = ET.SubElement(svg, "circle", {
            "cx": str(x),
            "cy": str(y),
            "r": "0.25",
            "fill": "#2563eb" if back else "#b45309",
            "opacity": "0.8"
        })

        ET.SubElement(circle, "title").text = (
            item["physical_identity"] +
            " | " + item["net"]
        )

        groups[item["reference"]].append((x, y))

    for ref, pts in groups.items():
        x = sum(p[0] for p in pts) / len(pts)
        y = sum(p[1] for p in pts) / len(pts)

        ET.SubElement(svg, "text", {
            "x": str(x),
            "y": str(y - 0.8),
            "font-size": "1.1",
            "font-family": "sans-serif",
            "text-anchor": "middle",
            "fill": "#111827"
        }).text = ref

    output = (
        root / "previews" /
        f"{board.lower()}-connector-geometry.svg"
    )

    output.parent.mkdir(
        parents=True, exist_ok=True
    )

    ET.ElementTree(svg).write(
        output,
        encoding="utf-8",
        xml_declaration=True
    )

    return output

pending = []
report = []

for board in ("UNO-Q", "VENTUNO-Q"):
    print(f"\n=== {board} ===")

    source = (
        root / "sources" / "Arduino" /
        board / "converted" /
        f"{board}.kicad_pcb"
    )

    target = canonical / f"{board.lower()}.json"

    definition = load(target)

    if definition["release_status"] != "engineering_candidate":
        raise RuntimeError(
            "Refusing to modify qualified release"
        )

    contacts = definition["connectors"]
    refs = {item["reference"] for item in contacts}

    parsed = parse(
        source.read_text(encoding="utf-8-sig")
    )

    if len(parsed) == 1 and isinstance(parsed[0], list):
        parsed = parsed[0]

    footprints = {}

    for fp in children(parsed, "footprint"):
        ref = reference(fp)

        if ref not in refs:
            continue

        if ref in footprints:
            raise ValueError(
                f"Duplicate footprint: {ref}"
            )

        footprints[ref] = fp

    missing = refs - set(footprints)

    if missing:
        raise ValueError(
            f"Missing footprints: {sorted(missing)}"
        )

    index = {}
    transforms = {}
    transform_counts = collections.Counter()

    for ref, fp in footprints.items():
        p = placement(fp)
        transforms[ref] = p

        transform_counts[p["format"]] += 1

        for pad in children(fp, "pad"):
            number = pad[1]
            at = child(pad, "at")
            net = child(pad, "net")

            if at is None:
                continue

            identity = (ref, number)

            record = {
                "local": [
                    float(at[1]),
                    float(at[2])
                ],
                "net": net[-1] if net else "",
                "position": transform_point(
                    float(at[1]),
                    float(at[2]),
                    p
                )
            }

            index.setdefault(identity, []).append(record)

    before = [
        (
            item["connector_id"],
            item["physical_identity"],
            item["net"]
        )
        for item in contacts
    ]

    corrected = 0
    reflected = 0

    for item in contacts:
        key = (
            item["reference"],
            item["pad_number"]
        )

        candidates = index.get(key, [])

        matches = [
            candidate for candidate in candidates
            if candidate["net"] == item["net"]
        ]

        if not matches:
            raise ValueError(
                f"Pad/net mismatch: {key}"
            )

        if len(matches) != 1:
            local = item["local_position"]

            matches = [
                candidate for candidate in matches
                if distance(
                    candidate["local"],
                    [float(local[0]), float(local[1])]
                ) < 1e-6
            ]

        if len(matches) != 1:
            raise ValueError(
                f"Ambiguous pad placement: {key}"
            )

        match = matches[0]
        p = transforms[item["reference"]]

        item["footprint_position"] = [
            p["x"], p["y"], p["rotation"]
        ]

        item["footprint_transform"] = p
        item["board_xy_candidate"] = match["position"]

        # Calculation is complete; independent visual
        # and dimensional verification is still pending.
        item["geometry_verified"] = False
        item["geometry_status"] = "transform_calculated"

        corrected += 1

        if p["sx"] * p["sy"] < 0:
            reflected += 1

    after = [
        (
            item["connector_id"],
            item["physical_identity"],
            item["net"]
        )
        for item in contacts
    ]

    assert before == after

    # Check consecutive Arduino header pad spacing.
    header_checks = []

    for ref in sorted(refs):
        if not ref.startswith(("JANALOG", "JDIGITAL")):
            continue

        header = {
            item["pad_number"]: item
            for item in contacts
            if item["reference"] == ref
        }

        for number in range(1, 4):
            a = header[str(number)]["board_xy_candidate"]
            b = header[str(number + 1)]["board_xy_candidate"]

            measured = distance(a, b)

            if abs(measured - 2.54) > 0.02:
                raise ValueError(
                    f"Header pitch mismatch: {ref}"
                )

            header_checks.append({
                "reference": ref,
                "pads": [number, number + 1],
                "pitch_mm": measured
            })

    definition["geometry_revision"] = 2
    definition["geometry_source_sha256"] = sha(source)

    definition["geometry_status"] = (
        "coordinates_repaired_visual_verification_pending"
    )

    definition["qualification"]["geometry"] = False

    output = preview(board, contacts)

    xs = [item["board_xy_candidate"][0] for item in contacts]
    ys = [item["board_xy_candidate"][1] for item in contacts]

    result = {
        "board": board,
        "corrected_contacts": corrected,
        "reflected_contacts": reflected,
        "transform_formats": dict(transform_counts),
        "header_pitch_checks": header_checks,
        "contact_extent_mm": {
            "xmin": min(xs),
            "xmax": max(xs),
            "ymin": min(ys),
            "ymax": max(ys)
        },
        "connector_identities_preserved": True,
        "electrical_nets_preserved": True,
        "geometry_verified": False,
        "preview": str(output)
    }

    pending.append((target, definition))
    report.append(result)

    print(json.dumps(result, indent=2))

    del parsed, footprints, index

# Commit both corrected definitions only after
# both boards pass all preceding checks.

for target, definition in pending:
    shutil.copy2(target, rollback / target.name)

try:
    for target, definition in pending:
        save(target, definition)

except Exception:
    for target, _ in pending:
        shutil.copy2(
            rollback / target.name,
            target
        )
    raise

save(
    validation / "geometry-repair-summary.json",
    {
        "boards": report,
        "rollback": str(rollback),
        "existing_fritzing_packages_modified": False,
        "fabrication_qualified": False
    }
)

print("\nPASS: Both canonical definitions repaired.")
print("PASS: Connector identities and nets preserved.")
print("Rollback:", rollback)
print("Independent geometry verification remains pending.")
