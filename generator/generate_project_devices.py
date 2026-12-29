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
    board,
    chip,
    terminal_row,
)

def main(root):
    batch = GenerationBatch(
        root,
        'project-devices',
        staged=True,
        project=True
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

    w, h = 86.5, 86.5

    art = rect(
        0.5, 0.5, 85.5, 85.5,
        "#292929", "#111111", 1
    )

    art += rect(
        7, 7, 72.5, 58,
        "#151d26", "#555555", 0.5
    )

    art += text(
        18, 29, "ESP32-P4", 5, "#eeeeee"
    )

    art += text(
        18, 36, "TOUCH PANEL", 3, "#aaaaaa"
    )

    art += text(
        18, 43, "720 x 720", 3, "#aaaaaa"
    )

    names = [
        "DC V+", "DC GND",
        "RS485 A", "RS485 B",
        "Relay 1 COM", "Relay 1 NO",
        "Relay 2 COM", "Relay 2 NO"
    ]

    extra, pins, positions = terminal_row(names, w, 77)
    art += extra

    device(
        "waveshare",
        "esp32_p4_86_panel_2ro_functional",
        "Waveshare ESP32-P4-86-Panel-ETH-2RO",
        "Embedded Touch Controllers",
        art, pins, positions, w, h,
        {
            "BOM supply range": "6-30 V DC",
            "project supply": "12 V DC",
            "display": "4 inch, 720 x 720",
            "BOM enclosure class": "86.5 x 86.5 mm",
            "RS485": "Functional interface",
            "relay count": "2",
            "relay terminal coverage": "COM and NO only",
            "interface coverage": "Project-used subset only",
            "relay 1 project function": "Pump",
            "relay 2 project function": "Lighting"
        }
    )

    # =====================================================
    # HydroHerb: DFRobot FIT0563 test pump
    # =====================================================

    w, h = 65, 40

    art = rect(
        12, 9, 36, 22,
        "#666666", "#333333", 3
    )

    art += circle(
        16, 20, 12,
        "#444444", "#222222"
    )

    art += circle(
        16, 20, 7,
        "#777777", "#333333"
    )

    art += rect(
        1, 17, 9, 6,
        "#777777", "#333333"
    )

    art += rect(
        13, 1, 6, 9,
        "#777777", "#333333"
    )

    art += line(48, 16, 61, 16, "#bb3333", 1)
    art += line(48, 24, 61, 24, "#222222", 1)

    device(
        "dfrobot",
        "fit0563_functional",
        "DFRobot FIT0563 DC Pump",
        "Fluid Handling",
        art,
        [("V+", "right"), ("GND", "right")],
        [(61, 16, 2, 2), (61, 24, 2, 2)],
        w, h,
        {
            "BOM supply range": "6-18 V DC",
            "BOM current range": "65-500 mA",
            "project role": "Test pump; final selection pending",
            "hydraulic interfaces": "Artwork only",
            "motor model": "Not supplied"
        },
        label="P"
    )

    # =====================================================
    # HydroHerb: JXCT hydrostatic level sensor
    # =====================================================

    w, h = 35, 90

    art = rect(
        12, 33, 11, 48,
        "#aaaaaa", "#555555", 2
    )

    art += rect(
        13, 74, 9, 10,
        "#777777", "#444444", 1
    )

    for x in (15, 18, 21):
        art += circle(x, 78, 0.7, "#222222")

    art += line(
        17.5, 33, 17.5, 14,
        "#333333", 2
    )

    names = ["V+", "GND", "RS485 A", "RS485 B"]

    extra, pins, positions = terminal_row(names, w, 5)
    art += extra

    for x, y, pw, ph in positions:
        art += line(17.5, 14, x, y, "#555555", 0.5)

    device(
        "jxct",
        "jxbs_3001_level_functional",
        "JXCT JXBS-3001-Level RS485 Sensor",
        "Liquid Level Sensors",
        art, pins, positions, w, h,
        {
            "BOM measuring range": "0-1 m",
            "BOM supply range": "9-24 V DC",
            "communication": "RS485 Modbus RTU",
            "BOM ingress rating": "IP68",
            "cable": "Factory vented cable",
            "cable length": "Source discrepancy unresolved",
            "wire colors": "Not assigned",
            "current rating": "Unpublished in recovered BOM"
        }
    )

    # =====================================================
    # HydroHerb: LightingWill LED strip segment
    # =====================================================

    w, h = 300, 6

    art = rect(
        0.2, 0.2, 299.6, 5.6,
        "#eeeeea", "#aaaaaa", 0.2
    )

    for i in range(36):
        x = 5+i*(290/36)

        art += rect(
            x, 1.2, 3.2, 3.2,
            "#fafafa", "#999999", 0.2
        )

        art += rect(
            x+0.5, 1.7, 2.2, 2.2,
            "#e8cb55"
        )

    for x in range(50, 300, 50):
        art += line(x, 0.5, x, 5.5, "#999999", 0.2)

    device(
        "lightingwill",
        "smd2835_12v_300mm_functional",
        "LightingWill SMD2835 12V LED Strip - 300 mm",
        "LED Lighting Strips",
        art,
        [("+12V", "left"), ("GND", "left")],
        [(1.5, 1.5, 2, 2), (1.5, 4.5, 2, 2)],
        w, h,
        {
            "BOM voltage": "12 V DC",
            "BOM color temperature": "6000 K",
            "BOM LED density": "120 LEDs/m",
            "BOM power density": "12 W/m",
            "segment length": "300 mm",
            "calculated nominal segment power": "3.6 W",
            "calculated nominal segment current": "0.3 A",
            "nominal LED count": "36",
            "BOM strip width": "6 mm",
            "BOM cut interval": "50 mm",
            "artwork topology": "Illustrative, not circuit layout"
        },
        label="LED"
    )

    # =====================================================
    # RX-0: Pololu 4944 boost regulator
    # =====================================================

    w, h = 22, 25

    art = board(w, h, "#285c87")
    art += chip(7, 7, 8, 7, "BOOST")

    art += rect(
        5, 15, 12, 5,
        "#555555", "#222222", 0.5
    )

    extra, pins, positions = terminal_row(
        ["VIN", "GND", "VOUT"], w, 22
    )

    art += extra

    device(
        "pololu",
        "4944_functional",
        "Pololu 4944 9V Boost Regulator",
        "DC-DC Regulators",
        art, pins, positions, w, h,
        {
            "nominal output": "9 V",
            "output tolerance": "+/-4%",
            "input range": "1.3-16 V",
            "minimum startup voltage": "2.7 V",
            "typical efficiency": "85-95%",
            "project input": "5 V",
            "project role": "Nano Every VIN supply",
            "interface coverage": "Project-used power connections only",
            "converter model": "Not supplied"
        }
    )

    # =====================================================
    # RX-0: Adafruit TLC5947
    # Individual LED output functions, not connector order.
    # =====================================================

    w, h = 64, 40

    art = board(w, h, "#253f79")
    art += chip(24, 14, 16, 12, "TLC5947")

    pins = []
    positions = []

    for i in range(24):
        x = 4+(i % 12)*5
        y = 5 if i < 12 else 35

        art += circle(
            x, y, 1.1, "#c8a34b", "#886b30"
        )

        art += text(
            x-1, y+3 if i < 12 else y-2,
            str(i), 1.4, "#eeeeee"
        )

        pins.append((
            f"OUT{i}", "right"
        ))

        positions.append((x, y, 1.8, 1.8))

    controls = [
        "V+", "GND", "DIN",
        "CLK", "LAT", "OE", "DOUT"
    ]

    for i, name in enumerate(controls):
        x = 4 if i < 4 else 60
        y = 11+(i if i < 4 else i-4)*5

        art += circle(
            x, y, 1, "#c8a34b", "#886b30"
        )

        pins.append((
            name, "left" if i < 4 else "right"
        ))

        positions.append((x, y, 1.8, 1.8))

    device(
        "adafruit",
        "1429_tlc5947_functional",
        "Adafruit 1429 TLC5947 24-Channel LED Driver",
        "Constant Current LED Drivers",
        art, pins, positions, w, h,
        {
            "channel count": "24",
            "BOM nominal channel current": "15 mA",
            "control": "Serial clocked data",
            "output function": "Constant-current sink",
            "PWM resolution": "12 bit",
            "interface coverage": "Functional signals",
            "physical connector arrangement": "Not represented",
            "simulation": "No validated model"
        }
    )

    # =====================================================
    # RX-0: MonkMakes Mosfetti
    # Conservative functional block, no guessed channel pinout.
    # =====================================================

    w, h = 48, 32

    art = board(w, h, "#226e50")
    art += chip(16, 10, 16, 10, "MOSFETTI")

    device(
        "monkmakes",
        "00099_mosfetti_system",
        "MonkMakes Mosfetti - System",
        "MOSFET Driver Boards",
        art,
        [
            ("Control interface", "left"),
            ("Power interface", "left"),
            ("Load interface", "right")
        ],
        [
            (5, 10, 5, 5),
            (5, 23, 5, 5),
            (43, 16, 5, 5)
        ],
        w, h,
        {
            "project role": "Suit lighting switching",
            "representation": "Logical system interfaces",
            "channel pinout": "Pending datasheet review",
            "board revision": "Pending verification",
            "internal connectivity": "Not modeled"
        }
    )

    # =====================================================
    # RX-0: Bourns PEC11R encoder
    # =====================================================

    w, h = 24, 30

    art = rect(
        5, 5, 14, 14,
        "#bcbcbc", "#777777", 0.5
    )

    art += circle(
        12, 12, 6, "#999999", "#555555"
    )

    art += circle(
        12, 12, 3, "#dddddd", "#777777"
    )

    art += rect(12, 9, 2.5, 6, "#777777")

    extra, pins, positions = terminal_row(
        ["A", "COMMON", "B", "SW1", "SW2"],
        w, 26
    )

    art += extra

    device(
        "bourns",
        "pec11r_4220f_s0024_functional",
        "Bourns PEC11R-4220F-S0024 Encoder",
        "Rotary Encoders",
        art, pins, positions, w, h,
        {
            "BOM shaft length": "20 mm",
            "BOM shaft style": "Flat",
            "BOM detents": "24",
            "switch": "Push switch",
            "encoder function": "Incremental quadrature",
            "physical pin mapping": "Pending drawing review",
            "contact model": "Not simulated"
        },
        label="ENC"
    )

    # =====================================================
    # Final validation and candidate promotion
    # =====================================================

    if len(receipts) != 8:
        raise RuntimeError(
            f"Expected eight components; got {len(receipts)}"
        )

    modules = [r["moduleId"] for r in receipts]

    if len(modules) != len(set(modules)):
        raise RuntimeError("Duplicate module identities.")

    for result in receipts:
        candidate = STAGE / result["package"]
        target = OUT / result["package"]

        if not candidate.is_file():
            raise RuntimeError(
                f"Missing candidate: {candidate}"
            )

        if target.exists():
            with zipfile.ZipFile(target) as z:
                old_part = next(
                    name for name in z.namelist()
                    if name.endswith(".fzp")
                )

                old_module = ET.fromstring(
                    z.read(old_part)
                ).get("moduleId")

            if old_module != result["moduleId"]:
                raise RuntimeError(
                    f"Identity collision: {target}"
                )

            if target.read_bytes() == candidate.read_bytes():
                result["status"] = "UNCHANGED"
                continue

            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, BACKUP / target.name)

        temp = target.with_suffix(".publish.tmp")

        shutil.copy2(candidate, temp)
        temp.replace(target)

        result["status"] = "READY"

    receipt = VALIDATION / "project-devices-generation.json"

    receipt.write_text(
        json.dumps({
            "generated": len(receipts),
            "components": receipts,
            "sources": source_receipts,
            "structural_validation": "PASS",
            "manufacturer_identity": "PROJECT_BOM",
            "manufacturer_engineering_review": "PENDING",
            "runtime_validation": "PENDING",
            "fabrication_qualification": "NOT QUALIFIED"
        }, indent=2),
        encoding="utf-8"
    )

    shutil.rmtree(STAGE)

    print("PASS: Generated", len(receipts), "components.")
    print("Receipt:", receipt)

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
