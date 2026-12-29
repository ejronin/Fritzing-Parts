import pathlib
import sys
import json
import zipfile
import hashlib
import collections
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(sys.argv[1])

APP = (
    pathlib.Path.home()
    / "EngineeringTools/Fritzing/Fritzing-1.0.8-x64"
)

USER_PARTS = (
    pathlib.Path.home()
    / "AppData/Roaming/Fritzing/Fritzing/local_parts/user"
)

VALIDATION = ROOT / "validation"
VALIDATION.mkdir(parents=True, exist_ok=True)

ARCHIVE = VALIDATION / "spice-engineering-reference.zip"

if not APP.is_dir():
    raise RuntimeError(f"Fritzing application not found: {APP}")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read_part(data):
    root = ET.fromstring(data)

    props = {
        p.get("name", ""): p.text or ""
        for p in root.findall("./properties/property")
    }

    spice = [
        ET.tostring(e, encoding="unicode")
        for e in root.iter()
        if "spice" in e.tag.lower()
    ]

    return {
        "moduleId": root.get("moduleId"),
        "title": root.findtext("title", ""),
        "family": props.get("family", ""),
        "properties": props,
        "spice": spice,
        "connectors": [
            {
                "id": c.get("id"),
                "name": c.get("name"),
                "type": c.get("type"),
                "xml": ET.tostring(c, encoding="unicode")
            }
            for c in root.findall("./connectors/connector")
        ]
    }

native = []
custom = []
documents = []
errors = []
simulation_files = []
seen = set()

with zipfile.ZipFile(
    ARCHIVE, "w", zipfile.ZIP_DEFLATED
) as z:

    # Native and installed custom Fritzing parts.

    for base, category in [
        (APP, "native"),
        (USER_PARTS, "custom")
    ]:
        for path in sorted(base.rglob("*.fzp")):
            try:
                data = path.read_bytes()
                part = read_part(data)

                if category == "native" and not part["spice"]:
                    continue

                if category == "custom":
                    if not (part["moduleId"] or "").startswith("fcc."):
                        continue

                key = (category, digest(data))

                if key in seen:
                    continue

                seen.add(key)

                part["sha256"] = digest(data)
                part["relative_path"] = path.relative_to(base).as_posix()

                z.writestr(
                    f"{category}/{part['relative_path']}",
                    data
                )

                if category == "native":
                    native.append(part)
                else:
                    custom.append(part)

            except Exception as exc:
                errors.append({
                    "file": str(path),
                    "error": str(exc)
                })

    # Native simulator libraries and model definitions.

    model_extensions = {
        ".lib", ".mod", ".sub", ".cir", ".spice",
        ".sp", ".model", ".net", ".dll", ".exe"
    }

    for path in sorted(APP.rglob("*")):
        if not path.is_file():
            continue

        if path.suffix.lower() not in model_extensions:
            continue

        relative = path.relative_to(APP).as_posix()

        record = {
            "path": relative,
            "size": path.stat().st_size
        }

        if path.suffix.lower() not in {".dll", ".exe"}:
            if path.stat().st_size <= 10 * 1024 * 1024:
                data = path.read_bytes()

                record["sha256"] = digest(data)

                z.writestr(
                    "simulation-files/" + relative,
                    data
                )

        simulation_files.append(record)

    # Manufacturer documents already acquired.

    try:
        import fitz
    except ImportError:
        fitz = None

    sources = ROOT / "sources"

    for path in sorted(sources.rglob("*.pdf")):
        relative = path.relative_to(sources).as_posix()

        try:
            data = path.read_bytes()

            record = {
                "file": relative,
                "sha256": digest(data),
                "size": len(data),
                "text_extracted": False
            }

            if fitz is not None:
                with fitz.open(path) as doc:
                    pages = []

                    for index, page in enumerate(doc):
                        pages.append(
                            f"\n--- PAGE {index + 1} ---\n"
                            + page.get_text()
                        )

                    content = "\n".join(pages)

                    z.writestr(
                        "manufacturer-text/" + relative + ".txt",
                        content
                    )

                    record["pages"] = len(doc)
                    record["text_extracted"] = True

            documents.append(record)

        except Exception as exc:
            errors.append({
                "file": relative,
                "error": str(exc)
            })

    summary = {
        "native_spice_reference_parts": len(native),
        "custom_components": len(custom),
        "custom_spice_present": sum(
            bool(p["spice"]) for p in custom
        ),
        "native_spice_families": dict(
            collections.Counter(
                p["family"] for p in native
            )
        ),
        "simulation_files": len(simulation_files),
        "manufacturer_pdfs": len(documents),
        "manufacturer_pdfs_extracted": sum(
            p["text_extracted"] for p in documents
        ),
        "errors": len(errors)
    }

    report = {
        "summary": summary,
        "native_parts": native,
        "custom_parts": custom,
        "simulation_files": simulation_files,
        "manufacturer_documents": documents,
        "errors": errors
    }

    content = json.dumps(report, indent=2)

    z.writestr("spice-reference.json", content)

    (VALIDATION / "spice-reference.json").write_text(
        content, encoding="utf-8"
    )

print(json.dumps(summary, indent=2))

if not native:
    print("REVIEW: No native SPICE reference parts found.")

print("UPLOAD:", ARCHIVE)
print("PASS: Read-only SPICE reference extraction complete.")
