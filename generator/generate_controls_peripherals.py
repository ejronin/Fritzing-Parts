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
    board,
    chip,
    contacts,
    socket,
)

def main(root):
    batch = GenerationBatch(
        root,
        'controls-peripherals',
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

    w, h = 30, 34

    art = board(w, h, "#294c75")
    art += rect(
        7, 5, 16, 16,
        "#292929", "#111111", 1
    )

    art += circle(
        15, 13, 6, "#555555", "#111111"
    )

    art += rect(13, 7, 4, 12, "#999999")
    art += rect(9, 11, 12, 4, "#999999")
    art += circle(15, 13, 2, "#dddddd")

    names = [
        "COMMON", "UP", "DOWN",
        "LEFT", "RIGHT", "SELECT"
    ]

    extra, pins, positions = contacts(names, w, 29)
    art += extra

    build(
        "navigation_switch_5way",
        "Five-Way Navigation Switch",
        "Human Interface Controls",
        pins, art, positions, w, h,
        {
            "switch functions": "Up, Down, Left, Right, Select",
            "topology": "Generic common-return momentary contacts",
            "physical pinout": "Diagrammatic",
            "switch state": "Not simulated",
            "electrical rating": "Model dependent"
        },
        label="SW"
    )

    # =====================================================
    # 2. Rotary encoder with push switch
    # =====================================================

    w, h = 24, 28

    art = rect(
        5, 5, 14, 14,
        "#bcbcbc", "#777777", 0.5
    )

    art += circle(
        12, 12, 6, "#a0a0a0", "#555555"
    )

    art += circle(
        12, 12, 3, "#d7d7d7", "#777777"
    )

    art += rect(
        12, 9, 2.5, 6, "#777777"
    )

    names = ["A", "COMMON", "B", "SW1", "SW2"]

    extra, pins, positions = contacts(names, w, 24)
    art += extra

    build(
        "rotary_encoder_push",
        "Rotary Encoder with Push Switch",
        "Human Interface Controls",
        pins, art, positions, w, h,
        {
            "encoder type": "Incremental quadrature",
            "switch": "Independent momentary push switch",
            "detents": "Model dependent",
            "shaft": "Representative",
            "physical pinout": "Diagrammatic",
            "contact state": "Not simulated"
        },
        label="ENC"
    )

    # =====================================================
    # 3. Momentary pushbutton
    # =====================================================

    w, h = 18, 20

    art = rect(
        3, 3, 12, 12,
        "#333333", "#111111", 1
    )

    art += circle(
        9, 9, 4, "#bd3030", "#771d1d"
    )

    extra, pins, positions = contacts(
        ["COM", "NO"], w, 17
    )

    art += extra

    build(
        "pushbutton_no",
        "Momentary Pushbutton - Normally Open",
        "Human Interface Controls",
        pins, art, positions, w, h,
        {
            "contact form": "SPST normally open",
            "operation": "Momentary",
            "electrical rating": "Model dependent",
            "switch state": "Not simulated"
        },
        label="SW"
    )

    # =====================================================
    # 4. Generic I2C multiplexer, eight channels
    # Logical ports only. No channel switching simulation.
    # =====================================================

    w, h = 48, 48

    art = board(w, h, "#b52d38")
    art += chip(17, 19, 14, 10, "I2C MUX")

    pins = []
    positions = []

    ports = [
        ("Upstream I2C", 24, 5),
        ("Channel 0", 8, 12),
        ("Channel 1", 8, 22),
        ("Channel 2", 8, 32),
        ("Channel 3", 8, 42),
        ("Channel 4", 40, 12),
        ("Channel 5", 40, 22),
        ("Channel 6", 40, 32),
        ("Channel 7", 40, 42)
    ]

    for i, (name, x, y) in enumerate(ports):
        art += socket(x, y)

        pins.append(
            pin(
                name, "female",
                "left" if i < 5 else "right",
                "Logical I2C interface"
            )
        )

        positions.append((x, y, 7, 4))

    build(
        "i2c_mux_8_system",
        "I2C Multiplexer - Eight Channel (System)",
        "I2C Distribution",
        pins, art, positions, w, h,
        {
            "channel count": "8",
            "representation": "Logical system interfaces",
            "control": "Device dependent",
            "I2C address": "Model dependent",
            "channel isolation": "Device dependent",
            "internal connectivity": "Not electrically modeled",
            "connector layout": "Representative"
        },
        label="MUX"
    )

    # =====================================================
    # 5. microSD storage card
    # =====================================================

    w, h = 11, 15

    art = (
        '<path d="M 0.5 0.5 H 8.5 L 10.5 2.5 '
        'V 14.5 H 0.5 Z" fill="#303030" '
        'stroke="#111111" stroke-width="0.2"/>'
    )

    art += text(1.2, 6, "microSD", 1.6, "#eeeeee")
    art += text(1.2, 8, "STORAGE", 1.3, "#aaaaaa")

    for i in range(8):
        art += rect(
            1+i*1.1, 11, 0.75, 2.5,
            "#c9a44c"
        )

    build(
        "microsd_card_system",
        "microSD Memory Card (System)",
        "Removable Storage",
        [
            pin(
                "microSD interface",
                "male", "left",
                "Logical card interface"
            )
        ],
        art,
        [(5.5, 12.2, 9, 3.5)],
        w, h,
        {
            "form factor": "microSD",
            "nominal dimensions": "15 x 11 x 1 mm",
            "capacity": "Unspecified",
            "speed class": "Unspecified",
            "representation": "Logical system interface"
        },
        label="SD"
    )

    # =====================================================
    # 6-8. M.2 storage form factors
    # Keying and protocol deliberately unspecified.
    # =====================================================

    for length in (30, 42, 80):
        w, h = length, 22

        art = rect(
            0.5, 0.5, w-1, h-1,
            "#246b48", "#194e35", 0.4
        )

        art += circle(
            w-2.5, 11, 1.6,
            "#eeeeee", "#c7a34c"
        )

        chip_width = min(12, w-14)

        art += chip(
            8, 5, chip_width, 12, "SSD"
        )

        if length >= 42:
            art += chip(
                23, 5, 12, 12, "NAND"
            )

        if length >= 80:
            art += chip(
                39, 5, 12, 12, "NAND"
            )

            art += chip(
                55, 5, 12, 12, "NAND"
            )

        for i in range(18):
            y = 2.5+i

            art += rect(
                0.8, y, 3, 0.45,
                "#c8a44b"
            )

        build(
            f"m2_storage_22{length}_system",
            f"M.2 Storage Module - 22{length} (System)",
            "M.2 Storage",
            [
                pin(
                    "M.2 interface", "male", "left",
                    "Logical edge connector"
                )
            ],
            art,
            [(2.2, 11, 3.5, 19)],
            w, h,
            {
                "form factor": f"22{length}",
                "nominal board dimensions": f"22 x {length} mm",
                "keying": "Unspecified",
                "protocol": "Unspecified",
                "capacity": "Unspecified",
                "edge artwork": "Diagrammatic, not a contact map",
                "representation": "Logical system interface",
                "compatibility": "Verify host keying and protocol"
            },
            label="SSD"
        )

    # =====================================================
    # 9. USB microphone array
    # =====================================================

    w, h = 60, 24

    art = board(w, h, "#273b4a")

    for x in (10, 23, 37, 50):
        art += rect(
            x-2, 5, 4, 4,
            "#a6a6a6", "#777777", 0.3
        )

        art += circle(
            x, 7, 0.6, "#333333"
        )

    art += chip(23, 12, 14, 7, "AUDIO")
    art += socket(53, 16, 9, 6)

    build(
        "usb_microphone_array_system",
        "USB Microphone Array - Generic (System)",
        "Audio Peripherals",
        [
            pin(
                "USB interface", "female", "right",
                "Logical USB interface"
            )
        ],
        art,
        [(53, 16, 8, 5)],
        w, h,
        {
            "microphone count": "4, representative",
            "interface": "USB",
            "USB connector type": "Model dependent",
            "audio format": "Model dependent",
            "representation": "Logical system interface"
        },
        label="MIC"
    )

    # =====================================================
    # 10-12. Generic cooling fans
    # Two-wire, three-wire and four-wire variants.
    # =====================================================

    for count in (2, 3, 4):
        w, h = 48, 42

        art = rect(
            2, 2, 40, 40-2,
            "#292929", "#111111", 1
        )

        art += circle(
            22, 21, 17,
            "#111111", "#555555"
        )

        for x, y in [
            (5, 5), (39, 5),
            (5, 37), (39, 37)
        ]:
            art += circle(
                x, y, 1.5, "#dddddd", "#666666"
            )

        for angle in range(0, 360, 60):
            art += (
                f'<path transform="rotate({angle} 22 21)" '
                'd="M 22 21 Q 29 9 35 14 '
                'Q 36 24 22 21 Z" '
                'fill="#686868" stroke="#444444" '
                'stroke-width="0.3"/>'
            )

        art += circle(
            22, 21, 5, "#999999", "#444444"
        )

        names = ["GND", "V+"]
        colors = ["#222222", "#b42e2e"]

        if count >= 3:
            names.append("TACH")
            colors.append("#d7b42c")

        if count == 4:
            names.append("PWM")
            colors.append("#347bc0")

        pins = []
        positions = []

        for i, name in enumerate(names):
            y = 14+i*5

            art += line(
                40, y, 46, y, colors[i], 0.8
            )

            pins.append(
                pin(
                    name, "male", "right",
                    "Functional signal; physical pin order unspecified"
                )
            )

            positions.append((46, y, 2, 2))

        build(
            f"cooling_fan_{count}wire",
            f"Cooling Fan - {count} Wire",
            "Cooling and Ventilation",
            pins, art, positions, w, h,
            {
                "wire count": str(count),
                "nominal frame class": "40 mm, representative",
                "rated voltage": "Model dependent",
                "rated current": "Model dependent",
                "airflow": "Model dependent",
                "tachometer":
                    "Present" if count >= 3 else "Absent",
                "PWM input":
                    "Present" if count == 4 else "Absent",
                "physical pin order": "Unspecified",
                "wire colors": "Illustrative only",
                "motor behavior": "Not simulated"
            },
            label="FAN"
        )

    # =====================================================
    # Validation and publication staging
    # =====================================================

    if len(receipts) != 12:
        raise RuntimeError(
            f"Expected 12 components; got {len(receipts)}"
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
            if target.read_bytes() == candidate.read_bytes():
                result["status"] = "UNCHANGED"
                continue

            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, BACKUP / target.name)

        temp = target.with_suffix(".publish.tmp")

        shutil.copy2(candidate, temp)
        temp.replace(target)

        result["status"] = "READY"

    receipt = VALIDATION / "controls-peripherals-generation.json"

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
