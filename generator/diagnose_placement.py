import ast
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])

parser_file = (
    root / "legacy" / "generator" /
    "extract_kicad.py"
)

tree = ast.parse(
    parser_file.read_text(encoding="utf-8-sig")
)

selected = []

for node in tree.body:
    if isinstance(node, (
        ast.Import,
        ast.ImportFrom,
        ast.FunctionDef
    )):
        selected.append(node)

    elif isinstance(node, ast.Assign):
        if any(
            isinstance(target, ast.Name)
            and target.id == "TOKEN"
            for target in node.targets
        ):
            selected.append(node)

namespace = {
    "__name__": "geometry_diagnostic",
    "__file__": str(parser_file)
}

exec(
    compile(
        ast.Module(body=selected, type_ignores=[]),
        str(parser_file),
        "exec"
    ),
    namespace
)

parse = namespace["parse_sexpr"]

def children(node, name):
    return [
        item for item in node
        if isinstance(item, list)
        and item
        and item[0] == name
    ]

targets = {
    "UNO-Q": {
        "JANALOG1", "JDIGITAL1", "QWIIC1"
    },
    "VENTUNO-Q": {
        "JANALOG", "JDIGITAL", "J13"
    }
}

report = []

for board, references in targets.items():
    print(f"\n=== {board} ===")

    source = (
        root / "sources" / "Arduino" /
        board / "converted" /
        f"{board}.kicad_pcb"
    )

    parsed = parse(
        source.read_text(encoding="utf-8-sig")
    )

    if (
        len(parsed) == 1
        and isinstance(parsed[0], list)
    ):
        parsed = parsed[0]

    found = set()

    for footprint in children(parsed, "footprint"):
        reference = None

        for prop in children(footprint, "property"):
            if len(prop) >= 3 and prop[1] == "Reference":
                reference = prop[2]

        if not reference:
            for text in children(footprint, "fp_text"):
                if len(text) >= 3 and text[1] == "reference":
                    reference = text[2]

        if reference not in references:
            continue

        found.add(reference)

        fields = []

        for item in footprint:
            if not isinstance(item, list) or not item:
                continue

            if item[0] in {
                "pad", "fp_line", "fp_poly",
                "fp_arc", "fp_circle", "fp_rect",
                "zone", "model", "group"
            }:
                continue

            fields.append(item)

        pads = children(footprint, "pad")

        record = {
            "board": board,
            "reference": reference,
            "footprint_fields": fields,
            "first_three_pads": pads[:3]
        }

        report.append(record)

        print(json.dumps(record, indent=2))

    missing = references - found

    if missing:
        raise RuntimeError(
            f"Missing references: {sorted(missing)}"
        )

    del parsed

output = (
    root / "validation" /
    "footprint-placement-diagnostic.json"
)

output.write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)

print("\nDiagnostic records:", len(report))
print("Output:", output)
print("Existing components unchanged.")
