"""
Module 7 — Data Structuring & Export

Exports document OCR results into JSON, CSV, and Excel formats.
Ensures Devanagari/Marathi characters render correctly in Excel by using
utf-8-sig encoding for CSV and native pandas Excel writers.
Includes structured schema field mappings when available.
"""

import io
import json
import logging
from pathlib import Path
import pandas as pd

import config

logger = logging.getLogger(__name__)


def _load_document_pages(doc_id: str) -> list[dict]:
    """Load all parsed page JSONs for a given document. Merges verified data if present."""
    ocr_dir = config.DATA_OCR_DIR / doc_id
    if not ocr_dir.exists():
        raise FileNotFoundError(f"No OCR data found for document: {doc_id}")

    pages = []
    for parsed_file in sorted(ocr_dir.glob("*_parsed.json")):
        try:
            with open(parsed_file, "r", encoding="utf-8") as f:
                page_data = json.load(f)

            # Check if human-verified version exists
            page_num = page_data.get("page", 1)
            verified_file = ocr_dir / f"page_{page_num:03d}_verified.json"
            if verified_file.exists():
                try:
                    with open(verified_file, "r", encoding="utf-8") as vf:
                        verified_data = json.load(vf)
                        page_data["full_text"] = verified_data.get("full_text", page_data.get("full_text", ""))
                        if "blocks" in verified_data:
                            page_data["blocks"] = verified_data["blocks"]
                        page_data["is_verified"] = True
                        page_data["reviewed_at"] = verified_data.get("reviewed_at")
                except Exception as ve:
                    logger.error(f"Error loading verified file {verified_file}: {ve}")

            pages.append(page_data)
        except Exception as e:
            logger.error(f"Error loading {parsed_file}: {e}")

    if not pages:
        raise FileNotFoundError(f"No valid parsed pages found for document: {doc_id}")

    return pages


def _load_structured_data(doc_id: str) -> tuple[dict, dict]:
    """Load classification and structured fields for document if present."""
    ocr_dir = config.DATA_OCR_DIR / doc_id
    structured_file = ocr_dir / "page_001_structured.json"
    verified_file = ocr_dir / "page_001_verified.json"

    classification = {"template_id": "generic_document", "template_name": "Generic Document", "confidence": 0.0}
    structured_fields = {}

    if structured_file.exists():
        try:
            with open(structured_file, "r", encoding="utf-8") as sf:
                data = json.load(sf)
                classification = data.get("classification", classification)
                structured_fields = data.get("structured_fields", {})
        except Exception as e:
            logger.error(f"Error loading structured file {structured_file}: {e}")

    if verified_file.exists():
        try:
            with open(verified_file, "r", encoding="utf-8") as vf:
                v_data = json.load(vf)
                if "structured_fields" in v_data and v_data["structured_fields"]:
                    structured_fields = v_data["structured_fields"]
        except Exception as ve:
            logger.error(f"Error loading verified structured fields from {verified_file}: {ve}")

    return classification, structured_fields


def export_document_json(doc_id: str) -> dict:
    """
    Get full OCR extraction details as a structured JSON/dict.
    Includes classification, structured fields, overall metadata, and per-page detailed words.
    """
    pages = _load_document_pages(doc_id)
    classification, structured_fields = _load_structured_data(doc_id)

    combined_text = "\n\n".join(p.get("full_text", "") for p in pages)
    total_words = sum(p.get("word_count", 0) for p in pages)
    confidences = [p["avg_confidence"] for p in pages if p.get("avg_confidence", 0) > 0]
    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0

    return {
        "doc_id": doc_id,
        "page_count": len(pages),
        "classification": classification,
        "structured_fields": structured_fields,
        "summary": {
            "combined_text": combined_text,
            "total_words": total_words,
            "overall_avg_confidence": avg_conf,
        },
        "pages": pages,
    }


def _get_words_dataframe(pages: list[dict]) -> pd.DataFrame:
    """Flatten OCR pages structure into a flat pandas DataFrame of words."""
    word_records = []
    for page in pages:
        page_num = page.get("page", 1)
        for w in page.get("words", []):
            bbox = w.get("bounding_box", {})
            word_records.append({
                "Page": page_num,
                "Word": w.get("text", ""),
                "Confidence": w.get("confidence", 0.0),
                "BBox_X": bbox.get("x", 0),
                "BBox_Y": bbox.get("y", 0),
                "BBox_W": bbox.get("w", 0),
                "BBox_H": bbox.get("h", 0),
            })
    return pd.DataFrame(word_records)


def export_document_csv(doc_id: str) -> bytes:
    """
    Export detailed word lists of a document as a CSV.
    Uses UTF-8 with BOM (utf-8-sig) to ensure Marathi text displays properly in Excel.
    """
    pages = _load_document_pages(doc_id)
    df = _get_words_dataframe(pages)

    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False, encoding="utf-8-sig")
    return csv_buffer.getvalue().encode("utf-8-sig")


def export_document_excel(doc_id: str) -> bytes:
    """
    Export document data to a multi-sheet Excel file.
    Sheet 1: Summary metadata
    Sheet 2: Structured Fields (Key-Value Schema Mapping)
    Sheet 3: Detailed word-by-word list
    """
    pages = _load_document_pages(doc_id)
    classification, structured_fields = _load_structured_data(doc_id)
    df_words = _get_words_dataframe(pages)

    combined_text = "\n\n".join(p.get("full_text", "") for p in pages)
    total_words = sum(p.get("word_count", 0) for p in pages)
    confidences = [p["avg_confidence"] for p in pages if p.get("avg_confidence", 0) > 0]
    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0

    summary_records = [
        {"Metric": "Document ID", "Value": doc_id},
        {"Metric": "Document Type", "Value": classification.get("template_name", "Generic Document")},
        {"Metric": "Classification Confidence", "Value": f"{classification.get('confidence', 0.0):.2%}"},
        {"Metric": "Page Count", "Value": len(pages)},
        {"Metric": "Total Word Count", "Value": total_words},
        {"Metric": "Overall Avg Confidence", "Value": f"{avg_conf:.2%}"},
        {"Metric": "Full Extracted Text", "Value": combined_text},
    ]
    df_summary = pd.DataFrame(summary_records)

    # Prepare structured fields sheet
    struct_records = []
    for field_key, meta in structured_fields.items():
        struct_records.append({
            "Field Key": field_key,
            "English Label": meta.get("label_en", field_key),
            "Marathi Label": meta.get("label_mr", field_key),
            "Extracted Value": meta.get("value", ""),
        })

    if struct_records:
        df_structured = pd.DataFrame(struct_records)
    else:
        df_structured = pd.DataFrame(columns=["Field Key", "English Label", "Marathi Label", "Extracted Value"])



    excel_buffer = io.BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        df_summary.to_excel(writer, sheet_name="Summary", index=False)
        df_structured.to_excel(writer, sheet_name="Structured Fields", index=False)
        df_words.to_excel(writer, sheet_name="Word Details", index=False)

    return excel_buffer.getvalue()


def export_batch_excel() -> bytes:
    """
    Compile all processed documents in the system into a single summary Excel spreadsheet.
    """
    ocr_dir = config.DATA_OCR_DIR
    batch_records = []

    if ocr_dir.exists():
        for doc_dir in sorted(ocr_dir.iterdir(), reverse=True):
            if doc_dir.is_dir() and doc_dir.name.startswith("doc_"):
                try:
                    pages = _load_document_pages(doc_dir.name)
                    classification, _ = _load_structured_data(doc_dir.name)
                    combined_text = "\n\n".join(p.get("full_text", "") for p in pages)
                    total_words = sum(p.get("word_count", 0) for p in pages)
                    confidences = [p["avg_confidence"] for p in pages if p.get("avg_confidence", 0) > 0]
                    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0

                    batch_records.append({
                        "Document ID": doc_dir.name,
                        "Document Type": classification.get("template_name", "Generic Document"),
                        "Total Pages": len(pages),
                        "Word Count": total_words,
                        "Avg Confidence": f"{avg_conf:.2%}",
                        "Full Extracted Text": combined_text,
                    })
                except Exception as e:
                    logger.error(f"Error processing batch record for {doc_dir.name}: {e}")

    if not batch_records:
        df_batch = pd.DataFrame(columns=["Document ID", "Document Type", "Total Pages", "Word Count", "Avg Confidence", "Full Extracted Text"])
    else:
        df_batch = pd.DataFrame(batch_records)

    excel_buffer = io.BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        df_batch.to_excel(writer, sheet_name="Batch Summary", index=False)

    return excel_buffer.getvalue()
