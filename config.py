"""Filesystem and OCR configuration shared by the application modules."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
UPLOAD_DIR = DATA_DIR / "recetas"
DB_PATH = Path(os.getenv("", DATA_DIR / ""))
TESSERACT_EXE = Path(os.getenv("", ""))


def get_ocr_config() -> str:
    """Prefer the project's local language models when both are available."""
    has_english = (DATA_DIR / "eng.traineddata").exists()
    has_spanish = (DATA_DIR / "spa.traineddata").exists()
    if has_english and has_spanish:
        return f'--tessdata-dir "{DATA_DIR}"'
    return ""