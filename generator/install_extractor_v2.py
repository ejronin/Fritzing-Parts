import ast
import hashlib
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

root = Path(sys.argv[1])
target = root / "generator" / "extract_arduino_boards.py"

original = target.read_text(encoding="utf-8-sig")
source = original

if '"extractor_version": 2' in source:
    print("Extractor version 2 already installed.")
    sys.exit(0)

def replace_once(old, new):
    global source
    count = source.count(old)
    if count != 1:
        raise RuntimeError(
            f"Expected one matching source block; found {count}: "
            f"{old[:100]}"
        )
    source = source.replace(old, new, 1)

start = source.index("def pad_position(")
end = source.index("def write_json(", start)

source = source[:start] + '''def placement(fp):
    transform = child(fp, "transform")

    if transform:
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

        if not translate:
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

    if not at:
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

def pad_position(footprint, pad):
    px, py, _ = position(pad)
    return transform_point(px, py, placement(footprint))

''' + source[end:]

replace_once(
    'cached.get("extractor_version") == 1',
    'cached.get("extractor_version") == 2'
)

replace_once(
    '"extractor_version": 1,',
    '"extractor_version": 2,'
)

replace_once(
    '        layer = str(first(footprint, "layer"))\n'
    '        pads = []',
    '        layer = str(first(footprint, "layer"))\n'
    '        p = placement(footprint)\n'
    '        origin = [p["x"], p["y"], p["rotation"]]\n'
    '        pads = []'
)

replace_once(
    '            if layer == "F.Cu":\n'
    '                record["board_xy_candidate"] = (\n'
    '                    pad_position(footprint, pad)\n'
    '                )',
    '            record["board_xy_candidate"] = transform_point(\n'
    '                *record["local_position"][:2], p\n'
    '            )'
)

replace_once(
    '                    "footprint_position": position(\n'
    '                        footprint\n'
    '                    ),',
    '                    "footprint_position": origin,'
)

replace_once(
    '            "position": position(footprint),',
    '            "position": origin,\n'
    '            "footprint_transform": p,'
)

# Validate syntax before changing the installed file.
tree = ast.parse(source, filename=str(target))
compile(tree, str(target), "exec")

# Test the replacement coordinate transformation.
import math

functions = [
    node for node in tree.body
    if isinstance(node, ast.FunctionDef)
    and node.name in {
        "placement",
        "transform_point"
    }
]

namespace = {
    "math": math,
    "child": lambda node, name: next(
        (
            item for item in node
            if isinstance(item, list)
            and item
            and item[0] == name
        ),
        None
    )
}

exec(
    compile(
        ast.Module(body=functions, type_ignores=[]),
        "<geometry-tests>",
        "exec"
    ),
    namespace
)

placement = namespace["placement"]
transform_point = namespace["transform_point"]

p = placement([
    "footprint",
    ["transform",
        ["translate", "50.8", "-5.08"],
        ["rotate", "90"],
        ["scale", "1", "1"]
    ]
])

assert transform_point(0, 0, p) == [50.8, -5.08]
assert transform_point(2.54, 0, p) == [50.8, -7.62]

p = placement([
    "footprint",
    ["at", "10", "20", "180"]
])

assert transform_point(2, 0, p) == [8.0, 20.0]

p = placement([
    "footprint",
    ["transform",
        ["translate", "10", "20"],
        ["rotate", "0"],
        ["scale", "-1", "1"]
    ]
])

assert transform_point(2, 3, p) == [8.0, 23.0]

print("PASS: Python syntax validation")
print("PASS: Translation and rotation tests")
print("PASS: Reflection test")
print("PASS: Legacy placement compatibility")

stamp = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

backup = root / "rollback" / f"extractor-{stamp}"
backup.mkdir(parents=True, exist_ok=False)

shutil.copy2(target, backup / target.name)

temporary = target.with_suffix(".py.tmp")
temporary.write_text(source, encoding="utf-8")
temporary.replace(target)

digest = hashlib.sha256(target.read_bytes()).hexdigest()

print("PASS: Extractor version 2 installed")
print("PASS: Version 1 cache invalidated")
print("SHA256:", digest)
print("Backup:", backup)
print("Canonical definitions unchanged.")
print("Existing Fritzing packages unchanged.")
