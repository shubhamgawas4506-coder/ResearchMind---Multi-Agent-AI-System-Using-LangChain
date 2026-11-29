import base64
import binascii
from pathlib import Path


MAX_PDF_BYTES = 5 * 1024 * 1024


def save_pdf(encoded, directory):

    if len(encoded) > 7_000_000:
        raise ValueError("PDF exceeds upload limit")

    try:
        content = base64.b64decode(
            encoded,
            validate=True
        )
    except (ValueError, binascii.Error):
        raise ValueError("Invalid PDF encoding")

    if len(content) > MAX_PDF_BYTES:
        raise ValueError("PDF exceeds 5 MB")

    if not content.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF file")

    path = Path(directory) / "uploaded_document.pdf"
    path.write_bytes(content)

    import pymupdf

    try:

        with pymupdf.open(path) as document:

            if document.needs_pass:
                raise ValueError("Encrypted PDFs are unsupported")

            if len(document) > 100:
                raise ValueError("PDF exceeds 100 pages")

            total = 0

            for page in document:

                total += len(page.get_text())

                if total > 500_000:
                    raise ValueError("PDF text limit exceeded")

            if total == 0:
                raise ValueError(
                    "PDF has no extractable text"
                )

    except ValueError:
        raise

    except Exception as exc:
        raise ValueError("Invalid PDF document") from exc

    return path
