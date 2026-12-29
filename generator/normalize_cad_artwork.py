import copy
import hashlib
import json
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

from pathlib import Path

ROOT = Path(sys.argv[1])
INKSCAPE = sys.argv[2]

SOURCE = ROOT / "previews" / "cad-artwork"
OUTPUT = ROOT / "previews" / "normalized-artwork"
VALIDATION = ROOT / "validation"

OUTPUT.mkdir(parents=True, exist_ok=True)

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)

BOARDS = ["UNO-Q", "VENTUNO-Q"]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def query(path, argument):
    result = subprocess.run(
        [INKSCAPE, str(path), argument],
        capture_output=True,
        text=True,
        check=True
    )

    return float(result.stdout.strip())

def number_mm(value):
    match = re.fullmatch(
        r"([0-9.eE+-]+)mm", value.strip()
    )

    if not match:
        raise ValueError(
            f"Unexpected SVG dimension: {value}"
        )

    return float(match.group(1))

def viewbox(root):
    values = [
        float(v) for v in re.split(
            r"[\s,]+", root.attrib["viewBox"].strip()
        )
    ]

    if len(values) != 4:
        raise ValueError("Invalid SVG viewBox")

    return values

def normalize(board):
    folder = SOURCE / board
    destination = OUTPUT / board

    destination.mkdir(parents=True, exist_ok=True)

    edge = folder / "Edge.Cuts.svg"
    edge_root = ET.parse(edge).getroot()

    vx, vy, vw, vh = viewbox(edge_root)

    width_mm = number_mm(edge_root.attrib["width"])
    height_mm = number_mm(edge_root.attrib["height"])

    # Inkscape query results use CSS pixels at 96 DPI.
    canvas_px_w = width_mm * 96 / 25.4
    canvas_px_h = height_mm * 96 / 25.4

    sx = vw / canvas_px_w
    sy = vh / canvas_px_h

    x = query(edge, "--query-x")
    y = query(edge, "--query-y")
    w = query(edge, "--query-width")
    h = query(edge, "--query-height")

    if not all(
        math.isfinite(v) for v in (x, y, w, h)
    ):
        raise ValueError("Nonfinite artwork bounds")

    if w <= 0 or h <= 0:
        raise ValueError("Invalid artwork bounds")

    board_w = w * 25.4 / 96
    board_h = h * 25.4 / 96

    crop = [
        vx + x * sx,
        vy + y * sy,
        w * sx,
        h * sy
    ]

    # Reject obviously implausible board dimensions.
    # These are sanity checks, not manufacturer tolerances.
    if not (
        20 <= board_w <= 220
        and 20 <= board_h <= 220
    ):
        raise RuntimeError(
            f"{board}: unexpected outline bounds "
            f"{board_w:.3f} x {board_h:.3f} mm. "
            "Inspect Edge.Cuts before continuing."
        )

    records = []

    for source in sorted(folder.glob("*.svg")):
        root = ET.parse(source).getroot()

        if viewbox(root) != [vx, vy, vw, vh]:
            raise RuntimeError(
                f"Layer registration mismatch: {source}"
            )

        if abs(
            number_mm(root.attrib["width"]) - width_mm
        ) > 0.0001:
            raise RuntimeError(
                f"Layer width mismatch: {source}"
            )

        if abs(
            number_mm(root.attrib["height"]) - height_mm
        ) > 0.0001:
            raise RuntimeError(
                f"Layer height mismatch: {source}"
            )

        root.set(
            "viewBox",
            " ".join(f"{v:.9f}" for v in crop)
        )

        root.set("width", f"{board_w:.6f}mm")
        root.set("height", f"{board_h:.6f}mm")

        target = destination / source.name

        ET.ElementTree(root).write(
            target,
            encoding="utf-8",
            xml_declaration=True
        )

        ET.parse(target)

        records.append({
            "layer": source.stem,
            "source_sha256": sha(source),
            "output_sha256": sha(target),
            "output": str(target)
        })

    # Produce a registered, layered CAD preview.
    # This is not yet the finished breadboard illustration.
    composite = ET.Element(
        f"{{{SVG}}}svg",
        {
            "width": f"{board_w:.6f}mm",
            "height": f"{board_h:.6f}mm",
            "viewBox": " ".join(
                f"{v:.9f}" for v in crop
            )
        }
    )

    for layer in (
        "F.Cu", "F.Mask", "F.Fab",
        "F.SilkS", "Edge.Cuts"
    ):
        root = ET.parse(
            destination / f"{layer}.svg"
        ).getroot()

        # Nested SVGs isolate each source viewport.
        nested = copy.deepcopy(root)

        nested.set("x", str(crop[0]))
        nested.set("y", str(crop[1]))
        nested.set("width", str(crop[2]))
        nested.set("height", str(crop[3]))

        composite.append(nested)

    preview = destination / "front-cad-composite.svg"

    ET.ElementTree(composite).write(
        preview,
        encoding="utf-8",
        xml_declaration=True
    )

    print(
        f"PASS: {board} | "
        f"{board_w:.3f} x {board_h:.3f} mm | "
        f"{len(records)} registered layers"
    )

    return {
        "board": board,
        "plotted_width_mm": board_w,
        "plotted_height_mm": board_h,
        "original_viewbox": [vx, vy, vw, vh],
        "cropped_viewbox": crop,
        "layers": records,
        "composite": str(preview),
        "independent_geometry_qualified": False,
        "artwork_qualified": False
    }

def inspect_zero_pads():
    path = (
        ROOT / "sources" / "Arduino"
        / "VENTUNO-Q" / "converted"
        / "VENTUNO-Q.kicad_pcb"
    )

    lines = path.read_text(
        encoding="utf-8-sig"
    ).splitlines()

    records = []

    for line_number in (95563, 95571):
        index = line_number - 1

        start = max(0, index - 15)
        end = min(len(lines), index + 16)

        context = [
            {
                "line": i + 1,
                "text": lines[i]
            }
            for i in range(start, end)
        ]

        records.append({
            "warning_line": line_number,
            "context": context
        })

        print()
        print(f"VENTUNO warning at line {line_number}")

        for item in context:
            print(
                f"{item['line']}: {item['text']}"
            )

    return {
        "source": str(path),
        "source_sha256": sha(path),
        "warnings": records,
        "source_modified": False,
        "disposition": "investigation_pending"
    }

report = {
    "boards": [normalize(b) for b in BOARDS],
    "zero_size_pad_investigation": inspect_zero_pads(),
    "canonical_definitions_modified": False,
    "fritzing_packages_modified": False
}

receipt = VALIDATION / "cad-artwork-normalization.json"

receipt.write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)

print()
print("PASS: CAD artwork normalization completed.")
print("Receipt:", receipt)
print("Manufacturer CAD unchanged.")
print("Fritzing packages unchanged.")
