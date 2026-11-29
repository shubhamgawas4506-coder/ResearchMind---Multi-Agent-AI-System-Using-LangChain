from pathlib import Path

from researchmind.rag.chunking import chunk_text


def ingest_document(path):

    path = Path(path)

    if path.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("Document exceeds 20 MB")

    suffix = path.suffix.lower()
    pages = []

    if suffix == ".pdf":

        import pymupdf

        with pymupdf.open(path) as document:

            if len(document) > 200:
                raise ValueError("PDF exceeds 200 pages")

            for index, page in enumerate(document, 1):
                pages.append((index, page.get_text()))

    elif suffix in {".txt", ".md"}:

        pages.append((
            1,
            path.read_text(
                encoding="utf-8",
                errors="replace"
            )
        ))

    else:
        raise ValueError("Unsupported document format")

    output = []

    for page_number, text in pages:

        for index, chunk in enumerate(chunk_text(text)):

            output.append({
                "document": path.name,
                "page": page_number,
                "chunk": index,
                "content": chunk
            })

    return output
