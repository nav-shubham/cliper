import os
from pathlib import Path
from PIL import Image
import pytesseract
from app.utils.logger import logger


class OCREngine:
    """OCR Engine wrapper supporting Tesseract with fallback handlers."""

    def __init__(self, lang: str = "eng"):
        self.lang = lang
        self.tesseract_available = self._check_tesseract()

    def _check_tesseract(self) -> bool:
        """Verifies if Tesseract binary is accessible in environment PATH."""
        try:
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            # Common Windows installation locations check
            possible_paths = [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                os.path.expanduser(r"~\AppData\Local\Programs\Tesseract-OCR\tesseract.exe"),
            ]
            for path in possible_paths:
                if os.path.exists(path):
                    pytesseract.pytesseract.tesseract_cmd = path
                    logger.info(f"Found Tesseract executable at {path}")
                    return True
            logger.warning("Tesseract binary not found in system PATH. OCR fallback mode active.")
            return False

    def process_image(self, image: Image.Image, fallback_text: str = "") -> str:
        """
        Runs OCR on given PIL image.
        If Tesseract is available, runs OCR.
        Otherwise falls back to native PDF text provided via fallback_text.
        """
        if self.tesseract_available:
            try:
                extracted_text = pytesseract.image_to_string(image, lang=self.lang)
                cleaned_text = self._clean_text(extracted_text)
                if cleaned_text:
                    logger.info("Successfully extracted text via Tesseract OCR.")
                    return cleaned_text
            except Exception as e:
                logger.error(f"Tesseract OCR failed: {e}")

        # Fallback to provided text or clean notice
        if fallback_text and fallback_text.strip():
            logger.info("Using native PDF extracted text fallback.")
            return self._clean_text(fallback_text)

        return "[OCR Notice: Install Tesseract-OCR or PaddleOCR for full image-to-text recognition.]"

    @staticmethod
    def _clean_text(text: str) -> str:
        """Cleans and formats OCR text output."""
        lines = text.splitlines()
        cleaned_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped:
                cleaned_lines.append(stripped)
        return "\n\n".join(cleaned_lines)
