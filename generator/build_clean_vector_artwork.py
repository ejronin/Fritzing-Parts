import copy
import hashlib
import json
import sys
import xml.etree.ElementTree as ET

from pathlib import Path

root = Path(sys.argv[1])

S = "http://www.w3.org/2000/svg"
ET.register_namespace("", S)

def tag(name):
    return f"{{{S}}}{name}"

def fmt(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

# Reviewed drawing ranges from the original manufacturer
# SVG files. Bound to exact source hashes.

boards = {
    "uno-q": {
        "sha256": "b382e2ca67c3ce31c62c6503768c7b5de16315ee8a0a87d9b8d0cf5b1da58e53",
        "range": (16, 1483),
        "body": (2.08579, 5.14209, 313.123, 402.469),
        "extent": (2.08579, 1.90918, 313.123, 405.702),
        "dimensions": (53.34, 68.58)
    },
    "ventuno-q": {
        "sha256": "01394e8ab1e2ce098571b8708364e06375151423344409a679d37eb17762472d",
        "range": (15, 8122),
        "body": (4.47129, 1.90576, 925.029, 578.262),
        "extent": (2.5083, 1.90576, 927, 594),
        "dimensions": (160, 100)
    }
}

output = root / "previews" / "qualified-vector-artwork"
output.mkdir(parents=True, exist_ok=True)

reports = []

for board, config in boards.items():

    source = (
        root / "previews" / "manufacturer-artwork"
        / f"{board}-reference.svg"
    )

    actual_hash = sha(source)

    if actual_hash != config["sha256"]:
        raise RuntimeError(
            f"Source artwork changed: {source}\n"
            f"Expected: {config['sha256']}\n"
            f"Actual:   {actual_hash}"
        )

    original = ET.parse(source).getroot()

    lo, hi = config["range"]
    nodes = list(original[1][0])[lo:hi]

    paths = [
        copy.deepcopy(node)
        for node in nodes
        if node.tag == tag("path")
    ]

    assert paths, f"No vector paths: {board}"

    for path in paths:
        path.attrib.pop("id", None)

        for attribute in ("clip-path", "mask", "filter"):
            if attribute in path.attrib:
                raise RuntimeError(
                    f"Unsupported path attribute: {attribute}"
                )

    bx, by, bw, bh = config["body"]
    ex, ey, ew, eh = config["extent"]
    w, h = config["dimensions"]

    sx = w / bw
    sy = h / bh

    assert abs(sx / sy - 1) < .003

    left = max(0, (bx - ex) * sx)
    top = max(0, (by - ey) * sy)

    right = max(
        0, (ex + ew - bx - bw) * sx
    )

    bottom = max(
        0, (ey + eh - by - bh) * sy
    )

    canvas_w = w + left + right
    canvas_h = h + top + bottom

    svg = ET.Element(tag("svg"), {
        "width": fmt(canvas_w) + "mm",
        "height": fmt(canvas_h) + "mm",
        "viewBox": (
            f"0 0 {fmt(canvas_w)} {fmt(canvas_h)}"
        ),
        "version": "1.1"
    })

    ET.SubElement(svg, tag("desc")).text = (
        "Arduino manufacturer vector artwork. "
        "Modified by FCC Engineering. "
        "Original board geometry preserved."
    )

    group = ET.SubElement(svg, tag("g"), {
        "id": "board-artwork",
        "transform": (
            f"matrix({fmt(sx)} 0 0 {fmt(sy)} "
            f"{fmt(left - bx * sx)} "
            f"{fmt(top - by * sy)})"
        )
    })

    for path in paths:
        group.append(path)

    forbidden = {
        tag("image"),
        tag("use"),
        tag("filter"),
        tag("mask"),
        tag("clipPath")
    }

    assert not any(
        node.tag in forbidden for node in svg.iter()
    )

    target = output / f"{board}-clean.svg"

    ET.ElementTree(svg).write(
        target,
        encoding="utf-8",
        xml_declaration=True
    )

    ET.parse(target)

    utilization = (
        w * h / (canvas_w * canvas_h) * 100
    )

    result = {
        "board": board,
        "source_sha256": actual_hash,
        "output_sha256": sha(target),
        "vector_paths": len(paths),
        "board_width_mm": w,
        "board_height_mm": h,
        "canvas_width_mm": canvas_w,
        "canvas_height_mm": canvas_h,
        "board_canvas_utilization_percent": utilization,
        "raster_images": 0,
        "nested_svg": 0,
        "unsupported_elements": 0,
        "runtime_qualified": False
    }

    reports.append(result)

    print(f"\nPASS: {board}")
    print(f"  Vector paths: {len(paths)}")
    print(f"  Board: {w:.2f} x {h:.2f} mm")
    print(
        f"  Canvas: {canvas_w:.2f} x "
        f"{canvas_h:.2f} mm"
    )
    print(f"  Canvas utilization: {utilization:.2f}%")
    print(f"  Output: {target}")

receipt = root / "validation" / "clean-vector-artwork.json"

receipt.write_text(
    json.dumps(reports, indent=2),
    encoding="utf-8"
)

print("\nPASS: Both native vector artworks generated.")
print("No Fritzing packages or installations modified.")
print("Receipt:", receipt)
