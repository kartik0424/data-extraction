"""
Module 6 — Human-in-the-Loop Review UI Data Manager

Handles data retrieval, confidence classification, persistence of
human-verified corrections, and structured field management.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import config

logger = logging.getLogger(__name__)


def get_review_payload(doc_id: str, page_num: int = 1) -> dict:
    """
    Get the complete review payload for a document page.
    Returns parsed OCR data, confidence flags, classification, structured fields,
    and any existing verified data.
    """
    ocr_dir = config.DATA_OCR_DIR / doc_id
    if not ocr_dir.exists():
        raise FileNotFoundError(f"Document not found: {doc_id}")

    parsed_path = ocr_dir / f"page_{page_num:03d}_parsed.json"
    verified_path = ocr_dir / f"page_{page_num:03d}_verified.json"
    structured_path = ocr_dir / f"page_{page_num:03d}_structured.json"

    if not parsed_path.exists():
        raise FileNotFoundError(f"Parsed OCR data not found for document {doc_id} page {page_num}")

    with open(parsed_path, "r", encoding="utf-8") as f:
        parsed_data = json.load(f)

    # Load structured data if present
    classification = {"template_id": "generic_document", "template_name": "Generic Document", "confidence": 0.0}
    structured_fields = {}
    if structured_path.exists():
        try:
            with open(structured_path, "r", encoding="utf-8") as sf:
                s_data = json.load(sf)
                classification = s_data.get("classification", classification)
                structured_fields = s_data.get("structured_fields", {})
        except Exception as e:
            logger.error(f"Error loading structured file {structured_path}: {e}")

    # Check if previously verified
    verified_data = None
    is_verified = False
    if verified_path.exists():
        try:
            with open(verified_path, "r", encoding="utf-8") as f:
                verified_data = json.load(f)
                is_verified = True
                if "structured_fields" in verified_data:
                    structured_fields = verified_data["structured_fields"]
        except Exception as e:
            logger.error(f"Error loading verified data from {verified_path}: {e}")

    # Tag words with confidence categories
    words = parsed_data.get("words", [])
    categorized_words = []
    for w in words:
        conf = w.get("confidence", 0.0)
        if conf < 0.70:
            level = "low"
        elif conf < config.CONFIDENCE_THRESHOLD:
            level = "medium"
        else:
            level = "high"

        categorized_words.append({
            "text": w.get("text", ""),
            "confidence": conf,
            "level": level,
            "bounding_box": w.get("bounding_box", {}),
        })

    # Prepare response payload
    return {
        "doc_id": doc_id,
        "page_num": page_num,
        "is_verified": is_verified,
        "classification": classification,
        "structured_fields": structured_fields,
        "full_text": verified_data.get("full_text", parsed_data.get("full_text", "")) if verified_data else parsed_data.get("full_text", ""),
        "blocks": verified_data.get("blocks", parsed_data.get("blocks", [])) if verified_data else parsed_data.get("blocks", []),
        "words": categorized_words,
        "avg_confidence": parsed_data.get("avg_confidence", 0.0),
        "verified_at": verified_data.get("reviewed_at") if verified_data else None,
        "image_url": f"/api/documents/{doc_id}/image/{page_num}",
    }


def save_verified_document(doc_id: str, page_num: int, verified_fields: dict) -> dict:
    """
    Save human corrections to `page_XXX_verified.json`.
    Does NOT modify `page_XXX_raw.json` or `page_XXX_parsed.json`.

    Args:
        doc_id: Document ID
        page_num: Page number
        verified_fields: Dictionary containing 'full_text', 'structured_fields', 'blocks', and optional notes

    Returns:
        dict: Success confirmation with saved path and timestamp
    """
    ocr_dir = config.DATA_OCR_DIR / doc_id
    if not ocr_dir.exists():
        raise FileNotFoundError(f"Document directory not found: {doc_id}")

    verified_path = ocr_dir / f"page_{page_num:03d}_verified.json"
    timestamp = datetime.now(timezone.utc).isoformat()

    record = {
        "doc_id": doc_id,
        "page": page_num,
        "status": "approved",
        "reviewed_at": timestamp,
        "full_text": verified_fields.get("full_text", ""),
        "structured_fields": verified_fields.get("structured_fields", {}),
        "blocks": verified_fields.get("blocks", []),
        "notes": verified_fields.get("notes", ""),
    }

    with open(verified_path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    logger.info(f"Saved human verification for {doc_id} page {page_num} -> {verified_path}")

    return {
        "status": "success",
        "doc_id": doc_id,
        "page": page_num,
        "reviewed_at": timestamp,
        "verified_path": str(verified_path),
    }
