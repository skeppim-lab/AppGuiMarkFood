"""Safe local configuration template.

Copy this file to config.py for a local installation. Keep config.py out of
version control; put machine-specific paths in environment variables instead.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("GUIMARKFOOD_DATA", PROJECT_ROOT / "data"))
UPLOAD_DIR = DATA_DIR / "recetas"
DB_PATH = Path(os.getenv("GUIMARKFOOD_DATABASE", DATA_DIR / "guimarkfood.sqlite3"))

# Set TESSERACT_EXE if Tesseract is installed outside PATH.
_tesseract = os.getenv("TESSERACT_EXE") or shutil.which("tesseract") or "tesseract"
TESSERACT_EXE = Path(_tesseract)


def get_ocr_config() -> str:
    """Use local Spanish/English trained data when both are available."""
    has_english = (DATA_DIR / "eng.traineddata").exists()
    has_spanish = (DATA_DIR / "spa.traineddata").exists()
    if has_english and has_spanish:
        return f'--tessdata-dir "{DATA_DIR}"'
    return ""
