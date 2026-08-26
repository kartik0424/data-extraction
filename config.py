"""
Central configuration — loads .env and exposes all settings.
Creates data directories on import if they don't exist.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# --- Project root ---
PROJECT_ROOT = Path(__file__).parent

# --- Google Cloud Vision API ---
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

# --- OCR Settings ---
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.85"))

# --- Poppler path (for PDF support on Windows) ---
POPPLER_PATH = os.getenv("POPPLER_PATH", "") or None  # None = use system PATH

# --- Data directories ---
DATA_DIR = PROJECT_ROOT / "data"
DATA_RAW_DIR = DATA_DIR / "raw"
DATA_PREPROCESSED_DIR = DATA_DIR / "preprocessed"
DATA_OCR_DIR = DATA_DIR / "ocr_output"

# Create data directories if they don't exist
for d in [DATA_RAW_DIR, DATA_PREPROCESSED_DIR, DATA_OCR_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# --- Supported file formats ---
SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"}
SUPPORTED_PDF_EXTENSIONS = {".pdf"}
SUPPORTED_EXTENSIONS = SUPPORTED_IMAGE_EXTENSIONS | SUPPORTED_PDF_EXTENSIONS
