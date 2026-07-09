"""Turns an uploaded receipt file (image or PDF) into raw text.

Images go straight through Tesseract. PDFs first try a plain text
extraction (works for "digital" receipts, e.g. emailed PDF invoices);
if that yields almost nothing we fall back to rendering each page as an
image and OCR'ing it, which handles scanned/photographed PDFs.
"""
import os

from PIL import Image, ImageOps
import pytesseract

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}
PDF_EXTENSIONS = {".pdf"}

# Below this many characters, a "digital" PDF text layer is considered
# absent/unusable and we fall back to OCR instead.
_MIN_DIGITAL_TEXT_CHARS = 40


def _preprocess(image: Image.Image) -> Image.Image:
    """Light preprocessing to improve OCR accuracy on phone-camera photos."""
    image = ImageOps.exif_transpose(image)
    image = image.convert("L")  # grayscale
    # Upscale small images; Tesseract does better with more pixels.
    if max(image.size) < 1600:
        scale = 1600 / max(image.size)
        image = image.resize(
            (int(image.width * scale), int(image.height * scale)), Image.LANCZOS
        )
    return image


# Receipts are a single narrow column of text; the default page-segmentation
# mode tries to detect multiple columns and badly reorders/splits price
# digits onto their own lines. PSM 6 ("assume a single uniform block of
# text") reads them top-to-bottom, left-to-right instead.
_TESSERACT_CONFIG = "--psm 6"


def extract_text_from_image(path: str) -> str:
    image = Image.open(path)
    image = _preprocess(image)
    return pytesseract.image_to_string(image, config=_TESSERACT_CONFIG)


def extract_text_from_pdf(path: str) -> str:
    text = ""
    try:
        from pdfminer.high_level import extract_text as pdfminer_extract_text

        text = pdfminer_extract_text(path) or ""
    except Exception:
        text = ""

    if len(text.strip()) >= _MIN_DIGITAL_TEXT_CHARS:
        return text

    # Scanned PDF: render pages to images and OCR each one.
    from pdf2image import convert_from_path

    pages = convert_from_path(path)
    ocr_text_parts = []
    for page in pages:
        page = _preprocess(page)
        ocr_text_parts.append(pytesseract.image_to_string(page, config=_TESSERACT_CONFIG))
    return "\n".join(ocr_text_parts)


def extract_text(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXTENSIONS:
        return extract_text_from_pdf(path)
    if ext in IMAGE_EXTENSIONS:
        return extract_text_from_image(path)
    raise ValueError(f"Unsupported file type: {ext}")
