"""Render scanned PDF pages and recognize their text with local Tesseract."""

import os
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from threading import Lock

import pypdfium2 as pdfium

# PDFium calls must be serialized across background jobs.
_render_lock = Lock()


def tesseract_command() -> str | None:
    configured = os.getenv("TESSERACT_CMD")
    if configured:
        return shutil.which(configured)
    command = shutil.which("tesseract")
    if command or os.name != "nt":
        return command
    for root in (os.getenv("LOCALAPPDATA"), os.getenv("ProgramFiles")):
        if root:
            for relative in ("Programs/Tesseract-OCR/tesseract.exe", "Tesseract-OCR/tesseract.exe"):
                candidate = Path(root) / relative
                if candidate.is_file():
                    return str(candidate)
    return None


def recognize_pages(path: Path, indices: list[int]) -> list[str]:
    command = tesseract_command()
    if not command:
        raise ValueError("Tesseract OCR is required for scanned PDF pages. Install it or set TESSERACT_CMD.")
    language = os.getenv("OCR_LANGUAGES", "eng+hin")
    tessdata = os.getenv("TESSDATA_PREFIX")
    if not tessdata and os.name == "nt" and (local := os.getenv("LOCALAPPDATA")):
        local_data = Path(local) / "ALOS" / "tessdata"
        if local_data.is_dir():
            tessdata = str(local_data)
    data_args = ["--tessdata-dir", tessdata] if tessdata else []
    options = {"capture_output": True, "timeout": 30}
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    languages = subprocess.run([command, "--list-langs", *data_args], **options, env=env)
    installed = set(languages.stdout.decode("utf-8", errors="replace").splitlines())
    missing = set(language.split("+")) - installed
    if languages.returncode or missing:
        raise ValueError(f"Tesseract language data unavailable: {', '.join(sorted(missing)) or language}.")

    results = []
    for index in indices:
        with _render_lock, pdfium.PdfDocument(path) as pdf:
            page = pdf[index]
            width, height = page.get_size()
            if width <= 0 or height <= 0:
                raise ValueError(f"PDF page {index + 1} has invalid dimensions.")
            scale = min(300 / 72, 4096 / max(width, height))
            bitmap = page.render(scale=scale, grayscale=True)
            with bitmap.to_pil() as image, BytesIO() as encoded:
                image.save(encoded, format="PNG", dpi=(round(scale * 72),) * 2)
                png = encoded.getvalue()
        try:
            result = subprocess.run(
                [command, "stdin", "stdout", "-l", language, *data_args],
                input=png,
                env=env,
                **options,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"OCR timed out on PDF page {index + 1}.") from exc
        if result.returncode:
            raise ValueError(f"OCR could not read PDF page {index + 1}.")
        results.append(result.stdout.decode("utf-8", errors="replace").strip())
    return results
