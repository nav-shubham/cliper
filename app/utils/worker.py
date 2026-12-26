from PySide6.QtCore import QThread, Signal
from typing import List, Optional
from pathlib import Path
import time

from app.models.article import BasketItem, Article
from app.services.export_service import ExportService
from app.utils.logger import logger


class BatchExportWorker(QThread):
    """
    Background QThread worker for processing long-running batch exports,
    stitching images, running OCR, saving files, and updating DB without freezing UI.
    """

    progress_changed = Signal(int, int, str)  # current, total, status_text
    item_completed = Signal(str, object)      # item_id, Article
    batch_finished = Signal(int, int)          # success_count, fail_count
    error_occurred = Signal(str, str)          # item_id, error_message

    def __init__(self, export_service: ExportService, items: List[BasketItem]):
        super().__init__()
        self.export_service = export_service
        self.items = list(items)
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        total = len(self.items)
        success_count = 0
        fail_count = 0
        start_time = time.time()

        for idx, item in enumerate(self.items, 1):
            if self._is_cancelled:
                logger.info("Batch export cancelled by user.")
                break

            status_msg = f"Processing item {idx}/{total}: '{item.title}' (Running OCR)..."
            self.progress_changed.emit(idx, total, status_msg)

            try:
                article = self.export_service.export_single_basket_item(item)
                success_count += 1
                self.item_completed.emit(item.id, article)
            except Exception as e:
                logger.error(f"Error exporting item '{item.title}': {e}")
                fail_count += 1
                self.error_occurred.emit(item.id, str(e))

        elapsed = time.time() - start_time
        logger.info(f"Batch export finished in {elapsed:.2f}s ({success_count} succeeded, {fail_count} failed).")
        self.batch_finished.emit(success_count, fail_count)
