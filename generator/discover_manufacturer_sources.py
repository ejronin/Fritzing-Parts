import hashlib
import json
import re
import sys
import urllib.request
import urllib.parse
from pathlib import Path
from html.parser import HTMLParser

root = Path(sys.argv[1])
legacy = Path(sys.argv[2])

boards = {
    "UNO-Q": {
        "page": "https://docs.arduino.cc/hardware/uno-q/",
        "manual": "https://docs.arduino.cc/tutorials/uno-q/user-manual/"
    },
    "VENTUNO-Q": {
        "page": "https://docs.arduino.cc/hardware/ventuno-q/",
        "manual": "https://docs.arduino.cc/tutorials/ventuno-q/user-manual/"
    }
}

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

def fetch(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Fritzing-Engineering-Library/1.0"
        }
    )

    with urllib.request.urlopen(
        request, timeout=90
    ) as response:
        return response.read()

def sha(data):
    return hashlib.sha256(data).hexdigest()

receipt = []

for board, config in boards.items():
    destination = root / "sources" / "Arduino" / board
    destination.mkdir(parents=True, exist_ok=True)

    links = set()

    for kind, url in config.items():
        try:
            raw = fetch(url)

            (destination / f"{kind}.html").write_bytes(raw)

            parser = Links()
            parser.feed(raw.decode("utf-8", errors="replace"))

            for href in parser.links:
                absolute = urllib.parse.urljoin(url, href)
                parsed = urllib.parse.urlparse(absolute)

                if parsed.scheme != "https":
                    continue

                if parsed.hostname not in {
                    "docs.arduino.cc",
                    "content.arduino.cc"
                }:
                    continue

                if re.search(
                    r"\.(pdf|zip|step|stp|brd|sch|dxf)$",
                    parsed.path,
                    re.I
                ):
                    links.add(absolute)

        except Exception as exc:
            print(f"WARNING: {board}: {exc}")

    for url in sorted(links):
        print(f"{board}: {url}")

    record = {
        "board": board,
        "official_pages": config,
        "resource_urls": sorted(links)
    }

    receipt.append(record)

    (destination / "resource-manifest.json").write_text(
        json.dumps(record, indent=2),
        encoding="utf-8"
    )

    # Preserve previously downloaded UNO Q documents.

    if board == "UNO-Q":
        for filename in ("datasheet.pdf", "pinout.pdf"):
            original = (
                legacy / "sources" / "Arduino" /
                "UNO-Q" / filename
            )

            target = destination / filename

            if original.is_file() and not target.exists():
                target.write_bytes(original.read_bytes())

                print(
                    f"PRESERVED: {filename}: "
                    f"{sha(target.read_bytes())}"
                )

(root / "validation" / "manufacturer-resources.json").write_text(
    json.dumps(receipt, indent=2),
    encoding="utf-8"
)

print("\nManufacturer resource discovery complete.")
