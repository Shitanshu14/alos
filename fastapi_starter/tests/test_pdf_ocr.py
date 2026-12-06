import pytest
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter

from app.services import pdf_ocr
from app.services.text_extraction import TextExtractionError, extract_text
from conftest import wait_for_chapter_ready


@pytest.fixture
def scanned_page(tmp_path):
    image = Image.new("RGB", (1200, 800), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=46)
    lines = (
        "Photosynthesis converts sunlight into energy.",
        "Plants absorb water through their roots.",
        "Leaves use sunlight and carbon dioxide.",
        "Plants release oxygen during photosynthesis.",
    )
    for index, line in enumerate(lines):
        draw.text((50, 100 + 90 * index), line, fill="black", font=font)
    path = tmp_path / "scanned.pdf"
    image.save(path)
    return path


def test_scanned_pdf_reports_missing_ocr(scanned_page, monkeypatch):
    monkeypatch.setattr(pdf_ocr, "tesseract_command", lambda: None)
    with pytest.raises(TextExtractionError, match="Tesseract OCR is required"):
        extract_text(str(scanned_page), "pdf")


@pytest.mark.skipif(not pdf_ocr.tesseract_command(), reason="Tesseract is not installed")
def test_mixed_pdf_upload_and_ocr(client, make_user, unrelated_pdf, scanned_page, tmp_path, monkeypatch):
    monkeypatch.setenv("OCR_LANGUAGES", "eng")
    mixed = tmp_path / "mixed.pdf"
    writer = PdfWriter()
    writer.append(unrelated_pdf)
    writer.append(scanned_page)
    writer.write(mixed)
    text = extract_text(str(mixed), "pdf")
    native_text = extract_text(str(unrelated_pdf), "pdf")
    assert text.startswith(native_text)
    assert "Photosynthesis converts sunlight into energy." in text[len(native_text):]

    _, headers = make_user("teacher")
    response = client.post(
        "/chapters/upload", headers=headers,
        data={"class_name": "Class 6", "subject": "Science", "chapter_name": "Scanned Photosynthesis"},
        files={"file": ("scanned.pdf", scanned_page.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    assert wait_for_chapter_ready(client, headers, response.json()["id"], timeout=60) == "ready"
