"""
Week 4 — PDF/DOCX text extraction service.

Pulls plain text out of an uploaded chapter file so it can be handed to
the AI understanding step (ai_service.py). Kept as a plain function (not
a class) - it's a stateless transformation: file on disk in, text out.
"""
import logging
from pathlib import Path

from pypdf import PdfReader
from docx import Document

from .pdf_ocr import recognize_pages

logger = logging.getLogger("app.services.text_extraction")


class TextExtractionError(Exception):
    """Raised when a chapter file's text cannot be extracted."""


def extract_text(file_path: str, file_type: str) -> str:
    """Extract plain text from a chapter file. file_type is 'pdf' or 'docx'
    (same value already stored on the Chapter row from the upload step)."""
    path = Path(file_path)
    if not path.exists():
        raise TextExtractionError(f"File not found on disk: {file_path}")

    file_type = file_type.lower()
    if file_type == "pdf":
        return _extract_pdf(path)
    elif file_type == "docx":
        return _extract_docx(path)
    else:
        raise TextExtractionError(f"Unsupported file type for extraction: {file_type}")


def _extract_pdf(path: Path) -> str:
    try:
        reader = PdfReader(str(path))
        pages_text = []
        ocr_indices = []
        for index, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            pages_text.append(text)
            if sum(char.isalpha() for char in text) < 20:
                contents = page.get_contents()
                if contents is not None and any(op in (b"Do", b"INLINE IMAGE") for _, op in contents.operations):
                    ocr_indices.append(index)
    except Exception as exc:
        logger.exception("Failed to extract text from PDF: %s", path)
        raise TextExtractionError("Could not read PDF. Check that the file opens and is unlocked.") from exc

    if len(ocr_indices) > 40:
        raise TextExtractionError("PDF has more than 40 pages requiring OCR. Split it into smaller uploads.")

    if ocr_indices:
        try:
            recognized = recognize_pages(path, ocr_indices)
        except ValueError as exc:
            raise TextExtractionError(str(exc)) from exc
        except Exception as exc:
            logger.exception("OCR failed for PDF: %s", path)
            raise TextExtractionError("Could not complete OCR for this PDF.") from exc
        for index, text in zip(ocr_indices, recognized, strict=True):
            if text:
                pages_text[index] = text

    text = "\n\n".join(pages_text).strip()
    if not text:
        raise TextExtractionError("No readable text found in PDF. Try a clearer scan.")
    return text


def _extract_docx(path: Path) -> str:
    try:
        doc = Document(str(path))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        text = "\n".join(paragraphs).strip()
    except Exception as exc:
        logger.exception("Failed to extract text from DOCX: %s", path)
        raise TextExtractionError(f"Could not read DOCX: {exc}") from exc

    if not text:
        raise TextExtractionError("No extractable text found in DOCX file")
    return text
