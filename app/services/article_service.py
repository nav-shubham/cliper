import os
from pathlib import Path
from datetime import datetime
from typing import List, Optional
from PIL import Image
import numpy as np
import cv2

import prep_photos
from app.config import AppConfig
from app.models.article import Article, PageSelection
from app.pdf.pdf_handler import PDFHandler
from app.ocr.ocr_engine import OCREngine
from app.database.db_manager import DatabaseManager
from app.utils.logger import logger


class ArticleService:
    """High-level service for creating, exporting, cropping, OCR processing, and saving articles."""

    def __init__(self, config: AppConfig, db_manager: DatabaseManager, pdf_handler: PDFHandler):
        self.config = config
        self.db_manager = db_manager
        self.pdf_handler = pdf_handler
        self.ocr_engine = OCREngine(lang=config.ocr_language)

    def auto_crop_margins(self, image: Image.Image, threshold: int = 240) -> Image.Image:
        """
        Automatically crops surrounding unnecessary white margins from image
        while preserving article content and text margins.
        """
        try:
            img_np = np.array(image.convert("RGB"))
            gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

            mask = gray < threshold
            coords = cv2.findNonZero(mask.astype(np.uint8))

            if coords is None:
                return image

            x, y, w, h = cv2.boundingRect(coords)

            pad = 10
            x0 = max(0, x - pad)
            y0 = max(0, y - pad)
            x1 = min(img_np.shape[1], x + w + pad)
            y1 = min(img_np.shape[0], y + h + pad)

            cropped_np = img_np[y0:y1, x0:x1]
            return Image.fromarray(cropped_np)
        except Exception as e:
            logger.warning(f"Auto crop failed, returning original image: {e}")
            return image

    def create_and_export_article(
        self,
        selections: List[PageSelection],
        title: str,
        newspaper: str = "Newspaper",
        tags: Optional[List[str]] = None,
        notes: str = "",
        custom_date: Optional[str] = None,
    ) -> Article:
        """
        Stitches selections across pages, crops high resolution directly from PDFium,
        runs prep_photos.py processing (EXIF fix, 2200px max dim cap, grayscale, 1.3x contrast boost),
        runs OCR, saves JPG/PNG, TXT, MD files into Articles/YYYY/MM/YYYY-MM-DD/,
        and persists record in SQLite DB.
        """
        if not selections:
            raise ValueError("No selections provided.")

        date_str = custom_date or datetime.now().strftime("%Y-%m-%d")
        date_obj = datetime.strptime(date_str, "%Y-%m-%d")

        year_str = date_obj.strftime("%Y")
        month_str = date_obj.strftime("%m")
        folder_path = self.config.articles_dir / year_str / month_str / date_str
        folder_path.mkdir(parents=True, exist_ok=True)

        # High resolution PDF crop & stitch (300 DPI default)
        stitched_img = self.pdf_handler.stitch_selections(selections, dpi=self.config.dpi)

        # Automatic white margin crop if enabled
        if self.config.auto_crop:
            stitched_img = self.auto_crop_margins(stitched_img)

        # Generate unique filename base
        safe_title = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).strip()
        safe_title = safe_title.replace(" ", "_") or "article"
        base_filename = f"{date_str}_{safe_title[:30]}"
        ext = self.config.export_format.lower()
        img_filename = f"{base_filename}.{ext}"
        img_path = folder_path / img_filename

        # Process and save JPG files directly through prep_photos.py pipeline!
        if ext in ("jpg", "jpeg"):
            prep_photos.save_prep_photo_jpg(stitched_img, img_path, quality=75, grayscale=True)
            logger.info(f"Saved JPG through prep_photos.py pipeline: {img_path}")
        else:
            stitched_img.save(img_path, format="PNG")

        # Extract native PDF text fallback
        native_texts = []
        page_nums = []
        for sel in selections:
            txt = self.pdf_handler.extract_text_from_rect(sel.page_index, sel.rect)
            if txt:
                native_texts.append(txt)
            page_nums.append(sel.page_index + 1)

        fallback_text = "\n\n".join(native_texts)

        # Execute OCR
        ocr_text = self.ocr_engine.process_image(stitched_img, fallback_text=fallback_text)

        # Save .txt
        txt_path = folder_path / f"{base_filename}.txt"
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(ocr_text)

        # Save .md
        md_path = folder_path / f"{base_filename}.md"
        md_content = f"# {title}\n\n"
        md_content += f"**Newspaper:** {newspaper}\n"
        md_content += f"**Date:** {date_str}\n"
        md_content += f"**Pages:** {', '.join(map(str, sorted(set(page_nums))))}\n"
        if tags:
            md_content += f"**Tags:** {', '.join(tags)}\n"
        if notes:
            md_content += f"**Notes:** {notes}\n"
        md_content += f"\n---\n\n## Article Text\n\n{ocr_text}\n"

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        # Build Article Record
        article = Article(
            title=title,
            date=date_str,
            newspaper=newspaper,
            page_numbers=sorted(list(set(page_nums))),
            filename=img_filename,
            folder_path=str(folder_path),
            tags=tags or [],
            notes=notes,
            ocr_text=ocr_text,
        )

        # Save in Database
        article.id = self.db_manager.add_article(article)
        logger.info(f"Successfully exported article '{title}' to {folder_path} via prep_photos.py")
        return article
