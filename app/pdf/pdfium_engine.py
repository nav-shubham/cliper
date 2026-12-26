"""
PDFium Rendering Engine (Layer 1)

Powered by pypdfium2 (Google Chrome's C++ PDFium rendering engine).
Provides 100% pixel-perfect Google Chrome & Microsoft Edge text and vector rendering.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import pypdfium2 as pdfium
from PIL import Image
import threading
from app.models.article import SelectionRect, PageSelection
from app.utils.logger import logger


class PDFiumEngine:
    """PDFium PDF Rendering Engine wrapping Google Chrome's PDFium renderer."""

    def __init__(self):
        self.doc: Optional[pdfium.PdfDocument] = None
        self.file_path: Optional[Path] = None
        self._page_cache: Dict[Tuple[int, float], Image.Image] = {}
        self._lock = threading.Lock()

    def open_pdf(self, file_path: Path) -> int:
        """Opens a PDF document via PDFium and returns total page count."""
        with self._lock:
            self.close()
            self.file_path = Path(file_path)
            self.doc = pdfium.PdfDocument(str(self.file_path))
            count = len(self.doc)
            logger.info(f"PDFium Engine opened '{self.file_path.name}' ({count} pages).")
            return count

    def close(self):
        """Closes open document and clears cache."""
        if self.doc:
            try:
                self.doc.close()
            except Exception:
                pass
            self.doc = None
        self.file_path = None
        self._page_cache.clear()

    @property
    def page_count(self) -> int:
        with self._lock:
            return len(self.doc) if self.doc else 0

    def get_page_size(self, page_index: int) -> Tuple[float, float]:
        """Returns (width, height) of page in PDF points (72 DPI)."""
        with self._lock:
            if not self.doc or page_index < 0 or page_index >= len(self.doc):
                return 0.0, 0.0
            page = self.doc[page_index]
            w, h = page.get_size()
            return float(w), float(h)

    def calculate_fit_width_zoom(self, canvas_width: float, page_index: int) -> float:
        """Calculates zoom factor to fit page width inside canvas width."""
        w, _ = self.get_page_size(page_index)
        if w <= 0:
            return 1.0
        return max(0.2, (canvas_width - 30) / w)

    def calculate_fit_page_zoom(self, canvas_width: float, canvas_height: float, page_index: int) -> float:
        """Calculates zoom factor to fit entire page inside canvas dimensions."""
        w, h = self.get_page_size(page_index)
        if w <= 0 or h <= 0:
            return 1.0
        zoom_w = (canvas_width - 30) / w
        zoom_h = (canvas_height - 30) / h
        return max(0.2, min(zoom_w, zoom_h))

    def render_page_at_zoom(
        self,
        page_index: int,
        zoom_factor: float = 1.0,
        dpr: float = 1.0,
        quality_multiplier: float = 1.0,
    ) -> Tuple[Image.Image, float]:
        """
        Renders PDF page using Google Chrome's PDFium engine at exact physical screen pixel scale.
        """
        with self._lock:
            if not self.doc or page_index < 0 or page_index >= len(self.doc):
                raise ValueError(f"Invalid page index {page_index}")

            target_scale = zoom_factor * (150.0 / 72.0) * dpr * quality_multiplier
            effective_scale = max(0.5, round(target_scale, 3))
            cache_key = (page_index, effective_scale)

            if cache_key in self._page_cache:
                return self._page_cache[cache_key], effective_scale

            page = self.doc[page_index]

            # Render directly via Google Chrome PDFium C++ pipeline
            bitmap = page.render(
                scale=effective_scale,
                rotation=0,
                fill_color=(255, 255, 255, 255),
                draw_annots=True,
                optimize_mode="lcd",
            )
            pil_img = bitmap.to_pil()

            if len(self._page_cache) >= 30:
                self._page_cache.pop(next(iter(self._page_cache)))

            self._page_cache[cache_key] = pil_img
            return pil_img, effective_scale

    def render_page(self, page_index: int, zoom: float = 1.0) -> Image.Image:
        img, _ = self.render_page_at_zoom(page_index, zoom_factor=zoom)
        return img

    def render_page_thumbnail(self, page_index: int, thumb_width: int = 140) -> Image.Image:
        """Renders small fast thumbnail image for sidebar / page list."""
        with self._lock:
            if not self.doc or page_index < 0 or page_index >= len(self.doc):
                return Image.new("RGB", (thumb_width, 180), color=(240, 240, 240))
            page = self.doc[page_index]
            w, h = page.get_size()
            scale = thumb_width / w if w > 0 else 0.2
            bitmap = page.render(scale=scale, fill_color=(255, 255, 255, 255))
            return bitmap.to_pil()

    def crop_selection(self, page_index: int, rect: SelectionRect, dpi: int = 300) -> Image.Image:
        """Crops selection rect directly from PDFium vector renderer at requested DPI."""
        with self._lock:
            if not self.doc or page_index < 0 or page_index >= len(self.doc):
                raise ValueError(f"Invalid page index {page_index}")

            scale = dpi / 72.0
            page = self.doc[page_index]

            bitmap = page.render(scale=scale, fill_color=(255, 255, 255, 255))
            img = bitmap.to_pil()

            x0 = int(round(rect.x0 * scale))
            y0 = int(round(rect.y0 * scale))
            x1 = int(round(rect.x1 * scale))
            y1 = int(round(rect.y1 * scale))

            x0 = max(0, min(img.width - 1, x0))
            y0 = max(0, min(img.height - 1, y0))
            x1 = max(x0 + 1, min(img.width, x1))
            y1 = max(y0 + 1, min(img.height, y1))

            return img.crop((x0, y0, x1, y1))

    def stitch_selections(self, selections: List[PageSelection], dpi: int = 300) -> Image.Image:
        """Crops multiple selections across single or multi-page sections and stitches them vertically."""
        if not selections:
            raise ValueError("No selections provided for stitching.")

        # Automatically merge any overlapping selections on the same page into single continuous bounding boxes
        from app.models.article import merge_overlapping_selections
        selections = merge_overlapping_selections(selections)

        cropped_images: List[Image.Image] = []
        max_width = 0

        for sel in selections:
            crop_img = self.crop_selection(sel.page_index, sel.rect, dpi=dpi)
            cropped_images.append(crop_img)
            if crop_img.width > max_width:
                max_width = crop_img.width

        if not cropped_images:
            raise ValueError("Failed to render crops for stitching.")

        total_height = sum(img.height for img in cropped_images)
        stitched_img = Image.new("RGB", (max_width, total_height), color=(255, 255, 255))

        current_y = 0
        for img in cropped_images:
            x_offset = (max_width - img.width) // 2
            stitched_img.paste(img, (x_offset, current_y))
            current_y += img.height

        logger.info(
            f"PDFium stitched {len(selections)} selections into image sized {stitched_img.width}x{stitched_img.height} @ {dpi} DPI."
        )
        return stitched_img

    def extract_text_from_rect(self, page_index: int, rect: SelectionRect) -> str:
        """Extracts native PDF text within specified selection box using PDFium textpage."""
        with self._lock:
            if not self.doc or page_index < 0 or page_index >= len(self.doc):
                return ""
            try:
                page = self.doc[page_index]
                textpage = page.get_textpage()
                text = textpage.get_text_bounded(
                    left=rect.x0,
                    bottom=rect.y0,
                    right=rect.x1,
                    top=rect.y1,
                )
                return text or ""
            except Exception as e:
                logger.warning(f"PDFium text extraction warning: {e}")
                return ""
