import sys
import pathlib
import json
import hashlib
import shutil
import zipfile
import xml.etree.ElementTree as ET

from shared_generation_engine import (
    GenerationBatch,
    svg,
    rect,
    circle,
    text,
    line,
    endpoint,
    schematic,
    pcb_documentation,
)

def jack_art(model):
    body = rect(5, 5, 20, 18, "#262626", "#111111", 1)
    body += rect(8, 4, 14, 20, "#a5a5a5", "#777777", 1)
    body += circle(15, 14, 6.5, "#b9b9b9", "#777777")
    body += circle(15, 14, 2.75, "#161616")
    body += circle(15, 14, model["center"]/2, "#c7b27d")
    return body

def jack_views(model):
    body = jack_art(model)
    body += text(3, 3, model["mpn"], 2.4)

    body += rect(25, 8, 9, 12, "#303030", "#111111")
    body += rect(34, 9, 5, 3, "#b7b7b7", "#777777")
    body += rect(34, 16, 5, 3, "#b7b7b7", "#777777")

    body += endpoint(0, 15, 14, 7, 7)
    body += endpoint(1, 43, 10.5)
    body += endpoint(2, 43, 17.5)

    body += text(32, 7, "CENTER", 1.9)
    body += text(32, 23, "SLEEVE", 1.9)

    if model["switched"]:
        body += rect(34, 25, 5, 3, "#b7b7b7", "#777777")
        body += endpoint(3, 43, 26.5)
        body += text(30, 31, "SWITCH", 1.9)

    body += text(3, 36, "Representative assembly", 2)

    return svg(48, 39, body)

def main(root):
    batch = GenerationBatch(
        root,
        'power-interfaces',
        staged=False,
        project=False
    )

    ROOT = batch.root
    OUT = batch.out
    STAGE = batch.stage
    stage = batch.stage
    BACKUP = batch.backup
    VALIDATION = batch.validation
    receipts = batch.receipts
    source_receipts = batch.source_receipts

    generate = batch.generate
    build = batch.build
    device = batch.device
    register = batch.register
    simple = batch.simple
    common_bus = batch.common_bus

    JACKS = [
        {
            "source": "samesky",
            "module": "fcc.samesky.pj_011a.system.v1",
            "manufacturer": "Same Sky",
            "mpn": "PJ-011A",
            "center": 2.0,
            "voltage": 24,
            "current": 5,
            "switched": True,
            "extra": {
                "insertion depth": "9 mm",
                "contact resistance": "30 milliohm maximum",
                "operating temperature": "-25 to +75 C",
                "mating qualification": "P1J physical fit pending"
            }
        },
        {
            "source": "tensility",
            "module": "fcc.tensility.54_00151.system.v1",
            "manufacturer": "Tensility",
            "mpn": "54-00151",
            "center": 2.1,
            "voltage": 48,
            "current": 7.5,
            "switched": False,
            "extra": {
                "jack dimensions": "5.5 x 2.1 x 17.6 mm",
                "mounting thread": "M11 x 1.0",
                "panel thickness": "1.5-4.5 mm",
                "maximum mounting torque": "0.15 Nm",
                "operating temperature": "-25 to +105 C",
                "operating current": "6 A before further thermal derating",
                "current qualification": "7.5 A maximum; 20% derating"
            }
        }
    ]

    for model in JACKS:
        pins = [
            ("DC barrel inlet", "female", "left",
             "Logical mating interface; not an electrical net."),
            ("Center contact", "male", "right",
             "Physical center conductor."),
            ("Sleeve contact", "male", "right",
             "Physical outer conductor.")
        ]

        if model["switched"]:
            pins.append(
                ("Switched contact", "male", "right",
                 "Normally closed switched terminal; state not simulated.")
            )

        props = {
            "family": "Panel Mount DC Power Jack",
            "manufacturer": model["manufacturer"],
            "part number": model["mpn"],
            "representation": "System with breakout terminals",
            "center pin": f'{model["center"]} mm',
            "rated voltage": f'{model["voltage"]} VDC',
            "maximum current": f'{model["current"]} A',
            "mounting": "Threaded panel mount",
            "internal connectivity":
                "Logical inlet does not propagate electrical nets"
        }

        props.update(model["extra"])

        receipts.append(generate({
            "module": model["module"],
            "source": model["source"],
            "title": f'{model["manufacturer"]} {model["mpn"]} (System)',
            "label": "J",
            "description":
                "Panel-mounted DC jack with a logical barrel inlet "
                "and individually accessible wiring terminals. "
                "No internal electrical simulation.",
            "tags": [
                "DC jack", "Barrel", "Panel mount",
                model["manufacturer"], model["mpn"]
            ],
            "properties": props,
            "pins": pins,
            "drawings": {
                "icon": svg(30, 28, jack_art(model)),
                "breadboard": jack_views(model),
                "schematic": schematic(
                    model["mpn"], pins, "Documentation only"
                ),
                "pcb": pcb_documentation(model["mpn"], 25, 20)
            }
        }))

    # Mean Well electrical wiring variants.
    # Individual AC and DC conductors remain independent.
    # No invented converter behavior or PE/DC-negative connection.

    for voltage, current in [(5, 6), (12, 5)]:
        mpn = f"GST60A{voltage:02d}-P1J"
        power = voltage * current

        pins = [
            ("AC L", "male", "left", "AC line conductor"),
            ("AC N", "male", "left", "AC neutral conductor"),
            ("AC PE", "male", "left", "AC protective earth"),
            ("DC +", "male", "right", "P1J center positive"),
            ("DC -", "male", "right", "P1J outer negative")
        ]

        body = rect(15, 10, 125, 50, "#282828", "#111111", 3)
        body += rect(35, 18, 85, 32, "#dddddd", "#888888", 1)
        body += text(40, 25, "MEAN WELL", 4, "#b52222")
        body += text(40, 32, mpn, 3.5)
        body += text(40, 39, f"{voltage} VDC / {current} A", 3)
        body += text(40, 46, f"{power} W", 3)

        for i, y in enumerate([20, 35, 50]):
            body += line(5, y, 15, y, "#888888", 0.8)
            body += endpoint(i, 5, y, 3, 3)
            body += text(18, y+1, pins[i][0], 2.5, "#ffffff")

        for i, y in [(3, 25), (4, 45)]:
            body += line(140, y, 153, y, "#888888", 0.8)
            body += endpoint(i, 153, y, 3, 3)
            body += text(142, y-3, pins[i][0], 2.5)

        body += text(
            15, 67, "Individual conductor breakout - diagrammatic", 2.5
        )

        icon_body = rect(2, 3, 46, 24, "#282828", "#111111", 2)
        icon_body += rect(7, 7, 36, 16, "#dddddd")
        icon_body += text(10, 13, "MEAN WELL", 3, "#b52222")
        icon_body += text(10, 19, f"{voltage} V / {current} A", 3)

        receipts.append(generate({
            "module": f"fcc.meanwell.gst60a{voltage:02d}_p1j.electrical.v1",
            "source": "meanwell",
            "title": f"Mean Well {mpn} (Electrical)",
            "label": "PS",
            "description":
                "External AC/DC power supply with individual AC and DC "
                "conductors for wiring documentation. "
                "No converter simulation. No internal electrical buses.",
            "tags": ["Mean Well", mpn, "Power supply", "AC/DC"],
            "properties": {
                "family": "Mean Well GST60A Electrical",
                "manufacturer": "Mean Well",
                "part number": mpn,
                "representation": "Electrical wiring documentation",
                "input voltage": "90-264 VAC",
                "input frequency": "47-63 Hz",
                "output voltage": f"{voltage} VDC",
                "output current": f"{current} A",
                "rated power": f"{power} W",
                "dimensions": "125 x 50 x 31.5 mm",
                "AC inlet": "IEC C14",
                "DC plug": "P1J 5.5 x 2.1 x 11 mm",
                "polarity": "Center positive",
                "protective earth": "DC negative not connected to AC FG",
                "cable length": "1000 +/-50 mm",
                "terminal artwork": "Diagrammatic conductor breakout"
            },
            "pins": pins,
            "drawings": {
                "icon": svg(50, 30, icon_body),
                "breadboard": svg(160, 72, body),
                "schematic": schematic(
                    mpn, pins, "No converter simulation"
                ),
                "pcb": pcb_documentation(mpn, 125, 50)
            }
        }))

    receipt = VALIDATION / "power-interfaces-generation.json"

    receipt.write_text(
        json.dumps({
            "generated": len(receipts),
            "components": receipts,
            "deferred": [
                {
                    "part": "Pololu 4944",
                    "reason": "Exact physical pin order and geometry pending"
                },
                {
                    "part": "Eaton P006-006",
                    "reason": "Manufacturer source returned HTTP 403"
                },
                {
                    "part": "Standalone jack electrical variants",
                    "reason": "Switch topology and physical terminal mapping qualification"
                }
            ]
        }, indent=2),
        encoding="utf-8"
    )

    print("Generated:", len(receipts))
    print("Receipt:", receipt)

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
