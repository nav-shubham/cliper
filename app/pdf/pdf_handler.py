"""
PDFHandler (Layer 1 Integration)

Wraps PDFiumEngine (Google Chrome C++ PDFium rendering engine)
providing 100% Chrome/Edge visual reading quality, HiDPI rendering,
vector crops, and text extractions.
"""

from pathlib import Path
from typing import List, Tuple, Optional
from PIL import Image

from app.models.article import SelectionRect, PageSelection
from app.pdf.pdfium_engine import PDFiumEngine
from app.utils.logger import logger


class PDFHandler:
    """Primary PDF Handler delegating PDF rendering to PDFium (Google Chrome engine)."""

    def __init__(self):
        self.engine = PDFiumEngine()

    def open_pdf(self, file_path: Path) -> int:
        return self.engine.open_pdf(file_path)

    def close(self):
        self.engine.close()

    @property
    def file_path(self) -> Optional[Path]:
        return self.engine.file_path

    @property
    def page_count(self) -> int:
        return self.engine.page_count

    def get_page_size(self, page_index: int) -> Tuple[float, float]:
        return self.engine.get_page_size(page_index)

    def calculate_fit_width_zoom(self, canvas_width: float, page_index: int) -> float:
        return self.engine.calculate_fit_width_zoom(canvas_width, page_index)

    def calculate_fit_page_zoom(self, canvas_width: float, canvas_height: float, page_index: int) -> float:
        return self.engine.calculate_fit_page_zoom(canvas_width, canvas_height, page_index)

    def render_page_at_zoom(
        self,
        page_index: int,
        zoom_factor: float = 1.0,
        dpr: float = 1.0,
        quality_multiplier: float = 1.0,
    ) -> Tuple[Image.Image, float]:
        """Renders page using Google Chrome PDFium rendering engine."""
        return self.engine.render_page_at_zoom(
            page_index,
            zoom_factor=zoom_factor,
            dpr=dpr,
            quality_multiplier=quality_multiplier,
        )

    def render_page(self, page_index: int, zoom: float = 1.0) -> Image.Image:
        return self.engine.render_page(page_index, zoom=zoom)

    def render_page_thumbnail(self, page_index: int, thumb_width: int = 140) -> Image.Image:
        return self.engine.render_page_thumbnail(page_index, thumb_width=thumb_width)

    def crop_selection(self, page_index: int, rect: SelectionRect, dpi: int = 300) -> Image.Image:
        return self.engine.crop_selection(page_index, rect, dpi=dpi)

    def stitch_selections(self, selections: List[PageSelection], dpi: int = 300) -> Image.Image:
        return self.engine.stitch_selections(selections, dpi=dpi)

    def extract_text_from_rect(self, page_index: int, rect: SelectionRect) -> str:
        return self.engine.extract_text_from_rect(page_index, rect)
