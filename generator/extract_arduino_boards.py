import ast
import collections
import gc
import hashlib
import json
import math
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
validation = root / "validation"

# Reuse the previously qualified KiCad parser.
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
    "__name__": "qualified_kicad_parser",
    "__file__": str(parser_file)
}

exec(
    compile(
        ast.Module(
            body=selected,
            type_ignores=[]
        ),
        str(parser_file),
        "exec"
    ),
    namespace
)

parse_sexpr = namespace["parse_sexpr"]

def children(node, name):
    return [
        item for item in node
        if isinstance(item, list)
        and item
        and item[0] == name
    ]

def child(node, name):
    return next(
        iter(children(node, name)), []
    )

def values(node, name):
    return child(node, name)[1:]

def first(node, name, default=""):
    result = values(node, name)
    return result[0] if result else default

def number(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0

def position(node):
    at = values(node, "at")

    return [
        number(at[index])
        if index < len(at) else 0.0
        for index in range(3)
    ]

def sha(path):
    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for block in iter(
            lambda: stream.read(1048576), b""
        ):
            digest.update(block)

    return digest.hexdigest()

def properties(node):
    result = {}

    for prop in children(node, "property"):
        if len(prop) >= 3:
            result[str(prop[1])] = str(prop[2])

    return result

def placement(fp):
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

def write_json(path, data):
    path.parent.mkdir(
        parents=True, exist_ok=True
    )

    path.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

summary = []

for board in ("UNO-Q", "VENTUNO-Q"):
    print(f"\n=== {board} ===", flush=True)

    source = (
        root / "sources" / "Arduino" /
        board / "converted" /
        f"{board}.kicad_pcb"
    )

    if not source.is_file():
        raise FileNotFoundError(source)

    digest = sha(source)

    destination = (
        root / "definitions" / "extracted" /
        f"{board.lower()}-pcb.json"
    )

    if destination.exists():
        cached = json.loads(
            destination.read_text(
                encoding="utf-8"
            )
        )

        if (
            cached.get("source_sha256") == digest
            and cached.get("extractor_version") == 2
        ):
            print("Reusing hash-matched extraction.")
            summary.append(cached["summary"])
            continue

    print(
        f"Parsing {source.stat().st_size:,} bytes",
        flush=True
    )

    parsed = parse_sexpr(
        source.read_text(
            encoding="utf-8-sig"
        )
    )

    if (
        isinstance(parsed, list)
        and len(parsed) == 1
        and isinstance(parsed[0], list)
    ):
        parsed = parsed[0]

    if not parsed or parsed[0] != "kicad_pcb":
        raise ValueError(
            f"Unexpected parser root: {board}"
        )

    net_table = {}

    for net in children(parsed, "net"):
        if len(net) >= 3:
            net_table[str(net[1])] = str(net[2])

    footprints = []
    connector_candidates = []
    mounting_holes = []
    component_counts = collections.Counter()
    all_nets = set()
    outlines = []

    for item in parsed:
        if not isinstance(item, list) or not item:
            continue

        if (
            str(item[0]).startswith("gr_")
            and first(item, "layer") == "Edge.Cuts"
        ):
            outlines.append(item)

    for footprint in children(parsed, "footprint"):
        props = properties(footprint)

        reference = props.get("Reference", "")
        value = props.get("Value", "")

        if not reference or not value:
            for graphic in children(
                footprint, "fp_text"
            ):
                if len(graphic) >= 3:
                    if graphic[1] == "reference":
                        reference = reference or str(
                            graphic[2]
                        )
                    elif graphic[1] == "value":
                        value = value or str(
                            graphic[2]
                        )

        library = str(footprint[1])
        layer = str(first(footprint, "layer"))
        p = placement(footprint)
        origin = [p["x"], p["y"], p["rotation"]]
        pads = []

        for pad in children(footprint, "pad"):
            if len(pad) < 4:
                continue

            raw_net = values(pad, "net")

            if len(raw_net) >= 2:
                net_name = str(raw_net[1])

            elif raw_net:
                net_name = net_table.get(
                    str(raw_net[0]),
                    str(raw_net[0])
                )

            else:
                net_name = ""

            if net_name:
                all_nets.add(net_name)

            record = {
                "number": str(pad[1]),
                "type": str(pad[2]),
                "shape": str(pad[3]),
                "local_position": position(pad),
                "size": values(pad, "size"),
                "drill": values(pad, "drill"),
                "layers": values(pad, "layers"),
                "net": net_name
            }

            # Front-side coordinates are candidates
            # until independently reconciled.
            record["board_xy_candidate"] = transform_point(
                *record["local_position"][:2], p
            )

            pads.append(record)

            if record["type"] == "np_thru_hole":
                mounting_holes.append({
                    "reference": reference,
                    "footprint_position": origin,
                    "layer": layer,
                    "pad": record
                })

        record = {
            "reference": reference,
            "value": value,
            "library": library,
            "layer": layer,
            "position": origin,
            "footprint_transform": p,
            "properties": props,
            "pads": pads
        }

        footprints.append(record)

        prefix = re.match(
            r"^[A-Za-z]+", reference
        )

        component_counts[
            prefix.group(0)
            if prefix else "OTHER"
        ] += 1

        searchable = " ".join(
            (reference, value, library)
        ).upper()

        is_connector = (
            bool(re.match(
                r"^(J|CN|CON|P)\d",
                reference,
                re.I
            ))
            or bool(re.search(
                r"QWIIC|JCTL|JMEDIA|JOMEGA|"
                r"JHAT|JANALOG|JDIGITAL|"
                r"CONNECTOR|HEADER|USB|RJ45|"
                r"HDMI|JST|FPC|FFC",
                searchable
            ))
        )

        if is_connector:
            connector_candidates.append(record)

    board_summary = {
        "board": board,
        "source_sha256": digest,
        "footprints": len(footprints),
        "nets": len(all_nets),
        "edge_cut_elements": len(outlines),
        "connector_candidates": len(
            connector_candidates
        ),
        "nonplated_hole_candidates": len(
            mounting_holes
        ),
        "component_counts": dict(
            component_counts
        )
    }

    data = {
        "extractor_version": 2,
        "board": board,
        "source": str(source.relative_to(root)),
        "source_sha256": digest,
        "summary": board_summary,
        "outline": outlines,
        "footprints": footprints,
        "connector_candidates": connector_candidates,
        "mounting_hole_candidates": mounting_holes,
        "nets": sorted(all_nets),
        "geometry_qualified": False,
        "electrical_mapping_qualified": False
    }

    write_json(destination, data)

    summary.append(board_summary)

    print(json.dumps(board_summary, indent=2))

    print("\n--- Connector candidates ---")

    for item in connector_candidates:
        print(
            f"{item['reference']:18} "
            f"{item['value'][:45]:45} "
            f"{len(item['pads']):4} pads "
            f"{item['layer']}"
        )

    print("\n--- Semiconductor candidates ---")

    for item in footprints:
        if re.match(
            r"^(U|IC|Q|D)\d",
            item["reference"],
            re.I
        ):
            print(
                f"{item['reference']:18} "
                f"{item['value'][:65]}"
            )

    del parsed, data, footprints
    gc.collect()

write_json(
    validation / "arduino-pcb-extraction.json",
    summary
)

print("\n=== EXTRACTION SUMMARY ===")

for item in summary:
    print(
        f"{item['board']}: "
        f"{item['footprints']} footprints, "
        f"{item['nets']} nets, "
        f"{item['connector_candidates']} "
        "connector candidates"
    )

print("No Fritzing packages modified.")
print("No new components installed.")
print("PASS: Extraction completed.")
