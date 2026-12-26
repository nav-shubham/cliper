import os
import zipfile
from pathlib import Path
from typing import List, Optional
from PIL import Image
import fitz  # PyMuPDF

from app.config import AppConfig
from app.models.article import BasketItem, Article
from app.pdf.pdf_handler import PDFHandler
from app.services.article_service import ArticleService
from app.utils.logger import logger


class ExportService:
    """Helper service for batch exports, ZIP packaging, and combined PDF generation."""

    def __init__(self, article_service: ArticleService, pdf_handler: PDFHandler):
        self.article_service = article_service
        self.pdf_handler = pdf_handler

    def export_single_basket_item(self, item: BasketItem) -> Article:
        """Processes and exports a single basket item."""
        return self.article_service.create_and_export_article(
            selections=item.selections,
            title=item.title,
            newspaper=item.newspaper,
            tags=item.tags,
            notes=item.notes,
            custom_date=item.date,
        )

    def export_basket_to_zip(self, exported_articles: List[Article], output_zip_path: Path) -> Path:
        """Packages exported article files (.jpg, .txt, .md) into a single ZIP archive."""
        output_zip_path = Path(output_zip_path)
        output_zip_path.parent.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(output_zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            for art in exported_articles:
                folder = Path(art.folder_path)
                if folder.exists():
                    for file in folder.iterdir():
                        if file.is_file() and file.name.startswith(art.filename.split(".")[0]):
                            # Add to zip inside folder structure
                            arcname = f"{art.date}/{file.name}"
                            zipf.write(file, arcname=arcname)
        logger.info(f"Exported {len(exported_articles)} articles to ZIP archive: {output_zip_path}")
        return output_zip_path

    def export_basket_to_combined_pdf(self, exported_articles: List[Article], output_pdf_path: Path) -> Path:
        """Combines all exported article images into a single consolidated PDF document."""
        output_pdf_path = Path(output_pdf_path)
        output_pdf_path.parent.mkdir(parents=True, exist_ok=True)

        doc = fitz.open()
        for art in exported_articles:
            folder = Path(art.folder_path)
            img_path = folder / art.filename
            if img_path.exists():
                img_doc = fitz.open(str(img_path))
                pdf_bytes = img_doc.convert_to_pdf()
                img_doc.close()
                img_pdf = fitz.open("pdf", pdf_bytes)
                doc.insert_pdf(img_pdf)
                img_pdf.close()

        doc.save(str(output_pdf_path))
        doc.close()
        logger.info(f"Exported combined PDF to: {output_pdf_path}")
        return output_pdf_path
