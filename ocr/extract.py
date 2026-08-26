"""
Module 3 — Text Extraction (OCR)

Uses Google Cloud Vision API (REST endpoint) with DOCUMENT_TEXT_DETECTION
to extract text from cleaned images. Includes Marathi/Devanagari language hint.

Saves both the raw API response (audit trail) and a parsed structured output.

Input:  Path to preprocessed image + doc_id + page number
Output: dict with full_text, per-word details, confidence scores
"""

import base64
import json
import logging
from pathlib import Path

import requests

import config

logger = logging.getLogger(__name__)

# Google Vision API endpoint
VISION_API_URL = "https://vision.googleapis.com/v1/images:annotate"


def _build_request_body(image_bytes: bytes) -> dict:
    """
    Build the JSON request body for the Vision API.
    Uses DOCUMENT_TEXT_DETECTION with Marathi language hint.
    """
    return {
        "requests": [
            {
                "image": {
                    "content": base64.b64encode(image_bytes).decode("utf-8")
                },
                "features": [
                    {
                        "type": "DOCUMENT_TEXT_DETECTION",
                        "maxResults": 1
                    }
                ],
                "imageContext": {
                    "languageHints": ["mr"]  # Marathi / Devanagari
                }
            }
        ]
    }


def _call_vision_api(image_bytes: bytes) -> dict:
    """
    Call Google Cloud Vision API and return the raw JSON response.
    Raises an exception if the API call fails.
    """
    api_key = config.GOOGLE_API_KEY
    if not api_key or api_key == "your-api-key-here":
        raise ValueError(
            "Google Cloud Vision API key not configured. "
            "Set GOOGLE_API_KEY in your .env file."
        )

    url = f"{VISION_API_URL}?key={api_key}"
    body = _build_request_body(image_bytes)

    logger.info("Calling Google Vision API (DOCUMENT_TEXT_DETECTION)...")
    response = requests.post(url, json=body, timeout=60)

    if response.status_code != 200:
        raise RuntimeError(
            f"Vision API error (HTTP {response.status_code}): {response.text}"
        )

    result = response.json()

    # Check for API-level errors
    if "error" in result:
        raise RuntimeError(f"Vision API error: {result['error']}")

    responses = result.get("responses", [])
    if not responses:
        raise RuntimeError("Vision API returned empty responses list")

    if "error" in responses[0]:
        raise RuntimeError(f"Vision API error: {responses[0]['error']}")

    return result


def _parse_vertices(vertices: list[dict]) -> dict:
    """Convert Vision API vertex list to a bounding box dict."""
    if not vertices:
        return {"x": 0, "y": 0, "w": 0, "h": 0}

    xs = [v.get("x", 0) for v in vertices]
    ys = [v.get("y", 0) for v in vertices]
    return {
        "x": min(xs),
        "y": min(ys),
        "w": max(xs) - min(xs),
        "h": max(ys) - min(ys),
    }


def _parse_response(raw_response: dict, doc_id: str, page_num: int) -> dict:
    """
    Parse the Vision API response into a structured format with
    full text, per-block and per-word details, and confidence scores.
    """
    annotation = raw_response["responses"][0]

    # Full text from the simpler text_annotations (first entry = full text)
    text_annotations = annotation.get("textAnnotations", [])
    full_text = text_annotations[0]["description"] if text_annotations else ""

    # Detailed page-level data from fullTextAnnotation
    full_text_annotation = annotation.get("fullTextAnnotation", {})
    pages = full_text_annotation.get("pages", [])

    blocks = []
    words = []
    all_confidences = []

    for page in pages:
        for block in page.get("blocks", []):
            block_text_parts = []
            block_confidence = block.get("confidence", 0)

            for paragraph in block.get("paragraphs", []):
                for word in paragraph.get("words", []):
                    # Build word text from symbols
                    word_text = ""
                    for symbol in word.get("symbols", []):
                        word_text += symbol.get("text", "")

                    word_confidence = word.get("confidence", 0)
                    word_bbox = _parse_vertices(
                        word.get("boundingBox", {}).get("vertices", [])
                    )

                    words.append({
                        "text": word_text,
                        "confidence": round(word_confidence, 4),
                        "bounding_box": word_bbox,
                    })

                    all_confidences.append(word_confidence)
                    block_text_parts.append(word_text)

            block_bbox = _parse_vertices(
                block.get("boundingBox", {}).get("vertices", [])
            )
            blocks.append({
                "text": " ".join(block_text_parts),
                "confidence": round(block_confidence, 4),
                "bounding_box": block_bbox,
            })

    # Calculate aggregate stats
    avg_confidence = (
        round(sum(all_confidences) / len(all_confidences), 4)
        if all_confidences else 0
    )

    threshold = config.CONFIDENCE_THRESHOLD
    low_confidence_words = [
        {"text": w["text"], "confidence": w["confidence"]}
        for w in words
        if w["confidence"] < threshold
    ]

    return {
        "doc_id": doc_id,
        "page": page_num,
        "full_text": full_text,
        "blocks": blocks,
        "words": words,
        "word_count": len(words),
        "avg_confidence": avg_confidence,
        "confidence_threshold": threshold,
        "low_confidence_words": low_confidence_words,
        "low_confidence_count": len(low_confidence_words),
    }


def extract_text(image_path: str, doc_id: str, page_num: int) -> dict:
    """
    Main OCR entry point.

    Reads a preprocessed image, calls Google Vision API, parses the response,
    and saves both raw and parsed outputs to the audit trail.

    Args:
        image_path: Path to the preprocessed image
        doc_id:     Document identifier
        page_num:   Page number (1-indexed)

    Returns:
        dict with full_text, blocks, words, confidence scores
    """
    logger.info(f"OCR extraction: {doc_id} page {page_num}")

    # Read image bytes
    img_path = Path(image_path)
    if not img_path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    image_bytes = img_path.read_bytes()
    logger.info(f"Image size: {len(image_bytes)} bytes")

    # Call Vision API
    raw_response = _call_vision_api(image_bytes)

    # Create output directory
    output_dir = config.DATA_OCR_DIR / doc_id
    output_dir.mkdir(parents=True, exist_ok=True)

    # Save raw API response (permanent audit trail)
    raw_path = output_dir / f"page_{page_num:03d}_raw.json"
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(raw_response, f, ensure_ascii=False, indent=2)
    logger.info(f"Saved raw OCR response: {raw_path}")

    # Parse into structured format
    parsed = _parse_response(raw_response, doc_id, page_num)

    # Save parsed output
    parsed_path = output_dir / f"page_{page_num:03d}_parsed.json"
    with open(parsed_path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False, indent=2)
    logger.info(f"Saved parsed OCR output: {parsed_path}")

    # Log summary
    logger.info(
        f"OCR complete: {parsed['word_count']} words, "
        f"avg confidence: {parsed['avg_confidence']:.2%}, "
        f"{parsed['low_confidence_count']} low-confidence words"
    )

    return parsed
