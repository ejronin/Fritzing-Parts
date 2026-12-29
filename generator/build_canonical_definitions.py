import collections
import hashlib
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
definitions = root / "definitions"
extracted = definitions / "extracted"
canonical = definitions / "canonical"
validation = root / "validation"

canonical.mkdir(parents=True, exist_ok=True)

def load(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )

def save(path, data):
    temporary = path.with_suffix(
        path.suffix + ".tmp"
    )

    temporary.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    temporary.replace(path)

def sha(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

def natural(value):
    return [
        int(part) if part.isdigit()
        else part.lower()
        for part in re.split(r"(\d+)", value)
    ]

boards = {
    "UNO-Q": {
        "title": "Arduino UNO Q",
        "mpn": "ABX00162",
        "qwiic": "QWIIC1",
        "interfaces": {
            "JANALOG1": "Arduino analog and power",
            "JDIGITAL1": "Arduino digital",
            "JCTL1": "Control",
            "JMEDIA1": "Media expansion",
            "JMISC1": "Miscellaneous expansion",
            "JSPI1": "SPI",
            "JUSB1": "USB-C",
            "QWIIC1": "Qwiic",
            "JBTN1": "Onboard button"
        }
    },
    "VENTUNO-Q": {
        "title": "Arduino VENTUNO Q",
        "mpn": "ABX00181",
        "qwiic": "J13",
        "interfaces": {
            "J1": "USB-C",
            "J2": "Ethernet",
            "J3_1": "Camera interface",
            "J3_2": "Camera interface",
            "J3_3": "Camera interface",
            "J4": "HDMI",
            "J5": "Power input",
            "J6": "JHAT expansion",
            "J7": "USB",
            "J8": "Terminal connector",
            "J10": "M.2",
            "J13": "Qwiic",
            "JANALOG": "Arduino analog and power",
            "JDIGITAL": "Arduino digital",
            "JCTL": "Control",
            "JFAN": "Fan",
            "JMEDIA": "Media expansion",
            "JMISC": "Miscellaneous expansion",
            "JOMEGA": "Omega expansion"
        }
    }
}

def classify_net(net):
    upper = net.upper()

    if upper == "GND":
        return "ground"

    if re.search(
        r"3P3V|3V3|1P8V|1P8|5V|"
        r"VBUS|VBAT|VCOIN|DC_IN|7V-24V",
        upper
    ):
        return "power_candidate"

    if "SDA" in upper or "SCL" in upper:
        return "i2c_candidate"

    if re.search(
        r"USB|MIPI|CSI|DSI|PCIE|HDMI",
        upper
    ):
        return "high_speed_candidate"

    if not upper:
        return "unconnected"

    return "signal"

def classify_contact(board, ref, pad):
    number = pad["number"]
    upper = number.upper()

    if not number:
        return "mechanical"

    if pad["type"] == "np_thru_hole":
        return "mechanical"

    if re.fullmatch(
        r"(?:FIX|FIXING|SH|SHIELD|S)\d*",
        upper
    ):
        return "shield_or_attachment"

    if board == "UNO-Q" and ref == "QWIIC1":
        if number not in {"1", "2", "3", "4"}:
            return "attachment_candidate"

    if board == "UNO-Q" and ref == "JBTN1":
        return "internal_button"

    return "electrical_candidate"

summaries = []

for board, config in boards.items():
    print(f"\n=== {board} ===")

    source = (
        extracted /
        f"{board.lower()}-electrical-candidates.json"
    )

    pcb_source = (
        extracted /
        f"{board.lower()}-pcb.json"
    )

    data = load(source)
    pcb = load(pcb_source)

    connectors = []
    excluded = []
    exceptions = []
    net_groups = collections.defaultdict(list)
    seen = set()

    for footprint in sorted(
        data["connectors"],
        key=lambda item: natural(item["reference"])
    ):
        ref = footprint["reference"]

        interface = config["interfaces"].get(
            ref, "Unclassified interface"
        )

        if ref not in config["interfaces"]:
            exceptions.append({
                "type": "unclassified_interface",
                "reference": ref
            })

        for pad in sorted(
            footprint["pads"],
            key=lambda item: natural(item["number"])
        ):
            contact_type = classify_contact(
                board, ref, pad
            )

            identity = f"{ref}.{pad['number']}"

            record = {
                "physical_identity": identity,
                "reference": ref,
                "pad_number": pad["number"],
                "interface": interface,
                "footprint_value": footprint["value"],
                "net": pad["net"],
                "contact_type": contact_type,
                "layer": footprint["layer"],
                "footprint_position":
                    footprint["position"],
                "local_position":
                    pad["local_position"],
                "board_xy_candidate":
                    pad.get("board_xy_candidate"),
                "pad_shape": pad["shape"],
                "pad_size": pad["size"],
                "drill": pad["drill"]
            }

            if contact_type != "electrical_candidate":
                excluded.append(record)
                continue

            if identity in seen:
                exceptions.append({
                    "type": "duplicate_physical_identity",
                    "identity": identity
                })

                continue

            seen.add(identity)

            # Stable IDs derived from physical identity,
            # not list order.
            connector_id = (
                "connector" +
                hashlib.sha256(
                    identity.encode("utf-8")
                ).hexdigest()[:16]
            )

            record.update({
                "connector_id": connector_id,
                "display_name": None,
                "description": None,
                "connector_gender": None,
                "voltage_domain": None,
                "direction": None,
                "net_class_candidate":
                    classify_net(pad["net"]),
                "pinout_verified": False,
                "geometry_verified": False
            })

            connectors.append(record)

            if pad["net"]:
                net_groups[pad["net"]].append(
                    connector_id
                )

    buses = [
        {
            "net": net,
            "connector_ids": members,
            "qualification_status": "pending"
        }
        for net, members in sorted(
            net_groups.items()
        )
        if len(members) > 1
    ]

    qwiic = {
        item["pad_number"]: item["net"]
        for item in connectors
        if item["reference"] == config["qwiic"]
    }

    if set(qwiic) != {"1", "2", "3", "4"}:
        raise ValueError(
            f"Unexpected Qwiic contacts: {qwiic}"
        )

    if qwiic["1"] != "GND":
        raise ValueError(
            f"Unexpected Qwiic ground: {qwiic}"
        )

    definition = {
        "schema_version": 1,
        "board": board,
        "title": config["title"],
        "manufacturer": "Arduino",
        "source_mpn": config["mpn"],
        "release_status": "engineering_candidate",
        "source_hashes": {
            "electrical_candidates": sha(source),
            "pcb_extraction": sha(pcb_source)
        },
        "connectors": connectors,
        "excluded_contacts": excluded,
        "bus_candidates": buses,
        "outline": pcb["outline"],
        "mounting_hole_candidates":
            pcb["mounting_hole_candidates"],
        "qwiic_mapping": qwiic,
        "metadata": {},
        "spice": {
            "models": [],
            "subcircuits": [],
            "qualification_status": "pending"
        },
        "exceptions": exceptions,
        "qualification": {
            "pinout": False,
            "geometry": False,
            "buses": False,
            "metadata": False,
            "spice": False,
            "fritzing_runtime": False,
            "fabrication": False
        }
    }

    target = (
        canonical /
        f"{board.lower()}.json"
    )

    if target.exists():
        existing = load(target)

        if existing.get("release_status") != (
            "engineering_candidate"
        ):
            raise RuntimeError(
                f"Refusing to overwrite "
                f"qualified definition: {target}"
            )

        if existing.get("source_hashes") != (
            definition["source_hashes"]
        ):
            raise RuntimeError(
                f"Source changed; reconciliation "
                f"required: {target}"
            )

        print("Existing definition preserved.")
        definition = existing

    else:
        save(target, definition)

    connectors = definition["connectors"]

    counts = collections.Counter(
        item["reference"]
        for item in connectors
    )

    for ref, count in sorted(counts.items()):
        print(f"{ref:20} {count:4} contacts")

    summary = {
        "board": board,
        "connector_candidates": len(connectors),
        "excluded_contacts": len(
            definition["excluded_contacts"]
        ),
        "bus_candidates": len(
            definition["bus_candidates"]
        ),
        "exceptions": definition["exceptions"],
        "qwiic": definition["qwiic_mapping"],
        "definition": str(target),
        "definition_sha256": sha(target)
    }

    summaries.append(summary)

    print(json.dumps(summary, indent=2))

save(
    validation / "canonical-definition-summary.json",
    summaries
)

print("\nPASS: Canonical candidates constructed.")
print("Existing Fritzing packages unchanged.")
print("No new components installed.")
print("No Git commits made.")
