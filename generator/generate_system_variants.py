from pathlib import Path
from collections import defaultdict
from copy import deepcopy
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import re
import sys

ROOT = Path(sys.argv[1])
INSTALLED = Path(sys.argv[2])
OUT = ROOT / "parts" / "system-candidates"
OUT.mkdir(parents=True, exist_ok=True)

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

RULES = {
    "uno_q": {
        "JUSB1": ("USB-C", 24),
        "QWIIC1": ("Qwiic", 4),
        "JMEDIA1": ("Media expansion", 60),
        "JMISC1": ("Miscellaneous expansion", 60)
    },
    "ventuno_q": {
        "J1": ("USB-C", 24),
        "J2": ("Ethernet", 17),
        "J3_1": ("Camera 1", 22),
        "J3_2": ("Camera 2", 22),
        "J3_3": ("Camera 3", 22),
        "J4": ("HDMI", 19),
        "J5": ("DC power", 3),
        "J10": ("M.2", 67),
        "J13": ("Qwiic", 4),
        "JFAN": ("Fan", 4),
        "JMEDIA": ("Media expansion", 60),
        "JMISC": ("Miscellaneous expansion", 60),
        "JOMEGA": ("Omega expansion", 100)
    },
    "as7343": {
        "J1": ("Qwiic 1", 4),
        "J2": ("Qwiic 2", 4)
    },
    "veml7700": {
        "J5": ("Qwiic 1", 4),
        "J3": ("Qwiic 2", 4)
    }
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def svg_element(parent, tag, **attrs):
    return ET.SubElement(
        parent, f"{{{NS}}}{tag}",
        {k: str(v) for k, v in attrs.items()}
    )

def text(parent, x, y, value, size=10, color="#222222"):
    node = svg_element(parent, "text", x=x, y=y,
                       fill=color, **{"font-size": size,
                       "font-family": "Arial"})
    node.text = value
    return node

def svg_root(w, h):
    return ET.Element(f"{{{NS}}}svg", {
        "width": f"{w / 10}mm",
        "height": f"{h / 10}mm",
        "viewBox": f"0 0 {w} {h}"
    })

def property_set(part, name, value):
    properties = part.find("properties")
    if properties is None:
        properties = ET.SubElement(part, "properties")

    matches = properties.findall("property")
    for node in matches:
        if node.get("name") == name:
            node.text = value
            return

    ET.SubElement(properties, "property",
                  {"name": name}).text = value

def resolve_svg(fzp, reference):
    filename = Path(reference).name
    candidates = [
        fzp.parent / reference,
        fzp.parent / filename,
        fzp.parent / "svg" / reference
    ]

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    matches = list(fzp.parent.rglob(filename))

    if not matches:
        matches = list(INSTALLED.rglob(filename))

    if len(matches) == 1:
        return matches[0]

    if matches and len({sha(p) for p in matches}) == 1:
        return matches[0]

    raise RuntimeError(
        f"Missing or ambiguous SVG: {reference}"
    )

def serialize(node):
    return ET.tostring(node, encoding="utf-8",
                       xml_declaration=True)

def connector_group(connector, sensor):
    if sensor:
        source = connector.get("name", "")
    else:
        source = connector.findtext("description", "")

    return source.split(";")[0].split(".")[0]

def find_rule(module):
    module_rules = {
        "fcc.arduino.uno_q.2gb.v1": "uno_q",
        "fcc.arduino.uno_q.4gb.v1": "uno_q",
        "fcc.arduino.ventuno_q.v1": "ventuno_q",
        "fcc.fcc_as7343_qwiic.v1": "as7343",
        "fcc.fcc_veml7700_qwiic.v1": "veml7700"
    }

    return module_rules.get(module)


def generate(fzp):
    original = ET.parse(fzp).getroot()
    module = original.get("moduleId", "")
    rule = find_rule(module)

    if not rule or ".system." in module:
        return None

    source_hash = sha(fzp)
    part = deepcopy(original)
    title = original.findtext("title")
    stem = fzp.stem + "_system"

    new_module = module.removesuffix(".v1") + ".system.v1"
    part.set("moduleId", new_module)
    part.find("title").text = title + " (System)"

    groups = defaultdict(list)
    original_connectors = original.findall("connectors/connector")

    for connector in original_connectors:
        key = connector_group(
            connector, rule in ("as7343", "veml7700")
        )
        groups[key].append(connector)

    mapping = RULES[rule]

    for key, (_, expected) in mapping.items():
        actual = len(groups[key])
        if actual != expected:
            raise RuntimeError(
                f"{title}: {key}: expected {expected}, got {actual}"
            )

    collapsed = {
        c.get("id")
        for key in mapping
        for c in groups[key]
    }

    retained = [
        c for c in original_connectors
        if c.get("id") not in collapsed
    ]

    bread_ref = original.find(
        "views/breadboardView/layers"
    ).get("image")

    icon_ref = original.find(
        "views/iconView/layers"
    ).get("image")

    bread_path = resolve_svg(fzp, bread_ref)
    icon_path = resolve_svg(fzp, icon_ref)

    bread = ET.parse(bread_path).getroot()
    icon = ET.parse(icon_path).getroot()

    bread_ids = {
        n.get("id"): n for n in bread.iter()
        if n.get("id")
    }

    connectors = part.find("connectors")
    connectors.clear()

    endpoints = []

    for connector in retained:
        endpoints.append({
            "id": connector.get("id"),
            "name": connector.get("name"),
            "type": connector.get("type", "female"),
            "description": connector.findtext("description", ""),
            "original": [connector.get("id")],
            "logical": False,
            "breadboard": deepcopy(
                connector.find("views/breadboardView/p")
            )
        })

    for index, (key, (name, _)) in enumerate(mapping.items()):
        members = groups[key]
        anchor = members[0].find("views/breadboardView/p")
        anchor_id = anchor.get("svgId")

        if anchor_id not in bread_ids:
            raise RuntimeError(f"Missing anchor: {anchor_id}")

        new_id = f"connector{10000 + index}"

        endpoints.append({
            "id": new_id,
            "name": name,
            "type": "female",
            "description": (
                f"Logical cable interface {key}; "
                "not an electrical net"
            ),
            "original": [c.get("id") for c in members],
            "logical": True,
            "breadboard": deepcopy(anchor)
        })

    # Preserve the original physical artwork.
    # Only the selected anchor remains wireable for each group.

    active_svg_ids = {
        e["breadboard"].get("svgId")
        for e in endpoints
    }

    for connector in original_connectors:
        p = connector.find("views/breadboardView/p")
        if p is None:
            continue

        sid = p.get("svgId")

        if sid not in active_svg_ids and sid in bread_ids:
            bread_ids[sid].set("id", "artwork_" + sid)

    # Compact schematic, with separate logical interface labels.
    count = len(endpoints)
    rows = (count + 1) // 2
    height = max(160, 100 + rows * 20)
    width = 720

    schematic = svg_root(width, height)
    sg = svg_element(schematic, "g", id="schematic")

    svg_element(sg, "rect", x=50, y=20,
                width=620, height=height-40,
                fill="#ffffff", stroke="#222222",
                **{"stroke-width": 2})

    text(sg, 65, 42, title + " (System)", 14)
    text(sg, 65, 58, "Documentation only", 10)

    for index, endpoint in enumerate(endpoints):
        cid = endpoint["id"]
        left = index < rows
        row = index if left else index - rows
        y = 80 + row * 20
        x = 15 if left else 705
        inner = 50 if left else 670

        color = "#176e91" if endpoint["logical"] else "#222222"

        svg_element(sg, "line", x1=x, y1=y,
                    x2=inner, y2=y,
                    id=cid+"pin", stroke=color,
                    **{"stroke-width": 2})

        svg_element(sg, "rect", x=x-0.5, y=y-0.5,
                    width=1, height=1,
                    id=cid+"terminal", fill="none")

        label = text(
            sg, 58 if left else 662, y+4,
            endpoint["name"], 10, color
        )

        if not left:
            label.set("text-anchor", "end")

        connector = ET.SubElement(connectors, "connector", {
            "id": cid,
            "name": endpoint["name"],
            "type": endpoint["type"]
        })

        ET.SubElement(connector, "description").text = (
            endpoint["description"]
        )

        cv = ET.SubElement(connector, "views")
        bv = ET.SubElement(cv, "breadboardView")
        bv.append(endpoint["breadboard"])

        sv = ET.SubElement(cv, "schematicView")
        ET.SubElement(sv, "p", {
            "layer": "schematic",
            "svgId": cid+"pin",
            "terminalId": cid+"terminal"
        })

    # Documentation-only PCB representation.
    pcb = svg_root(500, 180)
    silk = svg_element(pcb, "g", id="silkscreen")

    svg_element(silk, "rect", x=5, y=5,
                width=490, height=170,
                fill="none", stroke="#ffffff")

    text(silk, 15, 35, title, 14, "#ffffff")
    text(silk, 15, 55, "SYSTEM ONLY - NO PCB", 12, "#ffffff")

    views = part.find("views")
    views.clear()

    artwork = {
        "icon": icon,
        "breadboard": bread,
        "schematic": schematic,
        "pcb": pcb
    }

    for view in artwork:
        node = ET.SubElement(views, view+"View")
        layers = ET.SubElement(node, "layers", {
            "image": f"{view}/{stem}_{view}.svg"
        })
        ET.SubElement(layers, "layer", {
            "layerId": "silkscreen" if view == "pcb" else view
        })

    # Remove simulation and internal electrical buses.
    for child in list(part):
        tag = child.tag.lower()
        if "spice" in tag or "simulation" in tag or tag == "buses":
            part.remove(child)

    description = part.find("description")
    if description is None:
        description = ET.SubElement(part, "description")

    description.text = (
        "System-level documentation variant derived from "
        + module + ". Logical cable endpoints are not "
        "electrical nets. No SPICE or PCB fabrication."
    )

    for name, value in {
        "variant": title + " System",
        "representation": "System-level",
        "simulation": "Not applicable",
        "simulation scope": "None",
        "fabrication": "Not applicable",
        "qualification": "Structural candidate",
        "contacts": str(len(endpoints)),
        "source module": module,
        "source sha256": source_hash
    }.items():
        property_set(part, name, value)

    # Validate connector references.
    for view in ("breadboard", "schematic"):
        ids = [
            n.get("id") for n in artwork[view].iter()
            if n.get("id")
        ]

        assert len(ids) == len(set(ids)), (
            f"{title}: duplicate SVG IDs in {view}"
        )

        for connector in connectors:
            p = connector.find(f"views/{view}View/p")
            assert p.get("svgId") in ids

            terminal = p.get("terminalId")
            if terminal:
                assert terminal in ids

    mapped = [
        original_id
        for endpoint in endpoints
        for original_id in endpoint["original"]
    ]

    assert len(mapped) == len(set(mapped))
    assert set(mapped) == {
        c.get("id") for c in original_connectors
    }

    package = OUT / f"{stem}.fzpz"
    temporary = package.with_suffix(".tmp")

    with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
        archive.writestr(f"part.{stem}.fzp", serialize(part))

        for view, svg in artwork.items():
            archive.writestr(
                f"svg.{view}.{stem}_{view}.svg",
                serialize(svg)
            )

    with ZipFile(temporary) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == 5

    assert sha(fzp) == source_hash

    temporary.replace(package)

    return {
        "title": title,
        "source_module": module,
        "system_module": new_module,
        "original_contacts": len(original_connectors),
        "system_endpoints": len(endpoints),
        "logical_interfaces": len(mapping),
        "package": str(package),
        "sha256": sha(package),
        "mapping": [
            {k: v for k, v in e.items() if k != "breadboard"}
            for e in endpoints
        ],
        "structural_validation": "PASS",
        "runtime_validation": "PENDING"
    }

expected = {
    "fcc.arduino.uno_q.2gb.v1",
    "fcc.arduino.uno_q.4gb.v1",
    "fcc.arduino.ventuno_q.v1",
    "fcc.fcc_as7343_qwiic.v1",
    "fcc.fcc_veml7700_qwiic.v1"
}

sources = {}

for fzp in INSTALLED.rglob("*.fzp"):
    module = ET.parse(fzp).getroot().get("moduleId")

    if module in expected:
        if module in sources:
            raise RuntimeError(f"Duplicate source: {module}")
        sources[module] = fzp

assert set(sources) == expected, "Missing source components"

results = []

for module in sorted(sources):
    result = generate(sources[module])
    results.append(result)

    print(
        f'PASS: {result["title"]}: '
        f'{result["original_contacts"]} contacts -> '
        f'{result["system_endpoints"]} endpoints; '
        f'{result["logical_interfaces"]} logical interfaces'
    )

receipt = ROOT / "validation" / "system-variants.json"
receipt.parent.mkdir(parents=True, exist_ok=True)

receipt.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

print("\nPASS: Five system candidates generated.")
print(f"Receipt: {receipt}")

