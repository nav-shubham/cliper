from PySide6.QtCore import QThread, Signal
from PIL import Image
from typing import Tuple
from app.pdf.pdf_handler import PDFHandler
from app.utils.logger import logger


class PageRenderWorker(QThread):
    """
    Background QThread worker for rendering high-DPI vector PDF pages asynchronously.
    Emits render_completed signal with rendered PIL Image, page_index, zoom_factor, and effective_scale.
    """

    render_completed = Signal(int, float, object, float)  # page_index, zoom_factor, PIL.Image, effective_scale
    render_failed = Signal(int, str)

    def __init__(
        self,
        pdf_handler: PDFHandler,
        page_index: int,
        zoom_factor: float = 1.0,
        dpr: float = 1.0,
        quality_multiplier: float = 1.0,
    ):
        super().__init__()
        self.pdf_handler = pdf_handler
        self.page_index = page_index
        self.zoom_factor = zoom_factor
        self.dpr = dpr
        self.quality_multiplier = quality_multiplier

    def run(self):
        try:
            pil_img, effective_scale = self.pdf_handler.render_page_at_zoom(
                self.page_index,
                zoom_factor=self.zoom_factor,
                dpr=self.dpr,
                quality_multiplier=self.quality_multiplier,
            )
            self.render_completed.emit(self.page_index, self.zoom_factor, pil_img, effective_scale)
        except Exception as e:
            logger.error(f"Async page render failed for page {self.page_index}: {e}")
            self.render_failed.emit(self.page_index, str(e))
