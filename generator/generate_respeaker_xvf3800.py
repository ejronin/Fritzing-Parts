from pathlib import Path
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET
import hashlib
import zipfile
import json

root = Path(r"D:\Engineering\Fritzing-References")
source = root / "final-hardware"
stage = root / "qualified-candidates"
stage.mkdir(parents=True, exist_ok=True)

module = "fcc.seeed.respeaker_xvf3800.system.v1"
slug = module.replace(".", "_")

url = "https://wiki.seeedstudio.com/respeaker_xvf3800_introduction/"

drawing = source / "Seeed-XVF3800-mechanical.pdf"
documentation = source / "Seeed-XVF3800.html"

assert drawing.is_file()
assert documentation.is_file()

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def svg(w, h, layer, body):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{w}mm" height="{h}mm" '
        f'viewBox="0 0 {w} {h}">'
        f'<g id="{layer}">{body}</g></svg>'
    )

def rect(x,y,w,h,fill,extra=""):
    return (
        f'<rect x="{x}" y="{y}" width="{w}" '
        f'height="{h}" fill="{fill}" {extra}/>'
    )

def circle(x,y,r,fill,extra=""):
    return (
        f'<circle cx="{x}" cy="{y}" r="{r}" '
        f'fill="{fill}" {extra}/>'
    )

def line(x1,y1,x2,y2,extra=""):
    return (
        f'<line x1="{x1}" y1="{y1}" '
        f'x2="{x2}" y2="{y2}" '
        f'stroke="#222222" stroke-width="0.35" {extra}/>'
    )

def text(x,y,value,size=2.5,color="#ffffff"):
    return (
        f'<text x="{x}" y="{y}" font-family="sans-serif" '
        f'font-size="{size}" text-anchor="middle" '
        f'fill="{color}">{escape(value)}</text>'
    )

def terminal(i,x,y):
    return circle(
        x,y,0.05,"none",
        f'id="connector{i}terminal"'
    )

# External system interfaces.
# Each connector represents a complete cable interface,
# not an individual electrical conductor.
ports = [
    ("USB-C", "USB power and USB Audio Class 2.0"),
    ("AUX", "3.5 mm headphone audio output"),
    ("Speaker", "Amplified speaker output, 5 W / 4 ohm")
]

# Board diameter and microphone spacing follow
# the official mechanical drawing.
bb = circle(50,50,49.8,"#22282b",
            'stroke="#111111" stroke-width="0.4"')

# Four microphones, 66 mm opposing-center spacing.
for x,y in [(17,50),(83,50),(50,17),(50,83)]:
    bb += rect(x-2.5,y-2,5,4,"#b7b9b7",'rx="0.4"')
    bb += circle(x,y,0.65,"#171717")

# Mounting hole centers from mechanical drawing.
for x,y in [(28.645,25.5),(71.355,25.5),(50,84)]:
    bb += circle(x,y,1.5,"#dddddd",
                 'stroke="#a6a6a6" stroke-width="0.3"')

# Representative component artwork.
bb += rect(40,40,20,20,"#101214",'rx="0.5"')
bb += text(50,49,"XMOS",3.5)
bb += text(50,54,"XVF3800",2.7)

for x,y in [(34,38),(63,38),(34,62),(63,62)]:
    bb += rect(x,y,4,3,"#171717")

# Representative interface locations.
# These are logical connection points for cable wiring.
positions = [(7,35),(7,48),(7,61)]

for i,((name,description),(x,y)) in enumerate(
    zip(ports,positions)
):
    bb += rect(x-4,y-4,8,8,"#bfc3c6",'rx="0.6"')
    bb += rect(x-4,y-2.4,2,4.8,"#202020")
    bb += circle(x-4,y,0.8,"#d7ad49",
                 f'id="connector{i}pin"')
    bb += terminal(i,x-4,y)
    bb += text(x+9,y+1,name,2.1)

# Representative status LEDs.
for x in (40,45,50,55,60):
    bb += rect(x-1,71,2,2,"#c6c8c3",'rx="0.2"')

bb += text(50,8,"reSpeaker",4)
bb += text(50,94,"USB 4-MIC ARRAY",3)

breadboard = svg(100,100,"breadboard",bb)
icon = svg(100,100,"icon",bb)

# Schematic system block.
sch = rect(
    10,3,45,34,"#ffffff",
    'stroke="#222222" stroke-width="0.4"'
)

sch += text(32.5,8,"Seeed reSpeaker",3,"#222222")
sch += text(32.5,12,"XVF3800",3,"#222222")

for i,(name,description) in enumerate(ports):
    y = 17 + i*7.62

    sch += line(2.54,y,10,y,
                f'id="connector{i}pin"')
    sch += terminal(i,2.54,y)

    sch += (
        f'<text x="12" y="{y+1}" '
        'font-family="sans-serif" font-size="2.5" '
        f'fill="#222222">{escape(name)}</text>'
    )

schematic = svg(60,40,"schematic",sch)

# PCB view is a mechanical outline only.
# No fabricated copper pads or drill definitions.
pcb_body = circle(
    50,50,49.8,"none",
    'stroke="#ffffff" stroke-width="0.3"'
)

pcb_body += text(50,47,"reSpeaker XVF3800",4)
pcb_body += text(50,53,"100 mm diameter",3)

pcb = svg(100,100,"silkscreen",pcb_body)

part = ET.Element("module",{
    "moduleId":module,
    "fritzingVersion":"1.0.8"
})

for key,value in {
    "version":"1",
    "author":"Fritzing-Parts",
    "title":"Seeed reSpeaker XVF3800 USB 4-Mic Array",
    "label":"MIC",
    "description":(
        "Four-microphone circular USB audio array "
        "without the optional XIAO module. "
        "System wiring component."
    ),
    "url":url
}.items():
    ET.SubElement(part,key).text = value

tags = ET.SubElement(part,"tags")

for tag in (
    "Seeed","reSpeaker","XVF3800",
    "microphone","USB audio","XMOS"
):
    ET.SubElement(tags,"tag").text = tag

props = ET.SubElement(part,"properties")

properties = {
    "family":"USB microphone array",
    "manufacturer":"Seeed Studio",
    "part number":"101991441",
    "processor":"XMOS XVF3800",
    "microphones":"4",
    "board diameter":"100 mm",
    "PCB thickness":"1.2 mm",
    "microphone spacing":"66 mm",
    "USB interface":"USB Audio Class 2.0",
    "power input":"USB-C",
    "audio output":"3.5 mm AUX",
    "speaker output":"5 W / 4 ohm",
    "embedded interfaces":"I2C and I2S",
    "default firmware":"USB",
    "optional XIAO":"Not installed",
    "acoustic coverage":"360 degrees",
    "manufacturer capture range":"Up to 5 m",
    "audio processing":"AEC, AGC, VAD, DoA, beamforming",
    "noise processing":"Noise suppression and dereverberation",
    "component type":"System wiring",
    "connector representation":"Complete cable interfaces",
    "SPICE":"Not included"
}

for key,value in properties.items():
    ET.SubElement(
        props,"property",{"name":key}
    ).text = value

views = ET.SubElement(part,"views")

for view,layers in {
    "icon":["icon"],
    "breadboard":["breadboard"],
    "schematic":["schematic"],
    "pcb":["silkscreen"]
}.items():
    v = ET.SubElement(views,view+"View")
    ls = ET.SubElement(v,"layers",{
        "image":f"{view}/{slug}.svg"
    })

    for layer in layers:
        ET.SubElement(ls,"layer",{"layerId":layer})

connectors = ET.SubElement(part,"connectors")

for i,(name,description) in enumerate(ports):
    cid = f"connector{i}"

    c = ET.SubElement(connectors,"connector",{
        "id":cid,
        "name":name,
        "type":"female"
    })

    ET.SubElement(c,"description").text = description

    cv = ET.SubElement(c,"views")

    for view in ("breadboard","schematic"):
        v = ET.SubElement(cv,view+"View")

        ET.SubElement(v,"p",{
            "layer":view,
            "svgId":cid+"pin",
            "terminalId":cid+"terminal"
        })

ET.indent(part)

members = {
    f"part.{slug}.fzp":ET.tostring(
        part,encoding="utf-8",xml_declaration=True
    ),
    f"svg.breadboard.{slug}.svg":breadboard.encode(),
    f"svg.schematic.{slug}.svg":schematic.encode(),
    f"svg.pcb.{slug}.svg":pcb.encode(),
    f"svg.icon.{slug}.svg":icon.encode()
}

# Structural and geometry validation.
assert len(connectors) == 3

for view in ("breadboard","schematic","pcb","icon"):
    image = ET.fromstring(
        members[f"svg.{view}.{slug}.svg"]
    )

    ids = [
        e.get("id") for e in image.iter()
        if e.get("id")
    ]

    assert len(ids) == len(set(ids))

    for c in connectors:
        for p in c.findall(f"./views/{view}View/p"):
            assert p.get("svgId") in ids

            if p.get("terminalId"):
                assert p.get("terminalId") in ids

    if view in ("breadboard","pcb","icon"):
        assert image.get("width") == "100mm"
        assert image.get("height") == "100mm"

assert 'id="copper0"' not in pcb
assert 'id="copper1"' not in pcb

target = stage / f"{module}.fzpz"

with zipfile.ZipFile(target,"w") as z:
    for name,content in sorted(members.items()):
        info = zipfile.ZipInfo(name,(2020,1,1,0,0,0))
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info,content)

with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    assert len(z.namelist()) == 5

report = {
    "module_id":module,
    "manufacturer":"Seeed Studio",
    "part_number":"101991441",
    "source_url":url,
    "documentation_sha256":sha(documentation),
    "mechanical_drawing_sha256":sha(drawing),
    "package":str(target),
    "package_sha256":sha(target),
    "board_diameter_mm":100,
    "board_thickness_mm":1.2,
    "microphone_spacing_mm":66,
    "logical_connectors":[p[0] for p in ports],
    "artwork":"Representative component and port placement",
    "pcb":"Mechanical outline only",
    "spice":False,
    "runtime_test":"Pending",
    "status":"STRUCTURAL_PASS"
}

(stage / f"{module}.json").write_text(
    json.dumps(report,indent=2),
    encoding="utf-8"
)

print("PASS: Four component views")
print("PASS: 100 mm board diameter")
print("PASS: Three logical interfaces")
print("PASS: SVG connector references")
print("PASS: No fabricated PCB copper")
print("PASS: Package integrity")
print("PACKAGE:",target)
print("SHA256:",report["package_sha256"])
