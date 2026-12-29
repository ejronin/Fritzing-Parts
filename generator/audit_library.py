import sys
import pathlib
import json
import hashlib
import zipfile
import collections
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ROOT = pathlib.Path(sys.argv[1])

INSTALLED = (
    pathlib.Path.home()
    / "AppData/Roaming/Fritzing/Fritzing/local_parts/user"
)

VALIDATION = ROOT / "validation"
VALIDATION.mkdir(parents=True, exist_ok=True)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def inspect_part(data):
    root = ET.fromstring(data)
    module = root.get("moduleId", "")

    props = {
        p.get("name", ""): p.text or ""
        for p in root.findall("./properties/property")
    }

    title = root.findtext("title", "")
    family = props.get("family", "")
    connectors = []

    for c in root.findall("./connectors/connector"):
        views = {}

        for view in c.findall("./views/*"):
            views[view.tag] = [
                dict(p.attrib)
                for p in view.findall("p")
            ]

        connectors.append({
            "id": c.get("id"),
            "name": c.get("name"),
            "type": c.get("type"),
            "description": c.findtext("description", ""),
            "views": views
        })

    views = {}

    for view in root.findall("./views/*"):
        layers = view.find("layers")

        views[view.tag] = {
            "image": (
                layers.get("image")
                if layers is not None else None
            ),
            "layers": (
                [dict(x.attrib) for x in layers]
                if layers is not None else []
            )
        }

    buses = [
        {
            "id": bus.get("id"),
            "members": [
                x.get("connectorId")
                for x in bus.findall("nodeMember")
            ]
        }
        for bus in root.findall("./buses/bus")
    ]

    spice = [
        ET.tostring(x, encoding="unicode")
        for x in root.iter()
        if "spice" in x.tag.lower()
    ]

    classification = "UNRESOLVED"
    evidence = []

    if ".system." in module:
        classification = "SYSTEM"
        evidence.append("Explicit module identity")

    elif ".electrical." in module:
        classification = "ELECTRICAL"
        evidence.append("Explicit module identity")

    elif ".mechanical." in module:
        classification = "MECHANICAL"
        evidence.append("Explicit module identity")

    elif "(system)" in title.lower():
        classification = "SYSTEM"
        evidence.append("Explicit title")

    elif "(electrical)" in title.lower():
        classification = "ELECTRICAL"
        evidence.append("Explicit title")

    elif module in {
        "fcc.arduino.uno_q.4gb.v1",
        "fcc.arduino.uno_q.2gb.v1",
        "fcc.arduino.ventuno_q.v1",
        "fcc.fcc_as7343_qwiic.v1",
        "fcc.fcc_veml7700_qwiic.v1"
    }:
        classification = "ELECTRICAL"
        evidence.append("Original electrical library")

    ids = [c["id"] for c in connectors]

    issues = []

    if len(ids) != len(set(ids)):
        issues.append("Duplicate connector IDs")

    for bus in buses:
        if not set(bus["members"]).issubset(ids):
            issues.append("Invalid bus membership")

    for required in (
        "iconView",
        "breadboardView",
        "schematicView",
        "pcbView"
    ):
        if required not in views:
            issues.append("Missing view: " + required)

    pcb_contacts = sum(
        bool(c["views"].get("pcbView"))
        for c in connectors
    )

    if classification == "SYSTEM" and spice:
        issues.append("System component contains SPICE data")

    if classification == "MECHANICAL" and connectors:
        issues.append("Mechanical component has connectors")

    if classification == "UNRESOLVED":
        issues.append("Representation requires classification")

    return {
        "moduleId": module,
        "title": title,
        "family": family,
        "classification": classification,
        "classification_evidence": evidence,
        "manufacturer": props.get("manufacturer"),
        "part_number": props.get("part number"),
        "url": root.findtext("url", ""),
        "properties": props,
        "connector_count": len(connectors),
        "connectors": connectors,
        "views": views,
        "buses": buses,
        "spice_present": bool(spice),
        "spice": spice,
        "pcb_connector_count": pcb_contacts,
        "issues": issues,
        "fzp_sha256": sha(data)
    }

installed = []
packages = []
errors = []

# =====================================================
# Installed components
# =====================================================

for path in sorted(INSTALLED.rglob("*.fzp")):
    try:
        part = inspect_part(path.read_bytes())

        if not part["moduleId"].startswith("fcc."):
            continue

        part["path"] = str(path)

        svg_checks = {}

        for view, spec in part["views"].items():
            reference = spec["image"]

            if not reference:
                continue

            svg_path = path.parent / reference

            check = {
                "path": str(svg_path),
                "exists": svg_path.is_file()
            }

            if svg_path.is_file():
                data = svg_path.read_bytes()
                svg_root = ET.fromstring(data)

                ids = [
                    e.get("id")
                    for e in svg_root.iter()
                    if e.get("id")
                ]

                check["sha256"] = sha(data)
                check["duplicate_ids"] = [
                    k for k, n in
                    collections.Counter(ids).items()
                    if n > 1
                ]

                missing = []

                for connector in part["connectors"]:
                    for p in connector["views"].get(view, []):
                        for field in ("svgId", "terminalId"):
                            value = p.get(field)

                            if value and value not in ids:
                                missing.append({
                                    "connector": connector["id"],
                                    "field": field,
                                    "missing_id": value
                                })

                check["missing_references"] = missing

                if missing or check["duplicate_ids"]:
                    part["issues"].append(
                        "SVG integrity issue: " + view
                    )

            else:
                part["issues"].append(
                    "Missing installed SVG: " + view
                )

            svg_checks[view] = check

        part["svg_checks"] = svg_checks
        installed.append(part)

    except Exception as exc:
        errors.append({
            "path": str(path),
            "error": str(exc)
        })

# =====================================================
# Candidate packages
# =====================================================

for path in sorted((ROOT / "parts").rglob("*.fzpz")):
    try:
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:
                raise RuntimeError("ZIP CRC failure")

            members = z.namelist()

            if len(members) != len(set(members)):
                raise RuntimeError("Duplicate ZIP members")

            fzps = [
                n for n in members
                if n.endswith(".fzp")
            ]

            if len(fzps) != 1:
                raise RuntimeError("Unexpected FZP count")

            part = inspect_part(z.read(fzps[0]))

            if not part["moduleId"].startswith("fcc."):
                continue

            part["path"] = str(path)
            part["package_sha256"] = sha(path.read_bytes())
            part["archive_members"] = members

            packages.append(part)

    except Exception as exc:
        errors.append({
            "path": str(path),
            "error": str(exc)
        })

# =====================================================
# Identity reconciliation
# =====================================================

installed_index = collections.defaultdict(list)
package_index = collections.defaultdict(list)

for p in installed:
    installed_index[p["moduleId"]].append(p)

for p in packages:
    package_index[p["moduleId"]].append(p)

identity_report = []

for module in sorted(
    set(installed_index) | set(package_index)
):
    local = installed_index[module]
    candidates = package_index[module]

    installed_ids = {
        tuple(sorted(
            c["id"] for c in p["connectors"]
        ))
        for p in local
    }

    candidate_ids = {
        tuple(sorted(
            c["id"] for c in p["connectors"]
        ))
        for p in candidates
    }

    identity_report.append({
        "moduleId": module,
        "installed_count": len(local),
        "candidate_count": len(candidates),
        "installed_paths": [
            p["path"] for p in local
        ],
        "candidate_paths": [
            p["path"] for p in candidates
        ],
        "candidate_content_versions": len({
            p["package_sha256"] for p in candidates
        }),
        "connector_contract_match": (
            installed_ids == candidate_ids
            if local and candidates else None
        )
    })

# =====================================================
# Generator dependency audit
# =====================================================

generators = []

for path in sorted((ROOT / "generator").glob("*.py")):
    code = path.read_text(
        encoding="utf-8-sig",
        errors="replace"
    )

    generators.append({
        "file": path.name,
        "sha256": sha(path.read_bytes()),
        "lines": len(code.splitlines()),
        "dynamic_exec": "exec(" in code,
        "source_fragment_execution": (
            "compile(" in code
            and ".split(" in code
            and "exec(" in code
        ),
        "hardcoded_system_candidates": (
            "system-candidates" in code
        )
    })

classification_counts = dict(
    collections.Counter(
        p["classification"] for p in installed
    )
)

summary = {
    "installed_components": len(installed),
    "candidate_packages": len(packages),
    "unique_candidate_modules": len(package_index),
    "classification_counts": classification_counts,
    "installed_duplicate_identities": [
        k for k, v in installed_index.items()
        if len(v) > 1
    ],
    "candidate_duplicate_identities": [
        k for k, v in package_index.items()
        if len(v) > 1
    ],
    "installed_without_candidates": sorted(
        set(installed_index) - set(package_index)
    ),
    "candidates_not_installed": sorted(
        set(package_index) - set(installed_index)
    ),
    "connector_contract_mismatches": [
        x["moduleId"]
        for x in identity_report
        if x["connector_contract_match"] is False
    ],
    "spice_present": sum(
        p["spice_present"] for p in installed
    ),
    "pcb_contacts_present": sum(
        p["pcb_connector_count"] > 0
        for p in installed
    ),
    "components_with_issues": sum(
        bool(p["issues"]) for p in installed
    ),
    "generators": len(generators),
    "fragment_based_generators": sum(
        g["source_fragment_execution"]
        for g in generators
    ),
    "errors": len(errors)
}

report = {
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "summary": summary,
    "installed": installed,
    "packages": packages,
    "identity_reconciliation": identity_report,
    "generators": generators,
    "errors": errors
}

target = VALIDATION / "library-engineering-audit.json"

target.write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)

print(json.dumps(summary, indent=2))
print("AUDIT:", target)

# Package the audit and generator source for refactoring.

archive = VALIDATION / "library-engineering-audit.zip"

with zipfile.ZipFile(
    archive, "w", zipfile.ZIP_DEFLATED
) as z:
    z.write(target, target.name)

    for path in sorted(
        (ROOT / "generator").glob("*.py")
    ):
        z.write(
            path,
            "generator/" + path.name
        )

    publisher = ROOT / "Publish-FritzingLibrary.ps1"

    if publisher.is_file():
        z.write(publisher, publisher.name)

    for path in sorted(VALIDATION.glob("*.json")):
        if path != target:
            z.write(
                path,
                "validation/" + path.name
            )

print("UPLOAD:", archive)
print("PASS: Read-only engineering inventory complete.")
