import sys
import pathlib
import importlib.util

root = pathlib.Path(sys.argv[1])

if importlib.util.find_spec("pymupdf"):
    import pymupdf
    backend = "pymupdf"
elif importlib.util.find_spec("fitz"):
    import fitz as pymupdf
    backend = "fitz"
elif importlib.util.find_spec("pypdf"):
    from pypdf import PdfReader
    backend = "pypdf"
else:
    raise SystemExit("No qualified PDF extraction backend found.")

print("PDF backend:", backend)

for path in sorted(root.glob("*.pdf")):
    try:
        pages = []

        if backend == "pypdf":
            reader = PdfReader(path)
            for index, page in enumerate(reader.pages, 1):
                pages.append(
                    f"\n--- PAGE {index} ---\n"
                    + (page.extract_text() or "")
                )
        else:
            with pymupdf.open(path) as document:
                for index, page in enumerate(document, 1):
                    pages.append(
                        f"\n--- PAGE {index} ---\n"
                        + page.get_text()
                    )

        output = path.with_suffix(".txt")
        output.write_text(
            "\n".join(pages),
            encoding="utf-8"
        )

        print("EXTRACTED:", output.name)

    except Exception as exc:
        print("FAILED:", path.name, str(exc))
