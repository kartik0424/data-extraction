"""
Module 4 — Rule-Based Document Classifier

Analyzes extracted OCR text, scores keyword matches against defined document templates,
and identifies the document type with a classification confidence score.
"""

import logging
from classification.templates import TEMPLATES, GENERIC_TEMPLATE

logger = logging.getLogger(__name__)


def classify_document(text: str) -> dict:
    """
    Classify document based on keyword presence in the extracted text.

    Args:
        text: Full extracted OCR text of the document

    Returns:
        dict: Classification results including template_id, template_name,
              template_name_mr, confidence, and keyword_matches
    """
    if not text or not text.strip():
        logger.warning("Empty text passed to classifier — returning generic document")
        return {
            "template_id": GENERIC_TEMPLATE["id"],
            "template_name": GENERIC_TEMPLATE["name"],
            "template_name_mr": GENERIC_TEMPLATE["name_mr"],
            "confidence": 0.0,
            "matched_keywords": [],
        }

    text_lower = text.lower()
    best_match = None
    max_score = 0
    best_keywords = []

    for template_id, t_def in TEMPLATES.items():
        matched = []
        score = 0

        for keyword in t_def["keywords"]:
            if keyword.lower() in text_lower:
                matched.append(keyword)
                # Primary title matches get extra weight
                if keyword in ["जन्म प्रमाणपत्र", "७/१२", "7/12", "जन्म", "अर्ज"]:
                    score += 2
                else:
                    score += 1

        if score > max_score:
            max_score = score
            best_match = t_def
            best_keywords = matched

    if best_match and max_score > 0:
        # Normalize confidence score between 0.5 and 1.0 based on keyword count
        conf = min(1.0, 0.5 + (max_score * 0.1))
        logger.info(
            f"Classified document as '{best_match['name']}' ({best_match['id']}) "
            f"with confidence {conf:.2%} (Matched: {best_keywords})"
        )
        return {
            "template_id": best_match["id"],
            "template_name": best_match["name"],
            "template_name_mr": best_match["name_mr"],
            "confidence": round(conf, 4),
            "matched_keywords": best_keywords,
        }

    logger.info("No template keywords matched — returning Generic Document")
    return {
        "template_id": GENERIC_TEMPLATE["id"],
        "template_name": GENERIC_TEMPLATE["name"],
        "template_name_mr": GENERIC_TEMPLATE["name_mr"],
        "confidence": 0.30,
        "matched_keywords": [],
    }
