"""
Module 1 — Document Ingestion

Accepts a scanned image or PDF, assigns a unique document ID,
saves the raw file, and splits PDFs into per-page images.

Input:  File bytes + original filename
Output: dict with doc_id, list of page image paths, original path, timestamp
"""

import uuid
import shutil
import logging
from pathlib import Path
from datetime import datetime, timezone

from PIL import Image

import config

logger = logging.getLogger(__name__)


def generate_doc_id() -> str:
    """Generate a unique document ID: doc_{YYYYMMDD_HHMMSS}_{short_uuid}"""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_id = uuid.uuid4().hex[:8]
    return f"doc_{timestamp}_{short_id}"


def _save_raw_file(file_bytes: bytes, filename: str, doc_dir: Path) -> Path:
    """Save the original uploaded file to the document's raw directory."""
    ext = Path(filename).suffix.lower()
    raw_path = doc_dir / f"original{ext}"
    raw_path.write_bytes(file_bytes)
    logger.info(f"Saved raw file: {raw_path} ({len(file_bytes)} bytes)")
    return raw_path


def _split_pdf_to_images(pdf_path: Path, doc_dir: Path) -> list[Path]:
    """
    Convert each page of a PDF to a PNG image.
    Uses PyMuPDF (fitz) for fast, zero-system-dependency PDF rendering.
    Falls back to pdf2image if PyMuPDF is unavailable.
    """
    page_paths = []
    try:
        import pymupdf as fitz  # PyMuPDF

        logger.info(f"Converting PDF using PyMuPDF (zero-binary dependency): {pdf_path}")
        doc = fitz.open(str(pdf_path))
        for i, page in enumerate(doc, start=1):
            # Render page at 300 DPI
            zoom = 300 / 72
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            page_path = doc_dir / f"page_{i:03d}.png"
            pix.save(str(page_path))
            page_paths.append(page_path)
            logger.info(f"  Page {i}: {page_path}")
        doc.close()
        return page_paths
    except Exception as e:
        logger.warning(f"PyMuPDF conversion failed or unavailable ({e}), trying pdf2image...")

    # Fallback to pdf2image
    from pdf2image import convert_from_path
    poppler_path = config.POPPLER_PATH
    logger.info(f"Converting PDF using pdf2image (poppler_path={poppler_path})")

    images = convert_from_path(
        str(pdf_path),
        dpi=300,
        poppler_path=poppler_path,
    )

    for i, img in enumerate(images, start=1):
        page_path = doc_dir / f"page_{i:03d}.png"
        img.save(str(page_path), "PNG")
        page_paths.append(page_path)
        logger.info(f"  Page {i}: {page_path}")

    return page_paths



def _handle_image(file_bytes: bytes, raw_path: Path, doc_dir: Path) -> list[Path]:
    """
    For image files, ensure they're valid and save as a single page.
    Converts to PNG if needed for consistency downstream.
    """
    page_path = doc_dir / "page_001.png"

    # Validate the image can be opened
    img = Image.open(raw_path)
    img.verify()  # Check it's a valid image

    # Re-open (verify() closes the file) and save as PNG
    img = Image.open(raw_path)
    img.save(str(page_path), "PNG")

    logger.info(f"  Single-page image saved: {page_path}")
    return [page_path]


def ingest_file(file_bytes: bytes, filename: str) -> dict:
    """
    Main ingestion entry point.

    Args:
        file_bytes: Raw bytes of the uploaded file
        filename:   Original filename (used for extension detection)

    Returns:
        dict with keys:
            - doc_id: str — unique document identifier
            - pages: list[str] — paths to per-page PNG images
            - original_path: str — path to saved raw file
            - timestamp: str — ISO-format ingestion time
            - page_count: int — number of pages
    """
    # Validate extension
    ext = Path(filename).suffix.lower()
    if ext not in config.SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file format: '{ext}'. "
            f"Supported: {sorted(config.SUPPORTED_EXTENSIONS)}"
        )

    # Generate ID and create directory
    doc_id = generate_doc_id()
    doc_dir = config.DATA_RAW_DIR / doc_id
    doc_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).isoformat()
    logger.info(f"Ingesting document: {filename} → {doc_id}")

    # Save raw file
    raw_path = _save_raw_file(file_bytes, filename, doc_dir)

    # Split into page images
    if ext in config.SUPPORTED_PDF_EXTENSIONS:
        page_paths = _split_pdf_to_images(raw_path, doc_dir)
    else:
        page_paths = _handle_image(file_bytes, raw_path, doc_dir)

    result = {
        "doc_id": doc_id,
        "pages": [str(p) for p in page_paths],
        "original_path": str(raw_path),
        "timestamp": timestamp,
        "page_count": len(page_paths),
    }

    logger.info(f"Ingestion complete: {doc_id} — {len(page_paths)} page(s)")
    return result
