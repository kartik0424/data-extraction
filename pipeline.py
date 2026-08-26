"""
Pipeline — Chains ingestion → preprocessing → OCR → classification & field mapping.

Input:  File bytes + filename
Output: Complete document result with OCR text, confidence scores, document classification,
        and extracted structured key-value fields.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import config
from ingestion.ingest import ingest_file
from preprocessing.preprocess import preprocess_image
from ocr.extract import extract_text
from classification.classifier import classify_document
from classification.field_mapper import map_fields

logger = logging.getLogger(__name__)


def process_document(file_bytes: bytes, filename: str) -> dict:
    """
    Run the full pipeline: ingest → preprocess → OCR → classify → map fields.

    Args:
        file_bytes: Raw bytes of the uploaded file
        filename:   Original filename

    Returns:
        dict with:
            - doc_id, timestamp, page_count
            - pages: list of per-page results
            - classification: document type & confidence
            - structured_fields: key-value dictionary of extracted fields
            - summary: aggregate stats
    """
    start_time = datetime.now(timezone.utc)
    logger.info(f"=== Pipeline start: {filename} ===")

    # Step 1: Ingest
    logger.info("Step 1/4: Ingestion")
    ingest_result = ingest_file(file_bytes, filename)
    doc_id = ingest_result["doc_id"]
    page_paths = ingest_result["pages"]

    # Step 2 & 3: Preprocess + OCR each page
    page_results = []
    all_text_parts = []
    total_words = 0
    total_low_confidence = 0
    all_confidences = []

    for i, page_path in enumerate(page_paths, start=1):
        logger.info(f"Step 2/4: Preprocessing page {i}/{len(page_paths)}")
        try:
            cleaned_path = preprocess_image(page_path, doc_id, i)
        except Exception as e:
            logger.error(f"Preprocessing failed for page {i}: {e}")
            cleaned_path = page_path
            logger.info("Falling back to original image for OCR")

        logger.info(f"Step 3/4: OCR page {i}/{len(page_paths)}")
        try:
            ocr_result = extract_text(cleaned_path, doc_id, i)
        except Exception as e:
            logger.error(f"OCR failed for page {i}: {e}")
            ocr_result = {
                "doc_id": doc_id,
                "page": i,
                "full_text": "",
                "blocks": [],
                "words": [],
                "word_count": 0,
                "avg_confidence": 0,
                "low_confidence_words": [],
                "low_confidence_count": 0,
                "error": str(e),
            }

        page_results.append({
            "page_num": i,
            "raw_image_path": page_path,
            "preprocessed_image_path": cleaned_path,
            "ocr": ocr_result,
        })

        all_text_parts.append(ocr_result.get("full_text", ""))
        total_words += ocr_result.get("word_count", 0)
        total_low_confidence += ocr_result.get("low_confidence_count", 0)
        if ocr_result.get("avg_confidence", 0) > 0:
            all_confidences.append(ocr_result["avg_confidence"])

    combined_text = "\n\n--- Page Break ---\n\n".join(all_text_parts)

    # Step 4: Classification & Field Mapping
    logger.info("Step 4/4: Classification & Field Mapping")
    classification = classify_document(combined_text)
    structured_fields = map_fields(
        combined_text,
        classification["template_id"],
        page_results[0]["ocr"].get("blocks", []) if page_results else []
    )

    # Save structured json
    output_dir = config.DATA_OCR_DIR / doc_id
    output_dir.mkdir(parents=True, exist_ok=True)
    structured_path = output_dir / "page_001_structured.json"

    structured_record = {
        "doc_id": doc_id,
        "classification": classification,
        "structured_fields": structured_fields,
    }

    with open(structured_path, "w", encoding="utf-8") as f:
        json.dump(structured_record, f, ensure_ascii=False, indent=2)
    logger.info(f"Saved structured field mappings: {structured_path}")

    # Aggregate
    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
    overall_confidence = (
        round(sum(all_confidences) / len(all_confidences), 4)
        if all_confidences else 0
    )

    result = {
        "doc_id": doc_id,
        "filename": filename,
        "timestamp": ingest_result["timestamp"],
        "original_path": ingest_result["original_path"],
        "page_count": len(page_results),
        "pages": page_results,
        "classification": classification,
        "structured_fields": structured_fields,
        "summary": {
            "combined_text": combined_text,
            "total_words": total_words,
            "overall_avg_confidence": overall_confidence,
            "total_low_confidence_words": total_low_confidence,
            "processing_time_seconds": round(elapsed, 2),
        },
    }

    logger.info(
        f"=== Pipeline complete: {doc_id} — Classified as '{classification['template_name']}', "
        f"{len(page_results)} pages, {total_words} words, "
        f"confidence: {overall_confidence:.2%}, {elapsed:.1f}s ==="
    )

    return result
