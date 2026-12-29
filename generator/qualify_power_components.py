import sys
import pathlib
import json
import re
import zipfile
import importlib.util
from html.parser import HTMLParser

if importlib.util.find_spec("pymupdf"):
    import pymupdf as fitz
else:
    import fitz

ROOT = pathlib.Path(sys.argv[1])
SOURCE = ROOT / "sources" / "power"
OUT = ROOT / "validation" / "power-qualification"

OUT.mkdir(parents=True, exist_ok=True)

class ProductParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.text.append(data.strip())

targets = {
    "samesky-pj-011a.pdf": [0, 1],
    "tensility-54-00151.pdf": [0, 1],
    "meanwell-gst60a.pdf": [1, 2],
}

for filename, pages in targets.items():
    with fitz.open(SOURCE / filename) as document:
        for index in pages:
            page = document[index]

            output = OUT / (
                pathlib.Path(filename).stem
                + f"-page-{index+1}.png"
            )

            page.get_pixmap(
                matrix=fitz.Matrix(3, 3),
                alpha=False
            ).save(output)

            print("EXTRACTED:", output.name)

parser = ProductParser()

parser.feed(
    (SOURCE / "pololu-4944.html").read_text(
        encoding="utf-8",
        errors="replace"
    )
)

text = "\n".join(parser.text)

(OUT / "pololu-4944.txt").write_text(
    text, encoding="utf-8"
)

def decode_private_font(text):
    return "".join(
        chr(ord(c) - 0xF000)
        if 0xF020 <= ord(c) <= 0xF07E
        else c
        for c in text
    )

meanwell = SOURCE / "meanwell-gst60a.txt"

(OUT / "meanwell-decoded.txt").write_text(
    decode_private_font(
        meanwell.read_text(encoding="utf-8")
    ),
    encoding="utf-8"
)

# Preserve existing component identities for deduplication.

installed = (
    pathlib.Path.home()
    / "AppData/Roaming/Fritzing/Fritzing/local_parts/user"
)

import xml.etree.ElementTree as ET

inventory = []

for path in sorted(installed.rglob("*.fzp")):
    root = ET.parse(path).getroot()

    inventory.append({
        "moduleId": root.get("moduleId"),
        "title": root.findtext("title"),
        "properties": {
            p.get("name"): p.text
            for p in root.findall("./properties/property")
        },
        "connector_count": len(
            root.findall("./connectors/connector")
        )
    })

(OUT / "installed-inventory.json").write_text(
    json.dumps(inventory, indent=2),
    encoding="utf-8"
)

archive = ROOT / "validation" / "power-qualification.zip"

with zipfile.ZipFile(
    archive, "w", zipfile.ZIP_DEFLATED
) as z:
    for path in sorted(OUT.iterdir()):
        if path.is_file():
            z.write(path, path.name)

print("Installed inventory:", len(inventory))
print("Qualification archive:", archive)
