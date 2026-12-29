import hashlib
import json
import re
import shutil
import sys
import urllib.request
import urllib.parse
import zipfile
from pathlib import Path

import pymupdf

root = Path(sys.argv[1])
validation = root / "validation"

boards = {
    "UNO-Q": "ABX00162",
    "VENTUNO-Q": "ABX00181"
}

def sha(path):
    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()

def validate_file(path, extension):
    if extension == ".pdf":
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("Invalid PDF header")

        with pymupdf.open(path) as doc:
            if not doc.page_count:
                raise ValueError("Empty PDF")

    elif extension == ".zip":
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError("ZIP integrity failure")

def download(url, destination):
    extension = destination.suffix.lower()

    if destination.exists():
        validate_file(destination, extension)
        return "cached"

    temporary = destination.with_suffix(
        destination.suffix + ".partial"
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Fritzing-Engineering-Library/1.0"
        }
    )

    try:
        with urllib.request.urlopen(
            request, timeout=180
        ) as response:
            with temporary.open("wb") as output:
                shutil.copyfileobj(response, output)

        validate_file(temporary, extension)
        temporary.replace(destination)

    finally:
        temporary.unlink(missing_ok=True)

    return "downloaded"

def extract_archive(path, destination):
    marker = destination / ".source-sha256"
    digest = sha(path)

    if (
        marker.exists()
        and marker.read_text().strip() == digest
    ):
        return "cached"

    destination.mkdir(parents=True, exist_ok=True)
    base = destination.resolve()

    with zipfile.ZipFile(path) as archive:
        total = sum(
            item.file_size for item in archive.infolist()
        )

        if total > 4 * 1024**3:
            raise ValueError(
                "Archive exceeds extraction size limit"
            )

        for item in archive.infolist():
            target = (
                destination / item.filename
            ).resolve()

            if not target.is_relative_to(base):
                raise ValueError(
                    f"Unsafe archive path: {item.filename}"
                )

            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(
                parents=True, exist_ok=True
            )

            with archive.open(item) as source:
                with target.open("wb") as output:
                    shutil.copyfileobj(source, output)

    marker.write_text(digest, encoding="utf-8")

    return "extracted"

def extract_pdf(path, destination):
    destination.mkdir(parents=True, exist_ok=True)

    marker = destination / ".source-sha256"
    digest = sha(path)

    if (
        marker.exists()
        and marker.read_text().strip() == digest
        and (destination / "complete.txt").exists()
    ):
        return "cached"

    pages = []
    geometry = []

    with pymupdf.open(path) as document:
        for index, page in enumerate(document, 1):
            text = page.get_text(sort=True)

            pages.append(
                f"\n=== PAGE {index} ===\n{text}"
            )

            (destination / f"page-{index:03}.txt").write_text(
                text, encoding="utf-8"
            )

            geometry.append({
                "page": index,
                "width_pt": page.rect.width,
                "height_pt": page.rect.height,
                "words": page.get_text("words")
            })

            if "pinout" in path.stem.lower():
                page.get_pixmap(
                    dpi=300, alpha=False
                ).save(
                    destination / f"page-{index:03}.png"
                )

                (
                    destination / f"page-{index:03}.svg"
                ).write_text(
                    page.get_svg_image(
                        text_as_path=False
                    ),
                    encoding="utf-8"
                )

    (destination / "complete.txt").write_text(
        "\n".join(pages),
        encoding="utf-8"
    )

    (destination / "geometry.json").write_text(
        json.dumps(geometry, indent=2),
        encoding="utf-8"
    )

    marker.write_text(digest, encoding="utf-8")

    return "extracted"

extensions = {
    ".brd", ".sch", ".kicad_pcb", ".kicad_sch",
    ".pcbdoc", ".schdoc", ".prjpcb",
    ".step", ".stp", ".iges", ".igs",
    ".dxf", ".dwg", ".gbr", ".drl",
    ".net", ".xml", ".csv", ".bom",
    ".pdf", ".lbr", ".lib", ".mod"
}

receipt = []
failures = []

for board, identifier in boards.items():
    print(f"\n=== {board} / {identifier} ===")

    source = root / "sources" / "Arduino" / board
    downloads = source / "downloads"
    native = source / "native"
    documents = source / "extracted"

    for directory in (downloads, native, documents):
        directory.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(
        (source / "resource-manifest.json")
        .read_text(encoding="utf-8-sig")
    )

    urls = set(manifest["resource_urls"])

    # The UNO Q datasheet is already available.
    # Attempt the corresponding official Ventuno
    # datasheet endpoint, but do not assume success.
    if board == "VENTUNO-Q":
        urls.add(
            "https://docs.arduino.cc/resources/"
            f"datasheets/{identifier}-datasheet.pdf"
        )

    resources = []

    for url in sorted(urls):
        filename = Path(
            urllib.parse.unquote(
                urllib.parse.urlparse(url).path
            )
        ).name

        if not filename.startswith(identifier):
            continue

        target = downloads / filename

        try:
            status = download(url, target)

            resources.append({
                "url": url,
                "file": str(target.relative_to(root)),
                "bytes": target.stat().st_size,
                "sha256": sha(target),
                "status": status
            })

            print(
                f"[OK] {filename}: "
                f"{target.stat().st_size:,} bytes "
                f"({status})"
            )

            if target.suffix.lower() == ".zip":
                extract_archive(
                    target,
                    native / target.stem
                )

        except Exception as exc:
            failures.append({
                "board": board,
                "url": url,
                "error": str(exc)
            })

            print(f"[FAIL] {filename}: {exc}")

    # Extract official documents, including those
    # preserved from the original FCC workspace.
    pdfs = set(downloads.glob("*.pdf"))
    pdfs.update(source.glob("*.pdf"))

    for path in sorted(pdfs):
        try:
            status = extract_pdf(
                path,
                documents / path.stem
            )

            print(
                f"[PDF] {path.name}: {status}"
            )

        except Exception as exc:
            failures.append({
                "board": board,
                "file": str(path),
                "error": str(exc)
            })

    inventory = []

    for path in sorted(native.rglob("*")):
        if not path.is_file():
            continue

        extension = path.suffix.lower()

        if extension not in extensions:
            continue

        inventory.append({
            "file": str(path.relative_to(root)),
            "extension": extension,
            "bytes": path.stat().st_size,
            "sha256": sha(path)
        })

    print("\n--- Native engineering files ---")

    for item in inventory:
        print(
            f"{item['extension']:12} "
            f"{item['bytes']:12,} "
            f"{Path(item['file']).name}"
        )

    counts = {}

    for item in inventory:
        extension = item["extension"]
        counts[extension] = counts.get(extension, 0) + 1

    record = {
        "board": board,
        "manufacturer_identifier": identifier,
        "resources": resources,
        "native_inventory": inventory,
        "file_type_counts": counts
    }

    receipt.append(record)

    (
        validation / f"{board.lower()}-engineering-inventory.json"
    ).write_text(
        json.dumps(record, indent=2),
        encoding="utf-8"
    )

    print("\nFile type counts:")
    print(json.dumps(counts, indent=2))

report = {
    "boards": receipt,
    "failures": failures,
    "existing_components_modified": False,
    "new_components_installed": False
}

(
    validation / "arduino-engineering-acquisition.json"
).write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)

print("\n=== ACQUISITION SUMMARY ===")

for board in receipt:
    print(
        f"{board['board']}: "
        f"{len(board['resources'])} resources, "
        f"{len(board['native_inventory'])} "
        "native engineering files"
    )

print(f"Failures: {len(failures)}")
print("Existing sensor packages unchanged.")

if failures:
    print(json.dumps(failures, indent=2))
    raise SystemExit(1)

print("PASS: Engineering source acquisition")

