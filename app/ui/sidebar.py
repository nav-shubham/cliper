from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QIcon, QPixmap, QImage
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QComboBox,
    QTabWidget,
    QGroupBox,
    QTextEdit,
    QSplitter,
    QFrame,
    QMessageBox,
    QInputDialog,
)
from typing import List, Optional
from PIL import Image

from app.models.article import Article, PageSelection, BasketItem
from app.services.basket_manager import BasketManager, b64_to_pil
from app.database.db_manager import DatabaseManager
from app.pdf.pdf_handler import PDFHandler
from app.utils.logger import logger


def pil_to_qpixmap(pil_img: Image.Image) -> QPixmap:
    if pil_img.mode != "RGB":
        pil_img = pil_img.convert("RGB")
    data = pil_img.tobytes("raw", "RGB")
    qimg = QImage(data, pil_img.width, pil_img.height, pil_img.width * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(qimg)


class BasketItemWidget(QWidget):
    """Custom design system widget for rendering a Basket Item card in the Clip Basket."""

    remove_requested = Signal(str)

    def __init__(self, item: BasketItem, parent=None):
        super().__init__(parent)
        self.item = item
        self.setStyleSheet("""
            QWidget {
                background-color: #18181B;
                border: 1px solid #27272A;
                border-radius: 6px;
            }
            QLabel {
                background: transparent;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # Thumbnail image preview if available
        self.lbl_thumb = QLabel()
        self.lbl_thumb.setFixedSize(48, 58)
        self.lbl_thumb.setStyleSheet("border: 1px solid #27272A; background: #09090B; border-radius: 4px;")
        if item.thumbnail_b64:
            pil_img = b64_to_pil(item.thumbnail_b64)
            if pil_img:
                self.lbl_thumb.setPixmap(pil_to_qpixmap(pil_img).scaled(48, 58, Qt.KeepAspectRatio))
        layout.addWidget(self.lbl_thumb)

        # Info Box
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)

        lbl_title = QLabel(item.title)
        lbl_title.setStyleSheet("font-weight: 600; color: #FAFAFA; font-size: 13px;")

        lbl_pages = QLabel(f"{item.page_numbers_str} • {item.timestamp}")
        lbl_pages.setStyleSheet("color: #A1A1AA; font-size: 11px;")

        tags_str = ", ".join(item.tags) if item.tags else "No tags"
        lbl_tags = QLabel(f"Tags: {tags_str}")
        lbl_tags.setStyleSheet("color: #3B82F6; font-size: 11px; font-weight: 500;")

        info_layout.addWidget(lbl_title)
        info_layout.addWidget(lbl_pages)
        info_layout.addWidget(lbl_tags)
        layout.addLayout(info_layout, stretch=1)

        # Remove Button
        btn_del = QPushButton("✕")
        btn_del.setFixedSize(24, 24)
        btn_del.setToolTip("Remove clip")
        btn_del.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #A1A1AA;
                font-size: 12px;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #27272A;
                color: #EF4444;
            }
        """)
        btn_del.clicked.connect(lambda: self.remove_requested.emit(item.id))
        layout.addWidget(btn_del)


class SidebarWidget(QWidget):
    """Sidebar widget containing Clip Basket, Thumbnail Navigation, and Article Library."""

    add_to_basket_requested = Signal()
    batch_save_requested = Signal()
    export_zip_requested = Signal()
    export_pdf_requested = Signal()

    add_next_page_requested = Signal()
    selection_deleted = Signal()

    page_selected = Signal(int)
    article_selected = Signal(int)

    def __init__(self, db_manager: DatabaseManager, basket_manager: BasketManager, pdf_handler: PDFHandler, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.basket_manager = basket_manager
        self.pdf_handler = pdf_handler
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)

        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)

        # Tab 1: Clip Basket (Primary Workflow)
        self.basket_tab = QWidget()
        self.init_basket_tab()
        self.tab_widget.addTab(self.basket_tab, "Clip Basket (0)")

        # Tab 2: Page Thumbnails
        self.thumbnails_tab = QWidget()
        self.init_thumbnails_tab()
        self.tab_widget.addTab(self.thumbnails_tab, "Pages")

        # Tab 3: Article Library & Search
        self.library_tab = QWidget()
        self.init_library_tab()
        self.tab_widget.addTab(self.library_tab, "Library")

    def init_basket_tab(self):
        layout = QVBoxLayout(self.basket_tab)

        # Quick Add Button
        self.btn_add_to_basket = QPushButton("Add Selection to Basket")
        self.btn_add_to_basket.setStyleSheet(
            "background-color: #2563EB; color: #FFFFFF; font-weight: 600; padding: 9px; font-size: 13px; border-radius: 6px; border: none;"
        )
        self.btn_add_to_basket.clicked.connect(self.add_to_basket_requested.emit)
        layout.addWidget(self.btn_add_to_basket)

        # Multi-page addition helper
        h_multi = QHBoxLayout()
        self.btn_add_next = QPushButton("Next Page")
        self.btn_add_next.clicked.connect(self.add_next_page_requested.emit)
        self.btn_undo_sel = QPushButton("Undo Box")
        self.btn_undo_sel.clicked.connect(self.selection_deleted.emit)
        h_multi.addWidget(self.btn_add_next)
        h_multi.addWidget(self.btn_undo_sel)
        layout.addLayout(h_multi)

        lbl_header = QLabel("Queued Clips in Basket:")
        lbl_header.setStyleSheet("font-weight: 600; color: #A1A1AA; font-size: 12px; margin-top: 4px;")
        layout.addWidget(lbl_header)

        self.basket_list = QListWidget()
        layout.addWidget(self.basket_list)

        # Basket Operations (Merge, Split, Clear)
        ops_layout = QHBoxLayout()
        btn_merge = QPushButton("Merge")
        btn_merge.setToolTip("Merge selected clips into one")
        btn_merge.clicked.connect(self.on_merge_clicked)
        btn_split = QPushButton("Split")
        btn_split.setToolTip("Split multi-page clip into separate clips")
        btn_split.clicked.connect(self.on_split_clicked)
        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self.on_clear_basket_clicked)

        ops_layout.addWidget(btn_merge)
        ops_layout.addWidget(btn_split)
        ops_layout.addWidget(btn_clear)
        layout.addLayout(ops_layout)

        # Batch Export Action Buttons
        self.btn_save_all = QPushButton("Save All Basket (Batch Export)")
        self.btn_save_all.setStyleSheet(
            "background-color: #16A34A; color: #FFFFFF; font-weight: 600; padding: 10px; font-size: 13px; border-radius: 6px; border: none;"
        )
        self.btn_save_all.clicked.connect(self.batch_save_requested.emit)
        layout.addWidget(self.btn_save_all)

        export_more_layout = QHBoxLayout()
        btn_zip = QPushButton("Export ZIP")
        btn_zip.clicked.connect(self.export_zip_requested.emit)
        btn_pdf = QPushButton("Export PDF")
        btn_pdf.clicked.connect(self.export_pdf_requested.emit)
        export_more_layout.addWidget(btn_zip)
        export_more_layout.addWidget(btn_pdf)
        layout.addLayout(export_more_layout)

        self.refresh_basket_list()

    def init_thumbnails_tab(self):
        layout = QVBoxLayout(self.thumbnails_tab)
        layout.addWidget(QLabel("PDF Pages:"))
        self.thumbs_list = QListWidget()
        self.thumbs_list.setIconSize(QSize(100, 140))
        self.thumbs_list.itemClicked.connect(self.on_thumb_clicked)
        layout.addWidget(self.thumbs_list)

    def init_library_tab(self):
        layout = QVBoxLayout(self.library_tab)

        search_box = QGroupBox("Search Database")
        sb_layout = QVBoxLayout(search_box)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search title, OCR text, notes, tags...")
        self.search_input.textChanged.connect(self.on_search_trigger)
        sb_layout.addWidget(self.search_input)

        tag_h_layout = QHBoxLayout()
        tag_h_layout.addWidget(QLabel("Tag:"))
        self.tag_filter_combo = QComboBox()
        self.tag_filter_combo.addItem("All")
        self.refresh_tags()
        self.tag_filter_combo.currentTextChanged.connect(self.on_search_trigger)
        tag_h_layout.addWidget(self.tag_filter_combo)
        sb_layout.addLayout(tag_h_layout)

        layout.addWidget(search_box)

        self.articles_list = QListWidget()
        self.articles_list.itemDoubleClicked.connect(self.on_article_double_clicked)
        layout.addWidget(self.articles_list)

        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setPlaceholderText("Article OCR text preview...")
        layout.addWidget(self.preview_text)

        self.refresh_articles()

    def load_pdf_thumbnails(self):
        """Asynchronously loads fast page thumbnails for PDF sidebar navigation."""
        self.thumbs_list.clear()
        total_pages = self.pdf_handler.page_count
        for idx in range(total_pages):
            pil_thumb = self.pdf_handler.render_page_thumbnail(idx, thumb_width=100)
            pix = pil_to_qpixmap(pil_thumb)
            item = QListWidgetItem(QIcon(pix), f"Page {idx + 1}")
            item.setData(Qt.UserRole, idx)
            self.thumbs_list.addItem(item)

    def on_thumb_clicked(self, item: QListWidgetItem):
        page_idx = item.data(Qt.UserRole)
        if page_idx is not None:
            self.page_selected.emit(page_idx)

    def select_thumbnail(self, page_idx: int):
        """Syncs sidebar thumbnail selection to active page index without re-triggering navigation."""
        if 0 <= page_idx < self.thumbs_list.count():
            item = self.thumbs_list.item(page_idx)
            if item and self.thumbs_list.currentItem() != item:
                self.thumbs_list.blockSignals(True)
                self.thumbs_list.setCurrentItem(item)
                self.thumbs_list.scrollToItem(item)
                self.thumbs_list.blockSignals(False)

    def refresh_basket_list(self):
        self.basket_list.clear()
        items = self.basket_manager.items
        self.tab_widget.setTabText(0, f"Clip Basket ({len(items)})")

        for item in items:
            list_item = QListWidgetItem(self.basket_list)
            list_item.setSizeHint(QSize(0, 72))
            row_widget = BasketItemWidget(item)
            row_widget.remove_requested.connect(self.on_remove_basket_item)
            self.basket_list.setItemWidget(list_item, row_widget)

    def on_remove_basket_item(self, item_id: str):
        self.basket_manager.remove_item(item_id)
        self.refresh_basket_list()

    def on_clear_basket_clicked(self):
        if self.basket_manager.items:
            res = QMessageBox.question(self, "Clear Basket", "Are you sure you want to clear all queued clips?")
            if res == QMessageBox.Yes:
                self.basket_manager.clear_basket()
                self.refresh_basket_list()

    def on_merge_clicked(self):
        selected_rows = self.basket_list.selectedIndexes()
        if len(selected_rows) < 2:
            QMessageBox.information(self, "Merge Clips", "Select 2 or more clips in the basket list to merge.")
            return

        item_ids = [self.basket_manager.items[r.row()].id for r in selected_rows]
        title, ok = QInputDialog.getText(self, "Merge Title", "Enter title for merged clip:")
        if ok and title.strip():
            self.basket_manager.merge_items(item_ids, title.strip())
            self.refresh_basket_list()

    def on_split_clicked(self):
        selected_rows = self.basket_list.selectedIndexes()
        if not selected_rows:
            QMessageBox.information(self, "Split Clip", "Select a multi-page clip in the basket list to split.")
            return
        idx = selected_rows[0].row()
        item = self.basket_manager.items[idx]
        if len(item.selections) <= 1:
            QMessageBox.information(self, "Split Clip", "Selected clip only has 1 region/page and cannot be split.")
            return

        self.basket_manager.split_item(item.id)
        self.refresh_basket_list()

    def refresh_tags(self):
        current = self.tag_filter_combo.currentText()
        self.tag_filter_combo.clear()
        self.tag_filter_combo.addItem("All")
        tags = self.db_manager.get_tags()
        for t in tags:
            self.tag_filter_combo.addItem(t)
        if current and self.tag_filter_combo.findText(current) != -1:
            self.tag_filter_combo.setCurrentText(current)

    def refresh_articles(self):
        query = self.search_input.text()
        tag_filter = self.tag_filter_combo.currentText()
        articles = self.db_manager.search_articles(query, tag_filter)

        self.articles_list.clear()
        for art in articles:
            disp = f"[{art.date}] {art.title} ({art.newspaper})"
            item = QListWidgetItem(disp)
            item.setData(Qt.UserRole, art.id)
            self.articles_list.addItem(item)

    def on_search_trigger(self):
        self.refresh_articles()

    def on_article_double_clicked(self, item: QListWidgetItem):
        article_id = item.data(Qt.UserRole)
        if article_id:
            art = self.db_manager.get_article(article_id)
            if art:
                self.preview_text.setPlainText(
                    f"TITLE: {art.title}\nNEWSPAPER: {art.newspaper}\nDATE: {art.date}\nTAGS: {art.tags_str}\n\nOCR TEXT:\n{art.ocr_text}"
                )
                self.article_selected.emit(article_id)
