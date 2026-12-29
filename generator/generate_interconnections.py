import sys
import pathlib
import json
import hashlib
import shutil
import zipfile
import xml.etree.ElementTree as ET

from shared_generation_engine import (
    GenerationBatch,
    rect,
    circle,
    text,
    line,
    pin,
)

def main(root):
    batch = GenerationBatch(
        root,
        'interconnections',
        staged=True,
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

    for count in (2, 3, 4, 5, 10):
        pitch = 2.0
        width = count * pitch + 6
        height = 13

        art = rect(
            2, 2, width-4, 9,
            "#eeeeea", "#aaaaaa", 0.5
        )

        art += rect(
            3, 4, width-6, 5,
            "#c9c9c4", "#999999", 0.3
        )

        pins = []
        positions = []

        for i in range(count):
            x = 4 + i*pitch

            art += rect(
                x-0.45, 5, 0.9, 3,
                "#c2a45c", "#88713e"
            )

            art += text(
                x-0.4, 3.5, str(i+1), 1.0
            )

            pins.append(
                pin(
                    f"Pin {i+1}",
                    "male",
                    "left" if i < (count+1)//2 else "right"
                )
            )

            positions.append((x, 6.5, 1.2, 2.2))

        build(
            f"ph_header_{count}p",
            f"PH-Compatible Header - {count} Position",
            "PH 2.0 mm Connectors",
            pins, art, positions, width, height,
            {
                "contact count": str(count),
                "nominal pitch": "2.0 mm",
                "connector style": "Shrouded wire-to-board",
                "orientation": "Diagrammatic front view",
                "contact topology": "Independent contacts",
                "manufacturer": "Generic PH-compatible"
            }
        )

    # -----------------------------------------------------
    # Matching PH cable assemblies.
    # Each end is one logical interface.
    # No internal electrical buses.
    # -----------------------------------------------------

    for count in (2, 3, 4, 5, 10):
        width = 80
        height = max(16, count*2+6)
        center = height/2

        art = ""

        colors = [
            "#b52e2e", "#222222", "#e1ac24",
            "#3979b8", "#358d55", "#eeeeee",
            "#884da3", "#d97827", "#777777",
            "#79543c"
        ]

        for i in range(count):
            y = center + (i-(count-1)/2)*1.5

            art += line(
                14, y, 66, y,
                colors[i], 0.9
            )

        plug_height = count*2+2

        for x in (3, 66):
            art += rect(
                x, center-plug_height/2,
                11, plug_height,
                "#eeeeea", "#aaaaaa", 0.5
            )

        positions = [
            (6, center, 4, plug_height-2),
            (74, center, 4, plug_height-2)
        ]

        pins = [
            pin(
                "End A", "female", "left",
                "Logical connector assembly"
            ),
            pin(
                "End B", "female", "right",
                "Logical connector assembly"
            )
        ]

        build(
            f"ph_cable_{count}p",
            f"PH-Compatible Cable - {count} Position",
            "PH Cable Assemblies",
            pins, art, positions, width, height,
            {
                "nominal pitch": "2.0 mm",
                "conductors": str(count),
                "representation": "Logical cable",
                "pin mapping": "Not electrically modeled",
                "wire colors": "Illustrative only",
                "cable length": "Diagrammatic"
            },
            label="W"
        )

    # -----------------------------------------------------
    # Four-port Qwiic-compatible passive distribution hub.
    # System version: one logical endpoint per socket.
    # Electrical version: independent VCC/GND/SDA/SCL buses.
    # -----------------------------------------------------

    for electrical in (False, True):
        width, height = 36, 36

        art = rect(
            3, 3, 30, 30,
            "#b82732", "#801e25", 1
        )

        for x, y in (
            (5, 5), (31, 5),
            (5, 31), (31, 31)
        ):
            art += circle(
                x, y, 1.2,
                "#eeeeee", "#c5a54c"
            )

        art += text(
            11, 16, "I2C HUB", 2.5, "#ffffff"
        )

        art += text(
            9, 20, "PASSIVE", 2.0, "#ffffff"
        )

        pins = []
        positions = []
        buses = {}

        ports = [
            (11, 6),
            (25, 6),
            (11, 30),
            (25, 30)
        ]

        signals = ["GND", "3.3V", "SDA", "SCL"]

        for port_index, (x, y) in enumerate(ports):
            art += rect(
                x-4, y-2.5, 8, 5,
                "#eeeeea", "#aaaaaa", 0.4
            )

            for k in range(4):
                px = x + (k-1.5)*1.0

                art += rect(
                    px-0.2, y-1, 0.4, 2,
                    "#c6a14d"
                )

                if electrical:
                    idx = len(pins)
                    signal = signals[k]

                    pins.append(
                        pin(
                            f"P{port_index+1} {signal}",
                            "female",
                            "left" if port_index < 2 else "right"
                        )
                    )

                    positions.append(
                        (px, y, 0.7, 2.2)
                    )

                    buses.setdefault(
                        signal.replace(".", "_"), []
                    ).append(idx)

            if not electrical:
                pins.append(
                    pin(
                        f"Qwiic {port_index+1}",
                        "female",
                        "left" if port_index < 2 else "right"
                    )
                )

                positions.append((x, y, 7, 4))

        suffix = "electrical" if electrical else "system"

        build(
            f"qwiic_hub_4_{suffix}",
            f"Qwiic-Compatible Passive Hub - 4 Port ({suffix.title()})",
            "Qwiic Distribution",
            pins, art, positions, width, height,
            {
                "port count": "4",
                "interface": "I2C, 3.3 V",
                "nominal connector pitch": "1.0 mm",
                "representation":
                    "Electrical wiring documentation"
                    if electrical else "Logical system",
                "topology":
                    "Four independent common signal buses"
                    if electrical else "Logical ports only",
                "address isolation": "None",
                "pull-up resistors": "Not modeled",
                "active circuitry": "None"
            },
            buses=buses if electrical else None
        )

    # -----------------------------------------------------
    # GPIO ribbon cables.
    # Generic straight-through logical assemblies.
    # -----------------------------------------------------

    for count in (6, 10, 14, 18, 40):
        width = 90
        height = max(22, count*0.75+8)
        center = height/2
        ribbon_height = count*0.55

        art = rect(
            16, center-ribbon_height/2,
            58, ribbon_height,
            "#bdbdbd", "#888888"
        )

        for i in range(count):
            y = (
                center-ribbon_height/2
                + (i+0.5)*ribbon_height/count
            )

            art += line(
                16, y, 74, y,
                "#bd3030" if i == 0 else "#999999",
                0.2
            )

        connector_height = ribbon_height+5

        for x in (3, 74):
            art += rect(
                x, center-connector_height/2,
                13, connector_height,
                "#252525", "#111111", 0.7
            )

        pins = [
            pin(
                "IDC End A", "female", "left",
                "Logical ribbon connector"
            ),
            pin(
                "IDC End B", "female", "right",
                "Logical ribbon connector"
            )
        ]

        positions = [
            (8, center, 8, connector_height-2),
            (82, center, 8, connector_height-2)
        ]

        build(
            f"idc_ribbon_{count}p",
            f"IDC GPIO Ribbon Cable - {count} Position",
            "GPIO Ribbon Cables",
            pins, art, positions, width, height,
            {
                "conductors": str(count),
                "connector arrangement": f"2 x {count//2}",
                "nominal pitch": "2.54 mm",
                "representation": "Logical cable",
                "pin mapping": "Not electrically modeled",
                "cable length": "Diagrammatic",
                "mating compatibility":
                    "Verify connector pitch and keying"
            },
            label="W"
        )

    # -----------------------------------------------------
    # Promote only fully generated packages.
    # Preserve existing identities and rollback copies.
    # -----------------------------------------------------

    if len(receipts) != 17:
        raise RuntimeError(
            f"Unexpected batch count: {len(receipts)}"
        )

    modules = [r["moduleId"] for r in receipts]

    if len(modules) != len(set(modules)):
        raise RuntimeError("Duplicate module identities.")

    for result in receipts:
        candidate = STAGE / result["package"]
        target = OUT / result["package"]

        if target.exists():
            if target.read_bytes() == candidate.read_bytes():
                result["status"] = "UNCHANGED"
                continue

            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, BACKUP / target.name)

        temp = target.with_suffix(".publish.tmp")
        shutil.copy2(candidate, temp)
        temp.replace(target)

        result["status"] = "READY"

    receipt = VALIDATION / "interconnections-generation.json"

    receipt.write_text(
        json.dumps({
            "generated": len(receipts),
            "components": receipts,
            "structural_validation": "PASS",
            "runtime_validation": "PENDING",
            "manufacturer_qualification": "GENERIC",
            "fabrication_qualification": "NOT APPLICABLE"
        }, indent=2),
        encoding="utf-8"
    )

    shutil.rmtree(STAGE)

    print("PASS: Generated", len(receipts), "components.")
    print("Receipt:", receipt)

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
