from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from xml.etree import ElementTree as ET
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import QByteArray
from PySide6.QtWidgets import QApplication
import hashlib
import tempfile
import math
import json
import io
import sys

SLUGS = (
    "wp7104qwc_d",
    "wp710a10id",
    "wp710a10yd",
    "wp7113qwc_d"
)

def read_package(data):
    with ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(set(z.namelist()))
        members = {n: z.read(n) for n in z.namelist()}

    names = [n for n in members if n.endswith(".fzp")]
    assert len(names) == 1

    name = names[0]
    part = ET.fromstring(members[name])

    image = part.find(
        "./views/breadboardView/layers"
    ).get("image")

    svg_name = "svg." + image.replace("/", ".", 1)

    assert svg_name in members

    return members, name, part, svg_name

def connector_contract(part):
    return ET.tostring(part.find("connectors"))

def spice_contract(part):
    return ET.tostring(part.find("spice"))

def measure(part, data):
    svg = ET.fromstring(data)
    renderer = QSvgRenderer(QByteArray(data))

    assert renderer.isValid()

    vx, vy, vw, vh = map(float, svg.get("viewBox").split())

    assert svg.get("width").endswith("mm")
    assert svg.get("height").endswith("mm")

    sx = float(svg.get("width")[:-2]) / vw
    sy = float(svg.get("height")[:-2]) / vh

    points = []

    for connector in part.findall("./connectors/connector"):
        mapping = connector.find("./views/breadboardView/p")
        identity = mapping.get("terminalId") or mapping.get("svgId")

        assert renderer.elementExists(identity), identity

        center = renderer.transformForElement(identity).map(
            renderer.boundsOnElement(identity).center()
        )

        points.append((
            (center.x() - vx) * sx,
            (center.y() - vy) * sy
        ))

    assert len(points) == 2

    return {
        "pitch_mm": math.dist(*points),
        "vertical_offset_mm": abs(points[0][1] - points[1][1]),
        "points_mm": points
    }

def pack(members):
    buffer = io.BytesIO()

    with ZipFile(buffer, "w") as z:
        for name, data in sorted(members.items()):
            info = ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            z.writestr(info, data)

    return buffer.getvalue()

def promote_radial_leds(root):
    app = QApplication.instance() or QApplication([])

    plans = []

    for slug in SLUGS:
        candidate = (
            root / "parts/system-candidates"
            / f"fcc_generic_{slug}_functional_v1.fzpz"
        )

        canonical = (
            root / "canonical-library/parts/electrical"
            / "through-hole-leds/kingbright"
            / f"fcc.kingbright.{slug}_functional.v1.fzpz"
        )

        original = canonical.read_bytes()

        old, old_fzp, old_part, old_svg = read_package(original)

        new, new_fzp, new_part, new_svg = read_package(
            candidate.read_bytes()
        )

        assert old_part.get("moduleId") == new_part.get("moduleId")
        assert connector_contract(old_part) == connector_contract(new_part)
        assert spice_contract(old_part) == spice_contract(new_part)
        assert old_part.findtext("./spice/model")

        before = measure(old_part, old[old_svg])
        after = measure(old_part, new[new_svg])

        assert abs(after["pitch_mm"] - 2.54) <= 0.02
        assert after["vertical_offset_mm"] <= 0.02

        members = dict(old)
        members[old_svg] = new[new_svg]

        updated = pack(members)

        check, check_fzp, check_part, check_svg = read_package(updated)

        assert check[check_fzp] == old[old_fzp]
        assert set(check) == set(old)

        for name in old:
            if name != old_svg:
                assert check[name] == old[name]

        final = measure(check_part, check[check_svg])

        assert abs(final["pitch_mm"] - 2.54) <= 0.02
        assert final["vertical_offset_mm"] <= 0.02

        plans.append((
            canonical,
            original,
            updated,
            {
                "module_id": old_part.get("moduleId"),
                "package": canonical.relative_to(root).as_posix(),
                "before": before,
                "after": final,
                "spice_preserved": True,
                "connector_contract_preserved": True,
                "other_views_preserved": True,
                "sha256": hashlib.sha256(updated).hexdigest()
            }
        ))

    backup = Path(tempfile.mkdtemp(
        prefix="SG-canonical-led-promotion-"
    ))

    written = []

    try:
        for path, original, updated, receipt in plans:
            saved = backup / path.name
            saved.write_bytes(original)

            temporary = path.with_suffix(".promotion.tmp")
            temporary.write_bytes(updated)
            temporary.replace(path)

            written.append((path, original))

        report = {
            "scope": "Canonical radial LED breadboard geometry",
            "qualified_packages": len(plans),
            "pitch_mm": 2.54,
            "tolerance_mm": 0.02,
            "runtime_placement_verified": False,
            "manufacturer_body_dimensions_verified": False,
            "results": [p[3] for p in plans]
        }

        evidence = root / "validation/canonical-radial-led-geometry.json"

        evidence.write_text(
            json.dumps(report, indent=2),
            encoding="utf-8"
        )

    except Exception:
        for path, original in reversed(written):
            path.write_bytes(original)
        raise

    for _, _, _, result in plans:
        print(
            f"PASS: {result['module_id']} | "
            f"Pitch={result['after']['pitch_mm']:.6f} mm | "
            "SPICE preserved"
        )

    print("PASS: Four canonical LED packages promoted")
    print("Backup:", backup)

if __name__ == "__main__":
    promote_radial_leds(Path(sys.argv[1]).resolve())