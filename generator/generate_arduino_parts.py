import hashlib
import json
import math
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict

ROOT = Path(sys.argv[1])
DEFINITIONS = ROOT / "definitions" / "canonical"
OUTPUT = ROOT / "parts" / "arduino-candidates"
VALIDATION = ROOT / "validation"

OUTPUT.mkdir(parents=True, exist_ok=True)
VALIDATION.mkdir(parents=True, exist_ok=True)

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)

BOARDS = [
    {
        "definition": "uno-q.json",
        "stem": "fcc_arduino_uno_q_4gb",
        "module": "fcc.arduino.uno_q.4gb.v1",
        "title": "Arduino UNO Q 4GB",
        "ram": "4 GB",
        "count": 196
    },
    {
        "definition": "uno-q.json",
        "stem": "fcc_arduino_uno_q_2gb",
        "module": "fcc.arduino.uno_q.2gb.v1",
        "title": "Arduino UNO Q 2GB",
        "ram": "2 GB",
        "count": 196
    },
    {
        "definition": "ventuno-q.json",
        "stem": "fcc_arduino_ventuno_q",
        "module": "fcc.arduino.ventuno_q.v1",
        "title": "Arduino VENTUNO Q",
        "ram": None,
        "count": 539
    }
]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def element(parent, tag, value=None, **attrs):
    node = ET.SubElement(
        parent, tag,
        {k: str(v) for k, v in attrs.items()}
    )
    if value is not None:
        node.text = str(value)
    return node

def svg_element(parent, tag, **attrs):
    return element(parent, f"{{{SVG}}}{tag}", **attrs)

def svg_text(parent, x, y, text, size=2, **attrs):
    node = svg_element(
        parent, "text",
        x=x, y=y,
        **{
            "font-family": "Arial",
            "font-size": size,
            **attrs
        }
    )
    node.text = str(text)
    return node

def svg_root(w, h):
    return ET.Element(
        f"{{{SVG}}}svg",
        {
            "width": f"{w:.4f}mm",
            "height": f"{h:.4f}mm",
            "viewBox": f"0 0 {w:.4f} {h:.4f}",
            "version": "1.1"
        }
    )

def xml_bytes(root):
    return ET.tostring(
        root,
        encoding="utf-8",
        xml_declaration=True
    )

def natural_key(value):
    return tuple(
        (0, int(x)) if x.isdigit()
        else (1, x.casefold())
        for x in re.split(r"(\d+)", str(value))
    )

def pin_name(contact):
    return (
        contact.get("display_name")
        or contact.get("net")
        or contact["physical_identity"]
    )

def prepare_contacts(definition, config):
    contacts = sorted(
        definition["connectors"],
        key=lambda c: (
            natural_key(c["reference"]),
            natural_key(c["pad_number"])
        )
    )

    assert len(contacts) == config["count"]

    identities = set()
    result = []

    for i, original in enumerate(contacts):
        c = dict(original)
        identity = c["physical_identity"]

        assert identity not in identities
        identities.add(identity)

        xy = c["board_xy_candidate"]

        assert len(xy) == 2
        assert all(math.isfinite(float(v)) for v in xy)

        c["canonical_connector_id"] = c["connector_id"]
        c["fritzing_id"] = f"connector{i}"
        result.append(c)

    return result

def geometry(contacts):
    xs = [float(c["board_xy_candidate"][0])
          for c in contacts]
    ys = [float(c["board_xy_candidate"][1])
          for c in contacts]

    xmin, ymin = min(xs), min(ys)
    margin = 6

    w = max(xs) - xmin + margin * 2
    h = max(ys) - ymin + margin * 2

    positions = {
        c["fritzing_id"]: (
            float(c["board_xy_candidate"][0])
            - xmin + margin,
            float(c["board_xy_candidate"][1])
            - ymin + margin
        )
        for c in contacts
    }

    return w, h, positions

def make_breadboard(config, contacts):
    w, h, positions = geometry(contacts)
    root = svg_root(w, h)
    group = svg_element(root, "g", id="breadboard")

    svg_element(
        group, "rect",
        x=0.5, y=0.5,
        width=w-1, height=h-1,
        rx=1.5,
        fill="#087F83",
        stroke="#075356",
        **{"stroke-width": 0.3}
    )

    svg_text(
        group, w/2, 3,
        config["title"],
        size=2.3,
        fill="#FFFFFF",
        **{"text-anchor": "middle"}
    )

    groups = defaultdict(list)

    for c in contacts:
        fid = c["fritzing_id"]
        x, y = positions[fid]

        groups[c["reference"]].append((x, y))

        underside = c.get("layer") == "B.Cu"

        svg_element(
            group, "circle",
            id=f"{fid}pin",
            cx=x, cy=y, r=0.32,
            fill="#7BA8CE" if underside else "#D9B75F",
            stroke="#202020",
            **{"stroke-width": 0.09}
        )

    for reference, points in groups.items():
        x = sum(p[0] for p in points) / len(points)
        y = min(p[1] for p in points) - 0.9

        svg_text(
            group, x, y, reference,
            size=1.25,
            fill="#FFFFFF",
            **{"text-anchor": "middle"}
        )

    svg_text(
        group, w/2, h-1.5,
        "ENGINEERING CONTACT MAP",
        size=1.3,
        fill="#FFFFFF",
        **{"text-anchor": "middle"}
    )

    return root

def make_schematic(config, contacts):
    groups = defaultdict(list)

    for c in contacts:
        groups[c["reference"]].append(c)

    # Keep physical connector groups intact.
    # Distribute groups across two schematic columns.
    columns = [[], []]
    totals = [0, 0]

    for reference, members in groups.items():
        side = 0 if totals[0] <= totals[1] else 1
        columns[side].append((reference, members))
        totals[side] += len(members) + 2

    pitch = 2.54
    w = 170
    h = max(totals) * pitch + 18

    root = svg_root(w, h)
    group = svg_element(root, "g", id="schematic")

    svg_element(
        group, "rect",
        x=10, y=5,
        width=w-20, height=h-10,
        fill="#FFFFFF",
        stroke="#202020",
        **{"stroke-width": 0.4}
    )

    svg_text(
        group, w/2, 9,
        config["title"],
        size=3,
        fill="#202020",
        **{"text-anchor": "middle"}
    )

    for side, blocks in enumerate(columns):
        y = 15

        for reference, members in blocks:
            label_x = 14 if side == 0 else w-14
            anchor = "start" if side == 0 else "end"

            svg_text(
                group, label_x, y,
                reference,
                size=2,
                fill="#087F83",
                **{
                    "font-weight": "bold",
                    "text-anchor": anchor
                }
            )

            y += pitch

            for c in members:
                fid = c["fritzing_id"]

                outer = 0.5 if side == 0 else w-0.5
                inner = 10 if side == 0 else w-10

                svg_element(
                    group, "line",
                    id=f"{fid}pin",
                    x1=outer, y1=y,
                    x2=inner, y2=y,
                    stroke="#555555",
                    **{"stroke-width": 0.25}
                )

                svg_element(
                    group, "rect",
                    id=f"{fid}terminal",
                    x=outer-0.1, y=y-0.1,
                    width=0.2, height=0.2,
                    fill="none", stroke="none"
                )

                label = (
                    f'{c["pad_number"]} '
                    f'{pin_name(c)}'
                )

                svg_text(
                    group, label_x, y+0.55,
                    label,
                    size=1.65,
                    fill="#202020",
                    **{"text-anchor": anchor}
                )

                y += pitch

            y += pitch

    return root

def make_pcb(config, contacts):
    # Documentation only. Not a qualified footprint.
    w, h, positions = geometry(contacts)
    root = svg_root(w, h)

    silk = svg_element(root, "g", id="silkscreen")

    svg_element(
        silk, "rect",
        x=0.5, y=0.5,
        width=w-1, height=h-1,
        fill="none",
        stroke="#FFFFFF",
        **{"stroke-width": 0.2}
    )

    svg_text(
        silk, w/2, 3,
        "NOT FOR FABRICATION",
        size=1.8,
        fill="#FFFFFF",
        **{"text-anchor": "middle"}
    )

    copper = svg_element(root, "g", id="copper1")

    for c in contacts:
        fid = c["fritzing_id"]
        x, y = positions[fid]

        svg_element(
            copper, "circle",
            id=f"{fid}pad",
            cx=x, cy=y, r=0.32,
            fill="#F7BD13"
        )

    return root

def make_icon(config):
    root = svg_root(50, 30)
    group = svg_element(root, "g", id="icon")

    svg_element(
        group, "rect",
        x=1, y=1,
        width=48, height=28,
        rx=2, fill="#087F83"
    )

    name = (
        "VENTUNO Q"
        if "ventuno" in config["stem"]
        else "UNO Q"
    )

    svg_text(
        group, 25, 13,
        "ARDUINO",
        size=4, fill="#FFFFFF",
        **{"text-anchor": "middle"}
    )

    svg_text(
        group, 25, 20,
        name,
        size=5, fill="#FFFFFF",
        **{"text-anchor": "middle"}
    )

    if config["ram"]:
        svg_text(
            group, 25, 25,
            config["ram"],
            size=2.5, fill="#FFFFFF",
            **{"text-anchor": "middle"}
        )

    return root

def make_fzp(config, definition, contacts):
    module = ET.Element(
        "module",
        {
            "moduleId": config["module"],
            "fritzingVersion": "1.0.8"
        }
    )

    element(module, "version", "1")
    element(module, "author", "FCC Engineering")
    element(module, "title", config["title"])
    element(module, "label", "Arduino")
    element(module, "date", "2026-12-29")

    element(
        module, "description",
        "Manufacturer CAD-derived engineering candidate. "
        "Pinout reconciliation and independent geometry "
        "qualification remain pending. PCB documentation "
        "only. No functional SPICE simulation."
    )

    element(
        module, "url",
        "https://docs.arduino.cc/hardware/"
        + (
            "ventuno-q/"
            if "ventuno" in config["stem"]
            else "uno-q/"
        )
    )

    tags = element(module, "tags")

    for tag in (
        "Arduino", "Qwiic", "development board",
        "engineering candidate"
    ):
        element(tags, "tag", tag)

    properties = element(module, "properties")

    values = {
        "family": "Arduino Q",
        "variant": config["title"],
        "manufacturer": "Arduino",
        "type": "Development board",
        "source CAD reference": definition["source_mpn"],
        "contacts": len(contacts),
        "qualification": "Engineering candidate",
        "simulation": "Not qualified",
        "fabrication": "Not qualified"
    }

    if config["ram"]:
        values["RAM"] = config["ram"]

    for name, value in values.items():
        element(
            properties, "property", value,
            name=name
        )

    views = element(module, "views")

    view_layers = {
        "icon": ["icon"],
        "breadboard": ["breadboard"],
        "schematic": ["schematic"],
        "pcb": ["copper1", "silkscreen"]
    }

    for view, layers in view_layers.items():
        v = element(views, f"{view}View")

        ls = element(
            v, "layers",
            image=f"{view}/{config['stem']}.svg"
        )

        for layer in layers:
            element(ls, "layer", layerId=layer)

    connectors = element(module, "connectors")

    for c in contacts:
        fid = c["fritzing_id"]

        # Candidate type; not an assertion of mating gender.
        connector = element(
            connectors, "connector",
            id=fid,
            name=pin_name(c),
            type="pad"
        )

        element(
            connector, "description",
            f'{c["physical_identity"]}; '
            f'CAD net: {c.get("net") or "unassigned"}; '
            "official pinout verification pending"
        )

        cv = element(connector, "views")

        bv = element(cv, "breadboardView")
        element(
            bv, "p",
            layer="breadboard",
            svgId=f"{fid}pin"
        )

        sv = element(cv, "schematicView")
        element(
            sv, "p",
            layer="schematic",
            svgId=f"{fid}pin",
            terminalId=f"{fid}terminal"
        )

        pv = element(cv, "pcbView")
        element(
            pv, "p",
            layer="copper1",
            svgId=f"{fid}pad"
        )

    # Do not infer buses from unqualified CAD net names.
    # Do not insert fabricated SPICE models.

    return module

def validate_package(path, expected):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None

        names = z.namelist()
        assert len(names) == 5
        assert len(set(names)) == 5

        fzp_name = next(
            n for n in names if n.endswith(".fzp")
        )

        fzp = ET.fromstring(z.read(fzp_name))

        assert fzp.get("moduleId") == expected["module"]

        connectors = fzp.findall("./connectors/connector")
        assert len(connectors) == expected["count"]

        ids = [c.get("id") for c in connectors]
        assert len(ids) == len(set(ids))

        view_ids = {}

        for view in ("icon", "breadboard", "schematic", "pcb"):
            name = f"svg.{view}.{expected['stem']}.svg"
            svg = ET.fromstring(z.read(name))

            all_ids = [
                n.get("id") for n in svg.iter()
                if n.get("id")
            ]

            assert len(all_ids) == len(set(all_ids))
            view_ids[view] = set(all_ids)

        for connector in connectors:
            for view in ("breadboard", "schematic", "pcb"):
                p = connector.find(f"./views/{view}View/p")

                assert p is not None
                assert p.get("svgId") in view_ids[view]

                terminal = p.get("terminalId")

                if terminal:
                    assert terminal in view_ids[view]

        assert fzp.find("spice") is None
        assert fzp.find("buses") is None

    return True

def build(config):
    definition_path = DEFINITIONS / config["definition"]
    definition_bytes = definition_path.read_bytes()
    definition = json.loads(definition_bytes)

    contacts = prepare_contacts(definition, config)

    # Preserve numeric connector assignments across builds.
    mapping_path = OUTPUT / (
        config["stem"] + ".connector-map.json"
    )

    mapping = {
        c["physical_identity"]: c["fritzing_id"]
        for c in contacts
    }

    if mapping_path.exists():
        previous = json.loads(
            mapping_path.read_text(encoding="utf-8")
        )

        if previous != mapping:
            raise RuntimeError(
                "Connector identity change detected: "
                + config["title"]
            )

    views = {
        "icon": make_icon(config),
        "breadboard": make_breadboard(config, contacts),
        "schematic": make_schematic(config, contacts),
        "pcb": make_pcb(config, contacts)
    }

    module = make_fzp(config, definition, contacts)

    package = OUTPUT / (config["stem"] + ".fzpz")
    temporary = package.with_suffix(".partial")

    with zipfile.ZipFile(
        temporary, "w", zipfile.ZIP_DEFLATED
    ) as z:

        z.writestr(
            f"part.{config['stem']}.fzp",
            xml_bytes(module)
        )

        for view, svg in views.items():
            z.writestr(
                f"svg.{view}.{config['stem']}.svg",
                xml_bytes(svg)
            )

    validate_package(temporary, config)

    if package.exists():
        old_hash = sha(package.read_bytes())
        new_hash = sha(temporary.read_bytes())

        if old_hash != new_hash:
            stamp = datetime.now(timezone.utc).strftime(
                "%Y%m%dT%H%M%S%fZ"
            )

            backup = ROOT / "rollback" / stamp
            backup.mkdir(parents=True, exist_ok=True)

            (backup / package.name).write_bytes(
                package.read_bytes()
            )

    temporary.replace(package)

    mapping_path.write_text(
        json.dumps(mapping, indent=2),
        encoding="utf-8"
    )

    receipt = {
        "title": config["title"],
        "module_id": config["module"],
        "package": str(package),
        "sha256": sha(package.read_bytes()),
        "definition_sha256": sha(definition_bytes),
        "contacts": len(contacts),
        "archive_validation": True,
        "xml_validation": True,
        "connector_reference_validation": True,
        "runtime_qualified": False,
        "pinout_qualified": False,
        "geometry_qualified": False,
        "fabrication_qualified": False,
        "spice_qualified": False
    }

    print(
        f"PASS: {config['title']} | "
        f"{len(contacts)} contacts | "
        f"{package.stat().st_size:,} bytes"
    )

    return receipt

def main():
    results = [build(config) for config in BOARDS]

    report = {
        "generator_version": 1,
        "release_status": "engineering_candidate",
        "generated_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "packages": results,
        "total_contacts": sum(
            r["contacts"] for r in results
        ),
        "installed_library_modified": False,
        "canonical_definitions_modified": False
    }

    report_path = (
        VALIDATION / "arduino-candidate-generation.json"
    )

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print()
    print("PASS: All three candidate packages generated.")
    print("Total contacts:", report["total_contacts"])
    print("Packages:", OUTPUT)
    print("Validation:", report_path)
    print("Installed Fritzing library unchanged.")

if __name__ == "__main__":
    main()
