# Government Document Digitization System — Project Plan

**Goal:** Build a working prototype that scans paper documents (typed + handwritten, including Marathi/Devanagari), extracts text via OCR/AI, structures it into JSON/CSV/Excel, and supports human review — reducing manual data-entry workforce.

This plan is broken into independent **modules**. Each module has a clear input/output boundary, so it can be built, tested, and demoed on its own before wiring everything together. Recommended build order follows the module numbers.

---

## Module 0 — Project Setup

**Goal:** Environment ready, repo structured, dependencies installed.

- Set up a Python virtual environment
- Initialize Git repo with folders: `/ingestion`, `/preprocessing`, `/ocr`, `/translation`, `/classification`, `/review_ui`, `/storage`, `/exports`
- Install core libraries: `opencv-python`, `pandas`, `openpyxl`, `google-cloud-vision`, `flask` (or `fastapi`), `psycopg2` (for PostgreSQL)
- Set up Google Cloud project + enable Vision API + generate service account key (for free-tier testing)
- Create `.env` file for API keys/config (never commit this)

**Output:** Working dev environment, empty pipeline skeleton.

---

## Module 1 — Document Ingestion

**Goal:** Get a scanned image/PDF into the system.

- Accept input via: file upload (web form) or a local folder watch (for scanner software that saves to a folder)
- Support formats: JPG, PNG, PDF (multi-page)
- If PDF: split into individual page images (`pdf2image` or `PyMuPDF`)
- Assign each document a unique ID + timestamp, save raw file to a staging folder

**Output:** Raw image file(s) + document ID, ready for preprocessing.

---

## Module 2 — Image Preprocessing

**Goal:** Clean up the scan so OCR accuracy improves.

- Deskew (correct tilted scans)
- Denoise (remove speckles/artifacts from old paper)
- Contrast/binarization (adaptive thresholding for faded ink)
- Crop to document boundary if background is visible
- Tools: OpenCV (`cv2`)

**Output:** Cleaned image, same document ID, ready for OCR.

**Test independently:** Feed in 5–10 sample scans (including a few deliberately bad ones) and visually confirm output quality before moving on.

---

## Module 3 — Text Extraction (OCR)

**Goal:** Convert cleaned image into raw text with confidence scores.

- Call Google Cloud Vision API — use `DOCUMENT_TEXT_DETECTION` (better for dense/structured documents than plain `TEXT_DETECTION`)
- Set language hint to `mr` (Marathi) in the API request for better accuracy on Devanagari
- Parse response: extract full text, per-word bounding boxes, per-word confidence scores
- Store raw OCR output (JSON) alongside the document ID — this is your audit trail

**Output:** Raw extracted text + confidence map, per document.

**Test independently:** Run against a handful of real Marathi samples (typed and handwritten) and manually check accuracy — this tells you if Vision API alone is good enough or if you need AI4Bharat's IndicOCR as a fallback for handwriting.

---

## Module 4 — Document Classification & Field Mapping

**Goal:** Figure out *what kind* of document this is, so extracted text maps to the right structured fields.

- Start simple: manually define 2–3 document templates you'll demo (e.g., land record, birth certificate, application form)
- Each template = a schema (e.g., `{name, date_of_birth, address, id_number}`)
- Classification approach for prototype: keyword-based rules (e.g., presence of "जन्म" → birth certificate) — good enough for a demo; a trained layout model (LayoutLM/Donut) can come later
- Map OCR'd text blocks to schema fields using position/keyword heuristics

**Output:** Structured (but unverified) key-value data per document.

---

## Module 5 — Translation (Optional/Secondary)

**Goal:** Provide a translated version *without* overwriting the original.

- Keep original Marathi extraction as the source of truth — never overwrite it
- Add a `translated_text` field, populated via Google Translate API or AI4Bharat's IndicTrans2
- Make this toggleable — only run if the office actually needs it (ask before building this deep)

**Output:** Optional parallel translated field alongside original structured data.

---

## Module 6 — Human-in-the-Loop Review UI

**Goal:** Let a human quickly verify/correct low-confidence fields — this is the actual workforce-saving mechanism.

- Simple web page: shows scanned image + extracted fields side-by-side
- Fields below a confidence threshold (e.g., 85%) are highlighted in red/yellow
- Reviewer can edit any field inline, then click "Approve"
- Tech: Flask/FastAPI backend + simple HTML/React frontend

**Output:** Verified, human-confirmed structured data.

**Test independently:** This is a great standalone demo piece even before OCR is perfect — shows the workflow concept clearly to evaluators.

---

## Module 7 — Data Structuring & Export

**Goal:** Turn verified data into usable output files.

- Export to JSON (raw structured record)
- Export to CSV/Excel (`pandas` + `openpyxl`, use `encoding='utf-8-sig'` for Marathi text to display correctly)
- Batch export: combine multiple documents into one spreadsheet

**Output:** Downloadable JSON/CSV/Excel files — this is your core visible deliverable.

---

## Module 8 — Storage / Database

**Goal:** Persist records so they're searchable, not just flat files.

- PostgreSQL, UTF-8 encoding (default) — stores Devanagari natively, no special config needed
- Schema: one table per document type, or one flexible `documents` table with a `JSONB` column for fields
- Store: document ID, raw OCR JSON, structured fields, review status, timestamps

**Output:** Queryable database of digitized records.

---

## Module 9 — Validation & Deduplication

**Goal:** Catch messy/inconsistent data before it's considered "final."

- Date format normalization
- Fuzzy duplicate detection (`fuzzywuzzy` or `rapidfuzz`) on name + date-of-birth combos
- Flag records missing required fields

**Output:** Clean, validated dataset — reduces downstream data-quality complaints.

---

## Module 10 — Demo Assembly

**Goal:** Tie modules 1–8 into one end-to-end flow for the approval showcase.

- Simple linear pipeline: upload → preprocess → OCR → classify → review → export
- Prepare 5–10 real or realistic sample documents in Marathi (mix of typed + handwritten) beforehand
- Have a slide/talking point ready explaining Module 5 (translation) and Module 9 (validation) as "roadmap" items even if not fully built for the demo — shows you've thought ahead without overbuilding
- Prepare a before/after comparison: manual entry time vs. review-and-approve time, even with a rough estimate, to make the workforce-reduction case tangible

**Output:** A working, click-through demo ready for approval presentation.

---

## Suggested Build Order (for time-boxed development)

1. Module 0 (setup) → 1 (ingestion) → 2 (preprocessing) → 3 (OCR) — get a document showing readable extracted text. **This alone is a demo-able milestone.**
2. Module 7 (export) — export that OCR text to Excel. **Second demo-able milestone.**
3. Module 6 (review UI) — add the human correction layer. **Strongest "this saves workforce" milestone.**
4. Module 4 (classification/field mapping) — make output structured instead of raw text blobs.
5. Module 8 (database) — persist everything.
6. Module 5 (translation) and Module 9 (validation) — add if time permits, or present as roadmap.

---

## Notes for Whoever Builds This (including an AI coding assistant)

- Each module's input/output is intentionally decoupled — you can build and test Module 3 (OCR) with a hardcoded sample image before Module 1 (ingestion) even has a UI.
- Don't try to build Modules 4, 5, and 9 to production quality for the demo — a working Module 1–3–6–7 chain with a rough Module 4 is a more convincing showcase than a half-finished attempt at all 10.
- Keep raw OCR output stored permanently (Module 3), even after human correction — it's your audit trail and future training data if you fine-tune a handwriting model later.
