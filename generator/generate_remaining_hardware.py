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
    publish_hardware,
)

from physical_geometry import axial_positions

def main(root):
    batch = GenerationBatch(
        root,
        'remaining-hardware',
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

    def two_terminal(
        key, slug, title, family, art, w, h,
        names, props, label
    ):

        positions = [(2, h/2, 2, 2), (w-2, h/2, 2, 2)]

        if slug.startswith(("cfr_25jb", "1n5408g")):
            positions = axial_positions(w, h)
            left, right = positions

            art += line(
                left[0], h/2, 2, h/2,
                "#bbbbbb", 0.5
            )

            art += line(
                w-2, h/2, right[0], h/2,
                "#bbbbbb", 0.5
            )

        simple(
            key, slug, title, family,
            names, art,
            positions,
            w, h, props, label=label
        )

    # =====================================================
    # 1. Adafruit 2963 addressable LED strip
    # =====================================================

    register(
        "adafruit", "Adafruit", "2963", "RX-0",
        "https://www.adafruit.com/product/2963",
        "adafruit-2963.html"
    )

    w, h = 100, 12

    art = rect(
        1, 2, 98, 8,
        "#eeeeea", "#888888", 0.3
    )

    for i in range(6):
        x = 9+i*16

        art += rect(
            x, 3.5, 5, 5,
            "#ffffff", "#999999", 0.2
        )

        for j, color in enumerate(
            ["#dd4444", "#44bb44", "#4444dd"]
        ):
            art += rect(
                x+0.7+j*1.2, 5,
                0.9, 2, color
            )

    simple(
        "adafruit", "2963_neopixel_strip_functional",
        "Adafruit 2963 Mini Skinny NeoPixel Strip",
        "Addressable LED Lighting",
        ["5V IN", "DIN", "GND IN",
         "5V OUT", "DOUT", "GND OUT"],
        art,
        [
            (2, 3, 2, 1.5),
            (2, 6, 2, 1.5),
            (2, 9, 2, 1.5),
            (98, 3, 2, 1.5),
            (98, 6, 2, 1.5),
            (98, 9, 2, 1.5)
        ],
        w, h,
        {
            "BOM supply": "5 V DC",
            "BOM density": "60 LEDs/m",
            "illustrated segment": "100 mm",
            "illustrated pixel count": "6",
            "BOM roll length": "1 m",
            "project installed pixels": "48",
            "data direction": "DIN to DOUT",
            "physical pad order": "Pending source review",
            "internal power continuity": "Not modeled",
            "digital behavior": "Not simulated"
        },
        label="LED"
    )

    # =====================================================
    # 2-4. Kingbright SMD LEDs
    # =====================================================

    for mpn, emission, color in [
        ("APT1608LSECK/J3-PRV", "Red", "#dd3333"),
        ("APTD1608LZGCK", "Green", "#33bb55"),
        ("APT1608QWF/D", "White", "#eeeeee")
    ]:
        register(
            "kingbright", "Kingbright", mpn, "RX-0",
            "https://www.kingbrightusa.com/",
            "kingbright-manufacturer.html"
        )

        w, h = 10, 6

        art = rect(
            3, 1.5, 4, 3,
            "#eeeecc", "#999999", 0.2
        )

        art += rect(
            4, 2, 2, 2, color
        )

        art += rect(
            2, 2, 1.5, 2, "#bbbbbb"
        )

        art += rect(
            6.5, 2, 1.5, 2, "#bbbbbb"
        )

        slug = (
            mpn.lower()
            .replace("/", "_")
            .replace("-", "_")
        )

        two_terminal(
            "kingbright", slug+"_functional",
            f"Kingbright {mpn} - {emission} SMD LED",
            "Surface Mount LEDs",
            art, w, h,
            ["Anode", "Cathode"],
            {
                "BOM emission color": emission,
                "BOM package class": "1608 metric",
                "artwork scale": "Enlarged functional illustration",
                "project qualification": "Provisional selection",
                "source specificity": "Manufacturer homepage",
                "forward voltage": "Pending exact datasheet",
                "SPICE model": "Not qualified"
            },
            "D"
        )

    # =====================================================
    # 5-9. Yageo resistors
    # =====================================================

    resistors = [
        ("RC0603FR-071K5L", "1500", "0603", "1%"),
        ("RC0603FR-071KL", "1000", "0603", "1%"),
        ("RC0603FR-07330RL", "330", "0603", "1%"),
        ("CFR-25JB-52-330R", "330", "Axial", "5%"),
        ("CFR-25JB-52-1K", "1000", "Axial", "5%")
    ]

    for mpn, resistance, package, tolerance in resistors:
        register(
            "yageo", "Yageo", mpn, "RX-0",
            "https://www.yageo.com/",
            "yageo-manufacturer.html"
        )

        w, h = 20, 8

        if package == "0603":
            art = rect(
                5, 2, 10, 4,
                "#333333", "#111111", 0.3
            )

            art += rect(
                3, 2, 3, 4, "#bbbbbb"
            )

            art += rect(
                14, 2, 3, 4, "#bbbbbb"
            )

        else:
            art = rect(
                5, 2, 10, 4,
                "#d9bf8b", "#aa9065", 0.4
            )

            art += line(
                2, 4, 5, 4, "#aaaaaa", 0.5
            )

            art += line(
                15, 4, 18, 4, "#aaaaaa", 0.5
            )

        art += text(
            6, 4.7, resistance, 1.5,
            "#ffffff" if package == "0603" else "#222222"
        )

        two_terminal(
            "yageo",
            mpn.lower().replace("-", "_")+"_functional",
            f"Yageo {mpn} - {resistance} Ohm",
            "Resistors",
            art, w, h,
            ["Terminal 1", "Terminal 2"],
            {
                "resistance": resistance+" ohm",
                "tolerance": tolerance,
                "package class": package,
                "polarity": "Nonpolarized",
                "artwork scale": "Enlarged functional illustration",
                "source specificity": "Manufacturer homepage",
                "power and thermal qualification": "Pending datasheet",
                "SPICE model": "Pending integration"
            },
            "R"
        )

    # =====================================================
    # 10. Panasonic EEU-FR1A102
    # =====================================================

    register(
        "panasonic", "Panasonic", "EEU-FR1A102", "RX-0",
        "https://industrial.panasonic.com/",
        "panasonic-manufacturer.html"
    )

    w, h = 18, 24

    art = rect(
        4, 2, 10, 16,
        "#253d35", "#111111", 0.5
    )

    art += rect(
        4, 2, 10, 2, "#bbbbbb"
    )

    art += rect(
        11, 4, 2, 12, "#cccccc"
    )

    art += text(
        5, 9, "1000uF", 1.7, "#eeeeee"
    )

    art += text(
        5, 12, "10V", 1.7, "#eeeeee"
    )

    art += line(
        6, 18, 6, 22, "#bbbbbb", 0.6
    )

    art += line(
        12, 18, 12, 21, "#bbbbbb", 0.6
    )

    simple(
        "panasonic", "eeu_fr1a102_functional",
        "Panasonic EEU-FR1A102 1000uF 10V Capacitor",
        "Electrolytic Capacitors",
        ["Positive", "Negative"],
        art, [(6, 22, 2, 2), (12, 21, 2, 2)],
        w, h,
        {
            "capacitance": "1000 uF",
            "rated voltage": "10 V",
            "series": "FR",
            "polarity": "Polarized",
            "ESR": "Pending exact datasheet",
            "ripple current": "Pending exact datasheet",
            "physical dimensions": "Pending exact datasheet",
            "SPICE model": "Pending integration"
        },
        label="C"
    )

    # =====================================================
    # 11. Bourns MF-R025 resettable fuse
    # =====================================================

    register(
        "bourns", "Bourns", "MF-R025", "RX-0",
        "https://www.bourns.com/docs/product-datasheets/mfr.pdf",
        "bourns-mfr.pdf"
    )

    w, h = 16, 20

    art = circle(
        8, 8, 6,
        "#d9b943", "#99812c"
    )

    art += text(
        5, 9, "R025", 2
    )

    art += line(
        5, 13, 5, 18, "#bbbbbb", 0.5
    )

    art += line(
        11, 13, 11, 18, "#bbbbbb", 0.5
    )

    simple(
        "bourns", "mf_r025_functional",
        "Bourns MF-R025 Resettable PTC Fuse",
        "Resettable Fuses",
        ["Terminal 1", "Terminal 2"],
        art, [(5, 18, 2, 2), (11, 18, 2, 2)],
        w, h,
        {
            "BOM hold current": "0.25 A",
            "technology": "Polymeric PTC",
            "project qualification": "Candidate selection",
            "trip and reset behavior": "Not simulated"
        },
        label="F"
    )

    # =====================================================
    # 12. onsemi 1N5408G
    # =====================================================

    register(
        "onsemi", "onsemi", "1N5408G", "HydroHerb",
        "https://www.onsemi.com/pdf/datasheet/1n5400-d.pdf",
        "onsemi-1n5400-series.pdf"
    )

    w, h = 24, 8

    art = rect(
        6, 2, 12, 4,
        "#222222", "#111111", 0.4
    )

    art += rect(
        15, 2, 1.5, 4, "#cccccc"
    )

    art += line(
        2, 4, 6, 4, "#bbbbbb", 0.7
    )

    art += line(
        18, 4, 22, 4, "#bbbbbb", 0.7
    )

    two_terminal(
        "onsemi", "1n5408g_functional",
        "onsemi 1N5408G Rectifier Diode",
        "Rectifier Diodes",
        art, w, h,
        ["Anode", "Cathode"],
        {
            "BOM current class": "3 A",
            "project role": "Pump flyback protection",
            "cathode marking": "Band",
            "SPICE model": "Pending manufacturer model review"
        },
        "D"
    )

    # =====================================================
    # 13. HydroHerb pump service disconnect
    # =====================================================

    register(
        "vetco", "Vetco", "CES-32-1018", "HydroHerb",
        "https://vetco.net/products/ces_32-1018_2_pin_quick_disconnect_18_awg_sae_connector",
        "vetco-ces-32-1018.html"
    )

    w, h = 45, 20

    art = rect(
        12, 4, 21, 12,
        "#333333", "#111111", 1
    )

    for y, color in [(6, "#bb3333"), (14, "#222222")]:
        art += line(
            2, y, 12, y, color, 1.2
        )

        art += line(
            33, y, 43, y, color, 1.2
        )

    simple(
        "vetco", "ces_32_1018_disconnect_functional",
        "Vetco CES-32-1018 Pump Service Disconnect",
        "Service Connectors",
        ["Supply V+", "Supply GND",
         "Load V+", "Load GND"],
        art,
        [(2, 6, 2, 2), (2, 14, 2, 2),
         (43, 6, 2, 2), (43, 14, 2, 2)],
        w, h,
        {
            "BOM wire gauge": "18 AWG",
            "contact count": "2 per mating half",
            "BOM current requirement": "At least 5 A",
            "project role": "Pump service disconnect",
            "physical polarity": "Pending mating inspection",
            "internal continuity": "Not modeled"
        }
    )

    # =====================================================
    # 14. HydroHerb lighting service disconnect
    # =====================================================

    register(
        "northeastdirect", "Northeast Direct",
        "4-way 1.8mm sealed connector", "HydroHerb",
        "https://northeastdirect.com/products/car-motorcycle-waterproof-4-pin-electrical-1-8mm-awg-wire-connector-plug",
        "northeastdirect-4way.html"
    )

    w, h = 50, 32

    art = rect(
        15, 3, 20, 26,
        "#333333", "#111111", 1
    )

    art += rect(
        23, 1, 5, 4, "#666666"
    )

    functions = [
        "Switched 12V",
        "0V",
        "Presence A",
        "Presence B"
    ]

    positions = []
    names = []

    for side, x, edge in [
        ("Supply", 2, 15),
        ("Module", 48, 35)
    ]:
        for i, function in enumerate(functions):
            y = 5+i*7

            art += line(
                x, y, edge, y, "#666666", 1
            )

            names.append(
                f"{side} {i+1}: {function}"
            )

            positions.append(
                (x, y, 2, 2)
            )

    simple(
        "northeastdirect",
        "sealed_4way_lighting_disconnect_functional",
        "HydroHerb Four-Way Lighting Service Disconnect",
        "Service Connectors",
        names, art, positions, w, h,
        {
            "contact count": "4 per mating half",
            "BOM terminal class": "1.8 mm",
            "BOM wire range": "16-20 AWG",
            "project pin 1": "Switched 12 V",
            "project pin 2": "0 V",
            "project pin 3": "Presence A",
            "project pin 4": "Presence B",
            "presence short": "External module wiring",
            "physical pin numbering": "Pending inspection",
            "internal continuity": "Not modeled"
        }
    )

    # =====================================================
    # Reuse validated publication implementation
    # =====================================================

    # Reload the intended parent explicitly.
    # Shared generator execution can overwrite source and engine.

    publish_hardware(batch, 14, "remaining-hardware-generation.json")

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
