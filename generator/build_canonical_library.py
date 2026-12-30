
from pathlib import Path
from collections import Counter
import datetime
import hashlib
import json
import re
import shutil
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

# Canonical packages preserve qualified source content.


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slug(value):
    return (
        re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
        or "uncategorized"
    )


def read_package(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()

        if len(names) != len(set(names)):
            raise RuntimeError(f"Duplicate ZIP entries: {path}")

        if archive.testzip() is not None:
            raise RuntimeError(f"CRC failure: {path}")

        parts = [name for name in names if name.endswith(".fzp")]

        if len(parts) != 1:
            raise RuntimeError(f"Invalid FZP count: {path}")

        part = ET.fromstring(archive.read(parts[0]))

        members = {
            name: hashlib.sha256(archive.read(name)).hexdigest()
            for name in names
        }

    return part, members


def verify_contract(path, entry):
    part, members = read_package(path)

    connectors = sorted(
        c.get("id")
        for c in part.findall("./connectors/connector")
    )

    if part.get("moduleId") != entry["moduleId"]:
        raise RuntimeError(f"Module identity mismatch: {path}")

    if connectors != sorted(entry["connector_ids"]):
        raise RuntimeError(f"Connector identity mismatch: {path}")

    return part, members


def tree_hashes(directory):
    return {
        path.relative_to(directory).as_posix(): digest(path)
        for path in directory.rglob("*")
        if path.is_file()
    }


def write_json(path, value):
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def build(root):
    plan_path = root / "manifests/canonical-library-plan.json"

    plan = json.loads(
        plan_path.read_text(encoding="utf-8-sig")
    )

    identities = {entry["moduleId"] for entry in plan}

    scope = json.loads(
        (root / "manifests/reduced-library-scope.json")
        .read_text(encoding="utf-8-sig")
    )

    authorized = set(scope["retained_module_ids"])

    if not authorized:
        raise RuntimeError("Empty authorized component scope")

    if len(plan) != len(identities):
        raise RuntimeError("Duplicate canonical identities")

    if identities != authorized:
        raise RuntimeError(
            "Canonical scope mismatch: "
            f"missing={sorted(authorized - identities)}, "
            f"unexpected={sorted(identities - authorized)}"
        )

    out = root / "canonical-library"

    # Verify original package provenance.
    for entry in plan:
        source = root / entry["source"]

        if digest(source) != entry["sha256"]:
            raise RuntimeError(f"Source changed: {source}")

        verify_contract(source, entry)

    previous = tree_hashes(out) if out.exists() else {}

    stage = Path(
        tempfile.mkdtemp(
            prefix="canonical-stage-",
            dir=root,
        )
    )

    backup = None

    try:
        catalog = []

        for entry in plan:
            source = root / entry["source"]

            relative = (
                Path("parts")
                / entry["classification"]
                / slug(entry["family"])
                / slug(entry["manufacturer"])
                / (entry["moduleId"] + ".fzpz")
            )

            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)

            shutil.copy2(source, target)

            if digest(target) != entry["sha256"]:
                raise RuntimeError(f"Copy mismatch: {target}")

            record = {
                key: value
                for key, value in entry.items()
                if key != "source"
            }

            record["package"] = relative.as_posix()
            record["source_sha256"] = entry["sha256"]

            catalog.append(record)

        # Preserve source electrical models unchanged.
        modeled = 0

        for record in catalog:
            target = stage / record["package"]

            part, members = verify_contract(target, record)

            record["sha256"] = digest(target)

            if part.find("./spice") is not None:
                modeled += 1

            # Compare against the previously generated package.
            # Any unexplained XML or artwork difference stops
            # replacement instead of discarding existing work.
            existing = out / record["package"]

            if existing.exists():
                old_part, old_members = verify_contract(
                    existing,
                    record,
                )

                if members != old_members:
                    raise RuntimeError(
                        "Unexpected package content difference: "
                        + record["moduleId"]
                    )

        expected_modeled = sum(
            verify_contract(
                root / entry["source"], entry
            )[0].find("./spice") is not None
            for entry in plan
        )

        if modeled != expected_modeled:
            raise RuntimeError(
                "Source electrical model coverage mismatch"
            )

        (stage / "parts/mechanical").mkdir(
            parents=True,
            exist_ok=True,
        )

        write_json(stage / "catalog.json", catalog)

        readme = stage / "README.md"

        if (out / "README.md").exists():
            shutil.copy2(out / "README.md", readme)
        else:
            readme.write_text(
                "# SG Fritzing Custom Parts\n\n"
                "PRIVATE STAGING ONLY. "
                "Not approved for redistribution.\n\n"
                "Electrical classification does not imply "
                "verified simulation or fabrication.\n",
                encoding="utf-8",
            )

        generated = tree_hashes(stage)

        expected_packages = {
            record["package"] for record in catalog
        }

        actual_packages = {
            name for name in generated
            if name.endswith(".fzpz")
        }

        if actual_packages != expected_packages:
            raise RuntimeError("Canonical package coverage mismatch")

        unexpected = set(previous) - set(generated)

        if unexpected:
            raise RuntimeError(
                "Existing files would be lost: "
                + ", ".join(sorted(unexpected))
            )

        for record in catalog:
            if generated[record["package"]] != record["sha256"]:
                raise RuntimeError("Catalog hash mismatch")

        if previous == generated:
            print("PASS: Canonical build already current.")
            print("PASS: No files replaced.")
            return

        if out.exists():
            if tree_hashes(out) != previous:
                raise RuntimeError("Concurrent canonical modification")

            stamp = datetime.datetime.now(
                datetime.timezone.utc
            ).strftime("%Y%m%dT%H%M%S%fZ")

            backup = (
                root / "rollback"
                / f"canonical-build-{stamp}"
            )

            backup.parent.mkdir(parents=True, exist_ok=True)

            out.rename(backup)

        try:
            stage.rename(out)

            if tree_hashes(out) != generated:
                raise RuntimeError("Publication verification failed")

        except BaseException:
            if out.exists():
                shutil.rmtree(out)

            if backup is not None:
                backup.rename(out)

            raise

        print("PASS: Canonical build published locally.")

        if backup is not None:
            print("Rollback:", backup)

        print(json.dumps({
            "packages": len(catalog),
            "classification": dict(
                Counter(p["classification"] for p in catalog)
            ),
            "spice_models": modeled,
            "authorized_scope_verified": True,
            "catalog_hashes_verified": True,
            "installed_library_modified": False,
            "original_packages_modified": False,
            "runtime_qualification": "PENDING",
            "manufacturer_qualification": "PENDING",
        }, indent=2))

    finally:
        if stage.exists():
            shutil.rmtree(stage)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
