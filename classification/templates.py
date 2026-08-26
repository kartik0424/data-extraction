"""
Module 4 — Document Templates & Schemas

Defines template definitions, classification trigger keywords, and field schemas
for standard government document types in Maharashtra/India.
"""

TEMPLATES = {
    "birth_certificate": {
        "id": "birth_certificate",
        "name": "Birth Certificate",
        "name_mr": "जन्म प्रमाणपत्र",
        "keywords": [
            "जन्म प्रमाणपत्र", "जन्म", "महाराष्ट्र शासन", "birth certificate",
            "अभिलेखाच्या नोंदवहीतून", "ग्रामसेवक", "निबंधक जन्म", "कलम १२"
        ],
        "schema": {
            "child_name": {"label_en": "Child's Full Name", "label_mr": "मुला/मुलीचे नांव", "type": "string"},
            "gender": {"label_en": "Gender", "label_mr": "लिंग", "type": "string"},
            "date_of_birth": {"label_en": "Date of Birth", "label_mr": "जन्म दिनांक", "type": "date"},
            "place_of_birth": {"label_en": "Place of Birth", "label_mr": "जन्माचे ठिकाण", "type": "string"},
            "mother_name": {"label_en": "Mother's Name", "label_mr": "आईचे नांव", "type": "string"},
            "father_name": {"label_en": "Father's Full Name", "label_mr": "वडिलांचे संपूर्ण नांव", "type": "string"},
            "registration_date": {"label_en": "Registration Date", "label_mr": "नोंदणी दिनांक", "type": "date"},
            "registration_number": {"label_en": "Registration Number", "label_mr": "नोंदणी क्रमांक", "type": "string"},
            "issuer": {"label_en": "Issuing Authority", "label_mr": "प्राधिकारी / ग्रामसेवक", "type": "string"},
        }
    },
    "land_record_712": {
        "id": "land_record_712",
        "name": "Land Record (7/12 Extract)",
        "name_mr": "७/१२ उतारा",
        "keywords": [
            "७/१२", "7/12", "गाव नमुना", "अधिकार अभिलेख", "हक्काचे पत्रक",
            "खातेदार", "भोगवटदार", "सर्व्हे", "गट क्रमांक"
        ],
        "schema": {
            "district": {"label_en": "District", "label_mr": "जिल्हा", "type": "string"},
            "taluka": {"label_en": "Taluka", "label_mr": "तालुका", "type": "string"},
            "village": {"label_en": "Village", "label_mr": "गांव", "type": "string"},
            "survey_number": {"label_en": "Survey / Gut Number", "label_mr": "सर्व्हे नंबर / गट क्रमांक", "type": "string"},
            "occupant_name": {"label_en": "Occupant Name", "label_mr": "खातेदाराचे नांव", "type": "string"},
            "area": {"label_en": "Area (Hectares)", "label_mr": "क्षेत्र (हेक्टर)", "type": "string"},
            "assessment": {"label_en": "Assessment", "label_mr": "आकारणी", "type": "string"},
        }
    },
    "application_form": {
        "id": "application_form",
        "name": "General Application Form",
        "name_mr": "अर्ज",
        "keywords": [
            "अर्ज", "प्रति", "विषय", "मा. अधिकारी", "विनंती", "महोदय", "आपला नम्र"
        ],
        "schema": {
            "applicant_name": {"label_en": "Applicant Name", "label_mr": "अर्जदाराचे नांव", "type": "string"},
            "subject": {"label_en": "Subject", "label_mr": "विषय", "type": "string"},
            "date": {"label_en": "Application Date", "label_mr": "दिनांक", "type": "date"},
            "address": {"label_en": "Address", "label_mr": "पत्ता", "type": "string"},
            "mobile": {"label_en": "Mobile Number", "label_mr": "मोबाईल नंबर", "type": "string"},
        }
    }
}

GENERIC_TEMPLATE = {
    "id": "generic_document",
    "name": "Generic Document",
    "name_mr": "सामान्य दस्तऐवज",
    "keywords": [],
    "schema": {
        "title": {"label_en": "Document Title", "label_mr": "शीर्षक", "type": "string"},
        "date": {"label_en": "Document Date", "label_mr": "दिनांक", "type": "date"},
        "reference_number": {"label_en": "Reference Number", "label_mr": "संदर्भ क्रमांक", "type": "string"},
    }
}
