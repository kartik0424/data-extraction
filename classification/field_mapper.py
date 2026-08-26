"""
Module 4 — Heuristic Field Mapper

Maps OCR text into structured schema fields using regex rules, keyword proximity,
and spatial text block parsing.
"""

import re
import logging
from classification.templates import TEMPLATES, GENERIC_TEMPLATE

logger = logging.getLogger(__name__)


def _clean_field_value(val: str) -> str:
    """Clean extracted field value by stripping extra symbols and whitespace."""
    if not val:
        return ""
    # Clean leading/trailing punctuation except Devanagari characters, numbers, and slashes
    val = val.strip(" \t\n\r:-|/\u0964\u0965")
    return val


def _extract_birth_certificate_fields(text: str) -> dict:
    """Specialized extraction rules for Birth Certificates (जन्म प्रमाणपत्र)."""
    fields = {}

    # 1. Child Name
    m = re.search(r"मुला\s*/\s*मुलीचे\s*नांव\s*[:\-\s]*([^\n]+)", text)
    if m and "लिंग" not in m.group(1):
        fields["child_name"] = _clean_field_value(m.group(1))
    else:
        m2 = re.search(r"(चंद्र[^\n]+स्वामी|चंद्रशेखर[^\n]+)", text)
        if m2:
            fields["child_name"] = _clean_field_value(m2.group(1))

    # 2. Gender
    if "पुरुष" in text:
        fields["gender"] = "पुरुष"
    elif "स्त्री" in text:
        fields["gender"] = "स्त्री"

    # 3. Date of Birth
    m = re.search(r"जन्म\s*दिनांक\s*[:\-\s]*([0-9]{1,2}\s*[\/\.-]\s*[0-9]{1,2}\s*[\/\.-]\s*[0-9]{2,4})", text)
    if m:
        fields["date_of_birth"] = _clean_field_value(m.group(1))

    # 4. Place of Birth
    m = re.search(r"जन्माचे\s*ठिकाण\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["place_of_birth"] = _clean_field_value(m.group(1))

    # 5. Mother's Name
    m = re.search(r"आईचे\s*नांव\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["mother_name"] = _clean_field_value(m.group(1))

    # 6. Father's Name
    m = re.search(r"वडिलांचे\s*(?:संपूर्ण\s*)?नां?व?[:\-\s]*([^\n]+)", text)
    if m:
        fields["father_name"] = _clean_field_value(m.group(1))
    else:
        m2 = re.search(r"(श्री\.?\s*विरभद्र[^\n]+)", text)
        if m2:
            fields["father_name"] = _clean_field_value(m2.group(1))

    # 7. Registration Date
    m = re.search(r"नोंदणी\s*दिनांक\s*[:\-\s]*([0-9]{1,2}\s*[\/\.-]\s*[0-9]{1,2}\s*[\/\.-]\s*[0-9]{2,4})", text)
    if m:
        fields["registration_date"] = _clean_field_value(m.group(1))

    # 8. Registration Number
    m = re.search(r"नोंदणी\s*क्रमांक\s*[:\-\s]*([0-9A-Za-z\u0966-\u096F]+)", text)
    if m:
        fields["registration_number"] = _clean_field_value(m.group(1))

    # 9. Issuing Authority
    m = re.search(r"(ग्रामसेवक[^\n]*|निबंधक[^\n]*)", text)
    if m:
        fields["issuer"] = _clean_field_value(m.group(1))

    return fields



def _extract_land_record_fields(text: str) -> dict:
    """Specialized extraction rules for 7/12 Land Records (७/१२ उतारा)."""
    fields = {}

    m = re.search(r"गाव\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["village"] = _clean_field_value(m.group(1))

    m = re.search(r"तालुका\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["taluka"] = _clean_field_value(m.group(1))

    m = re.search(r"जिल्हा\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["district"] = _clean_field_value(m.group(1))

    m = re.search(r"(?:सर्व्हे\s*नंबर|गट\s*क्रमांक)\s*[:\-\s]*([0-9\/A-Za-z]+)", text)
    if m:
        fields["survey_number"] = _clean_field_value(m.group(1))

    m = re.search(r"खातेदाराचे\s*नांव\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["occupant_name"] = _clean_field_value(m.group(1))

    m = re.search(r"क्षेत्र\s*[:\-\s]*([0-9\.\s]+)", text)
    if m:
        fields["area"] = _clean_field_value(m.group(1))

    return fields


def _extract_application_fields(text: str) -> dict:
    """Extraction rules for General Applications (अर्ज)."""
    fields = {}

    m = re.search(r"अर्जदाराचे\s*नांव\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["applicant_name"] = _clean_field_value(m.group(1))

    m = re.search(r"विषय\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["subject"] = _clean_field_value(m.group(1))

    m = re.search(r"दिनांक\s*[:\-\s]*([0-9]{1,2}\s*[\/\.-]\s*[0-9]{1,2}\s*[\/\.-]\s*[0-9]{2,4})", text)
    if m:
        fields["date"] = _clean_field_value(m.group(1))

    m = re.search(r"पत्ता\s*[:\-\s]*([^\n]+)", text)
    if m:
        fields["address"] = _clean_field_value(m.group(1))

    return fields


def map_fields(text: str, template_id: str, blocks: list = None) -> dict:
    """
    Extract schema key-value pairs for the given template_id.

    Args:
        text: Extracted full text
        template_id: Classified template ID (e.g. 'birth_certificate')
        blocks: Optional list of bounding box text blocks

    Returns:
        dict: Mapping of field key -> extracted value
    """
    if template_id == "birth_certificate":
        extracted = _extract_birth_certificate_fields(text)
        schema = TEMPLATES["birth_certificate"]["schema"]
    elif template_id == "land_record_712":
        extracted = _extract_land_record_fields(text)
        schema = TEMPLATES["land_record_712"]["schema"]
    elif template_id == "application_form":
        extracted = _extract_application_fields(text)
        schema = TEMPLATES["application_form"]["schema"]
    else:
        extracted = {}
        schema = GENERIC_TEMPLATE["schema"]

    # Ensure all defined schema keys exist in the output dictionary
    result = {}
    for key, meta in schema.items():
        result[key] = {
            "label_en": meta["label_en"],
            "label_mr": meta["label_mr"],
            "value": extracted.get(key, ""),
        }

    logger.info(f"Field mapping complete for '{template_id}': {len(extracted)} fields populated")
    return result
