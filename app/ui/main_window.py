import sys
from pathlib import Path
from typing import Optional, List
from datetime import datetime

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QFileDialog,
    QMessageBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QComboBox,
    QTextEdit,
    QPushButton,
    QLabel,
    QSplitter,
    QStatusBar,
    QToolBar,
    QListWidget,
    QAbstractItemView,
    QProgressBar,
    QInputDialog,
)

from app.config import AppConfig, AppMode, QualityDPI, ReadingQuality
from app.database.db_manager import DatabaseManager
from app.pdf.pdf_handler import PDFHandler
from app.services.article_service import ArticleService
from app.services.basket_manager import BasketManager, pil_to_b64
from app.services.export_service import ExportService
from app.services.session_manager import SessionManager, SessionState
from app.ui.pdf_canvas import PDFCanvasView, ViewLayoutMode
from app.ui.sidebar import SidebarWidget
from app.ui.command_palette import CommandPaletteDialog
from app.ui.download_dialog import DownloadNewspaperDialog
from app.utils.worker import BatchExportWorker
from app.utils.render_worker import PageRenderWorker
from app.utils.undo_redo import UndoRedoManager
from app.utils.event_bus import event_bus
from app.utils.logger import logger
from app.models.article import Article, BasketItem


# Design System QSS Token Palette (Matches design_system_architecture.md)
DESIGN_SYSTEM_QSS = """
QMainWindow, QDialog {
    background-color: #09090B;
    color: #FAFAFA;
}
QWidget {
    font-family: 'Segoe UI Variable Text', 'Segoe UI', 'Inter', -apple-system, sans-serif;
    font-size: 13px;
    color: #FAFAFA;
}
QMenuBar {
    background-color: #121215;
    color: #A1A1AA;
    border-bottom: 1px solid #27272A;
    font-weight: 500;
}
QMenuBar::item {
    padding: 6px 12px;
    background: transparent;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #27272A;
    color: #FAFAFA;
}
QMenu {
    background-color: #121215;
    color: #FAFAFA;
    border: 1px solid #27272A;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 22px 6px 12px;
    border-radius: 5px;
}
QMenu::item:selected {
    background-color: #2563EB;
    color: #FFFFFF;
}
QToolBar {
    background-color: #121215;
    border-bottom: 1px solid #27272A;
    spacing: 6px;
    padding: 6px 10px;
}
QToolButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 6px 12px;
    color: #FAFAFA;
    font-weight: 500;
}
QToolButton:hover {
    background-color: #27272A;
    border-color: #3F3F46;
}
QToolButton:pressed {
    background-color: #2563EB;
    border-color: #2563EB;
    color: #FFFFFF;
}
QSplitter::handle {
    background-color: #27272A;
}
QTabWidget::pane {
    border: 1px solid #27272A;
    background-color: #121215;
    border-radius: 8px;
}
QTabBar::tab {
    background-color: #121215;
    color: #A1A1AA;
    padding: 8px 18px;
    font-weight: 600;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid transparent;
}
QTabBar::tab:hover {
    color: #FAFAFA;
    background-color: #18181B;
}
QTabBar::tab:selected {
    background-color: #18181B;
    color: #FAFAFA;
    border-bottom: 2px solid #3B82F6;
}
QLineEdit, QTextEdit, QSpinBox, QComboBox {
    background-color: #18181B;
    border: 1px solid #27272A;
    border-radius: 6px;
    padding: 7px 11px;
    color: #FAFAFA;
    selection-background-color: #2563EB;
}
QLineEdit:hover, QTextEdit:hover, QComboBox:hover {
    border-color: #3F3F46;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border: 1px solid #3B82F6;
    background-color: #1C1C20;
}
QComboBox::drop-down {
    border: none;
    padding-right: 8px;
}
QPushButton {
    background-color: #18181B;
    border: 1px solid #27272A;
    border-radius: 6px;
    padding: 7px 16px;
    color: #FAFAFA;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #27272A;
    border-color: #3F3F46;
}
QPushButton:pressed {
    background-color: #2563EB;
    border-color: #2563EB;
    color: #FFFFFF;
}
QPushButton:focus {
    border-color: #3B82F6;
}
QListWidget {
    background-color: #121215;
    border: 1px solid #27272A;
    border-radius: 8px;
    padding: 4px;
}
QListWidget::item {
    border-radius: 5px;
    padding: 6px 8px;
    color: #FAFAFA;
}
QListWidget::item:hover {
    background-color: #18181B;
}
QListWidget::item:selected {
    background-color: #2563EB;
    color: #FFFFFF;
}
QStatusBar {
    background-color: #121215;
    color: #A1A1AA;
    border-top: 1px solid #27272A;
    padding: 2px 8px;
}
QProgressBar {
    border: 1px solid #27272A;
    border-radius: 4px;
    text-align: center;
    background-color: #18181B;
    color: #FAFAFA;
    font-size: 11px;
    font-weight: 500;
}
QProgressBar::chunk {
    background-color: #3B82F6;
    border-radius: 3px;
}
QScrollBar:vertical {
    background: #121215;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #27272A;
    min-height: 20px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #3F3F46;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #121215;
    height: 8px;
    margin: 0px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal {
    background: #27272A;
    min-width: 20px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal:hover {
    background: #3F3F46;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
"""


class AddToBasketDialog(QDialog):
    """Dialog for metadata when adding clip to basket."""

    def __init__(self, available_tags: List[str], default_title: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Clip to Basket")
        self.setMinimumWidth(420)
        self.available_tags = available_tags

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.txt_title = QLineEdit(default_title)
        self.txt_title.setPlaceholderText("e.g. GST Council Decisions")
        form.addRow("Article Title:", self.txt_title)

        self.txt_newspaper = QLineEdit("The Economic Times")
        form.addRow("Newspaper:", self.txt_newspaper)

        self.txt_date = QLineEdit(datetime.now().strftime("%Y-%m-%d"))
        form.addRow("Date (YYYY-MM-DD):", self.txt_date)

        self.tags_list = QListWidget()
        for t in self.available_tags:
            item = QListWidgetItem(t)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            self.tags_list.addItem(item)
        form.addRow("Tags (Check boxes):", self.tags_list)

        self.txt_notes = QTextEdit()
        self.txt_notes.setMaximumHeight(70)
        self.txt_notes.setPlaceholderText("Optional notes...")
        form.addRow("Notes:", self.txt_notes)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_add = QPushButton("Add to Basket")
        btn_add.setStyleSheet("background-color: #2563EB; color: #FFFFFF; font-weight: 600; border-radius: 6px; border: none;")
        btn_add.clicked.connect(self.accept)
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_add)
        layout.addLayout(btn_layout)

    def get_data(self) -> dict:
        selected_tags = []
        for i in range(self.tags_list.count()):
            item = self.tags_list.item(i)
            if item.checkState() == Qt.Checked:
                selected_tags.append(item.text())

        title_str = self.txt_title.text().strip() or "Untitled Article"
        return {
            "title": title_str,
            "newspaper": self.txt_newspaper.text().strip(),
            "date": self.txt_date.text().strip(),
            "tags": selected_tags,
            "notes": self.txt_notes.toPlainText().strip(),
        }


class MainWindow(QMainWindow):
    """Main Application Window for PDF Article Clipper & Newspaper Knowledge Management Tool."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("PDF Newspaper Knowledge Manager")
        self.resize(1380, 890)

        # Core Services
        self.config = AppConfig.load()
        self.db_manager = DatabaseManager(self.config.db_path)
        self.basket_manager = BasketManager()
        self.pdf_handler = PDFHandler()
        self.article_service = ArticleService(self.config, self.db_manager, self.pdf_handler)
        self.export_service = ExportService(self.article_service, self.pdf_handler)
        self.session_manager = SessionManager()
        self.undo_redo_manager = UndoRedoManager()

        self.current_page: int = 0
        self.total_pages: int = 0
        self.export_worker: Optional[BatchExportWorker] = None
        self.prerender_workers: List[PageRenderWorker] = []

        self.cmd_palette: Optional[CommandPaletteDialog] = None

        self.init_ui()
        self.apply_theme()
        self.setup_command_palette()
        self.setup_shortcuts()
        self.setup_event_subscriptions()
        self.restore_session_state()

    def init_ui(self):
        self.splitter = QSplitter(Qt.Horizontal)
        self.setCentralWidget(self.splitter)

        # PDF Canvas
        self.canvas_view = PDFCanvasView()
        self.canvas_view.set_pdf_handler(self.pdf_handler)
        self.canvas_view.selection_changed.connect(self.on_canvas_selection_changed)
        self.canvas_view.mode_changed.connect(self.on_mode_changed)
        self.canvas_view.layout_mode_changed.connect(self.on_layout_mode_changed)
        self.canvas_view.page_changed.connect(self.on_canvas_page_changed)
        self.canvas_view.zoom_changed.connect(self.on_canvas_zoom_changed)
        self.canvas_view.render_status_changed.connect(self.update_status_bar)
        self.splitter.addWidget(self.canvas_view)

        # Sidebar Widget
        self.sidebar = SidebarWidget(self.db_manager, self.basket_manager, self.pdf_handler)
        self.sidebar.add_to_basket_requested.connect(self.on_add_to_basket)
        self.sidebar.batch_save_requested.connect(self.on_batch_save)
        self.sidebar.export_zip_requested.connect(self.on_export_zip)
        self.sidebar.export_pdf_requested.connect(self.on_export_pdf)
        self.sidebar.add_next_page_requested.connect(self.on_add_next_page)
        self.sidebar.selection_deleted.connect(self.on_undo_selection)
        self.sidebar.page_selected.connect(self.jump_to_page)
        self.splitter.addWidget(self.sidebar)

        self.splitter.setSizes([940, 440])

        self.create_menu_bar()
        self.create_tool_bar()

        # Status Bar & Non-blocking Progress Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

        self.lbl_queue = QLabel(f" Queue: {len(self.basket_manager.items)} ")
        self.lbl_queue.setStyleSheet("color: #A1A1AA; font-weight: bold;")
        self.status_bar.addPermanentWidget(self.lbl_queue)

        self.lbl_mode = QLabel(" READING MODE ")
        self.lbl_mode.setStyleSheet("background: #2563EB; color: #FFFFFF; font-weight: 600; border-radius: 4px; padding: 2px 8px;")
        self.status_bar.addPermanentWidget(self.lbl_mode)

        self.update_status_bar("Ready. Open a PDF newspaper to read and clip articles.")

    def apply_theme(self):
        self.setStyleSheet(DESIGN_SYSTEM_QSS)

    def create_menu_bar(self):
        mb = self.menuBar()

        # File Menu
        file_menu = mb.addMenu("&File")
        act_open = QAction("Open PDF...", self)
        act_open.setShortcut(QKeySequence.Open)
        act_open.triggered.connect(self.open_pdf_dialog)
        file_menu.addAction(act_open)

        act_download_news = QAction("Download English Newspaper...", self)
        act_download_news.setShortcut(QKeySequence("Ctrl+D"))
        act_download_news.triggered.connect(self.open_download_newspaper_dialog)
        file_menu.addAction(act_download_news)

        act_save = QAction("Add Selection to Basket", self)
        act_save.setShortcut(QKeySequence.Save)
        act_save.triggered.connect(self.on_add_to_basket)
        file_menu.addAction(act_save)

        file_menu.addSeparator()
        act_exit = QAction("Exit", self)
        act_exit.triggered.connect(self.close)
        file_menu.addAction(act_exit)

        # Mode Menu
        mode_menu = mb.addMenu("&Mode")
        act_toggle_mode = QAction("Toggle Reading/Clipping Mode (C)", self)
        act_toggle_mode.triggered.connect(self.toggle_mode)
        mode_menu.addAction(act_toggle_mode)

        # View Menu
        view_menu = mb.addMenu("&View")
        act_cmd_palette = QAction("Command Palette...", self)
        act_cmd_palette.setShortcut(QKeySequence("Ctrl+Shift+P"))
        act_cmd_palette.triggered.connect(self.open_command_palette)
        view_menu.addAction(act_cmd_palette)

        view_menu.addSeparator()
        act_toggle_layout = QAction("Toggle Page Layout (Continuous/Single Page) (V)", self)
        act_toggle_layout.triggered.connect(self.canvas_view.toggle_layout_mode)
        view_menu.addAction(act_toggle_layout)

        view_menu.addSeparator()
        act_zoom_in = QAction("Zoom In", self)
        act_zoom_in.setShortcut(QKeySequence.ZoomIn)
        act_zoom_in.triggered.connect(self.canvas_view.zoom_in)
        view_menu.addAction(act_zoom_in)

        act_zoom_out = QAction("Zoom Out", self)
        act_zoom_out.setShortcut(QKeySequence.ZoomOut)
        act_zoom_out.triggered.connect(self.canvas_view.zoom_out)
        view_menu.addAction(act_zoom_out)

        act_fit_w = QAction("Zoom to Fit Width", self)
        act_fit_w.triggered.connect(self.canvas_view.zoom_to_fit_width)
        view_menu.addAction(act_fit_w)

        act_fit_p = QAction("Zoom to Fit Page", self)
        act_fit_p.triggered.connect(self.canvas_view.zoom_to_fit_page)
        view_menu.addAction(act_fit_p)

    def create_tool_bar(self):
        tb = QToolBar("Main Controls")
        tb.setIconSize(QSize(20, 20))
        self.addToolBar(tb)

        btn_open = QPushButton("Open PDF")
        btn_open.clicked.connect(self.open_pdf_dialog)
        tb.addWidget(btn_open)

        btn_download = QPushButton("Download English Paper")
        btn_download.setStyleSheet("background-color: #2563EB; color: #FFFFFF; font-weight: 600; border-radius: 6px; border: none;")
        btn_download.clicked.connect(self.open_download_newspaper_dialog)
        tb.addWidget(btn_download)

        tb.addSeparator()

        btn_cmd = QPushButton("Commands (Ctrl+Shift+P)")
        btn_cmd.setStyleSheet("background-color: #18181B; border: 1px solid #3F3F46; border-radius: 6px; color: #FAFAFA;")
        btn_cmd.clicked.connect(self.open_command_palette)
        tb.addWidget(btn_cmd)

        tb.addSeparator()

        self.btn_mode_toggle = QPushButton("Reading Mode")
        self.btn_mode_toggle.setStyleSheet("background-color: #2563EB; color: #FFFFFF; font-weight: 600; padding: 6px 14px; border-radius: 6px; border: none;")
        self.btn_mode_toggle.clicked.connect(self.toggle_mode)
        tb.addWidget(self.btn_mode_toggle)

        tb.addSeparator()

        self.btn_layout_toggle = QPushButton("📜 Continuous Scroll")
        self.btn_layout_toggle.setStyleSheet("background-color: #1E293B; color: #38BDF8; font-weight: 600; padding: 6px 14px; border-radius: 6px; border: 1px solid #334155;")
        self.btn_layout_toggle.clicked.connect(self.canvas_view.toggle_layout_mode)
        tb.addWidget(self.btn_layout_toggle)

        tb.addSeparator()

        btn_prev = QPushButton("Prev")
        btn_prev.clicked.connect(self.prev_page)
        tb.addWidget(btn_prev)

        self.lbl_page_info = QLabel(" Page 0 / 0 ")
        self.lbl_page_info.setStyleSheet("color: #FAFAFA; font-weight: 600; padding: 0 6px;")
        tb.addWidget(self.lbl_page_info)

        btn_next = QPushButton("Next")
        btn_next.clicked.connect(self.next_page)
        tb.addWidget(btn_next)

        tb.addSeparator()

        tb.addWidget(QLabel("Zoom:"))
        self.zoom_combo = QComboBox()
        self.zoom_combo.addItems([
            "Fit Width", "Fit Page", "50%", "75%", "100%", "125%", "150%", "200%", "300%", "400%", "500%"
        ])
        self.zoom_combo.setCurrentText("Fit Width")
        self.zoom_combo.currentTextChanged.connect(self.on_zoom_preset_changed)
        tb.addWidget(self.zoom_combo)

        tb.addSeparator()

        tb.addWidget(QLabel("Reading View:"))
        self.reading_quality_combo = QComboBox()
        self.reading_quality_combo.addItems(["Auto", "Performance", "Balanced", "High Quality"])
        self.reading_quality_combo.setCurrentText("Auto")
        self.reading_quality_combo.currentTextChanged.connect(self.on_reading_quality_changed)
        tb.addWidget(self.reading_quality_combo)

        tb.addSeparator()

        tb.addWidget(QLabel("Export Quality:"))
        self.export_dpi_combo = QComboBox()
        self.export_dpi_combo.addItems(["150 DPI", "300 DPI (Default)", "600 DPI"])
        self.export_dpi_combo.setCurrentText("300 DPI (Default)")
        self.export_dpi_combo.currentTextChanged.connect(self.on_export_dpi_changed)
        tb.addWidget(self.export_dpi_combo)

        tb.addSeparator()

        btn_basket = QPushButton("Add to Basket")
        btn_basket.setStyleSheet("background-color: #18181B; font-weight: 600; border: 1px solid #3B82F6; border-radius: 6px;")
        btn_basket.clicked.connect(self.on_add_to_basket)
        tb.addWidget(btn_basket)

        btn_save = QPushButton("Save All Basket")
        btn_save.setStyleSheet("background-color: #16A34A; color: #FFFFFF; font-weight: 600; border-radius: 6px; border: none;")
        btn_save.clicked.connect(self.on_batch_save)
        tb.addWidget(btn_save)

    def setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+O"), self, self.open_pdf_dialog)
        QShortcut(QKeySequence("Ctrl+S"), self, self.on_add_to_basket)
        QShortcut(QKeySequence("Ctrl+Shift+P"), self, self.open_command_palette)
        QShortcut(QKeySequence("Ctrl+K"), self, self.open_command_palette)
        QShortcut(QKeySequence("Ctrl+F"), self, lambda: self.sidebar.tab_widget.setCurrentIndex(2))
        QShortcut(QKeySequence("Ctrl++"), self, self.canvas_view.zoom_in)
        QShortcut(QKeySequence("Ctrl+-"), self, self.canvas_view.zoom_out)
        QShortcut(QKeySequence("C"), self, self.toggle_mode)
        QShortcut(QKeySequence("V"), self, self.canvas_view.toggle_layout_mode)
        QShortcut(QKeySequence("Delete"), self, self.on_undo_selection)

    def setup_command_palette(self):
        self.cmd_palette = CommandPaletteDialog(self)
        cp = self.cmd_palette

        cp.register_command("Open PDF Newspaper...", "File", "Ctrl+O", self.open_pdf_dialog)
        cp.register_command("Download English Newspaper...", "File", "Ctrl+D", self.open_download_newspaper_dialog)
        cp.register_command("Toggle Reading / Clipping Mode", "Mode", "C", self.toggle_mode)
        cp.register_command("Toggle Page Layout Mode (Continuous Scroll / Single)", "Mode", "V", self.canvas_view.toggle_layout_mode)
        cp.register_command("Add Current Selection to Basket", "Clip", "Ctrl+S", self.on_add_to_basket)
        cp.register_command("Save All Basket Clips (Batch Export)", "Export", "Ctrl+Shift+S", self.on_batch_save)
        cp.register_command("Export Basket to ZIP Archive", "Export", "", self.on_export_zip)
        cp.register_command("Export Combined PDF Report", "Export", "", self.on_export_pdf)
        cp.register_command("Search Knowledge Library", "Search", "Ctrl+F", lambda: self.sidebar.tab_widget.setCurrentIndex(2))
        cp.register_command("Focus Clip Basket Panel", "View", "", lambda: self.sidebar.tab_widget.setCurrentIndex(0))
        cp.register_command("Focus Page Thumbnails", "View", "", lambda: self.sidebar.tab_widget.setCurrentIndex(1))
        cp.register_command("Set Workspace: Research (Default)", "Workspace", "", lambda: self.set_workspace("RESEARCH"))
        cp.register_command("Set Workspace: Reading Focus", "Workspace", "", lambda: self.set_workspace("READING"))
        cp.register_command("Set Workspace: Library Search", "Workspace", "", lambda: self.set_workspace("LIBRARY"))
        cp.register_command("Zoom: Fit Width", "View", "", lambda: self.on_zoom_preset_changed("Fit Width"))
        cp.register_command("Zoom: Fit Page", "View", "", lambda: self.on_zoom_preset_changed("Fit Page"))
        cp.register_command("Zoom: 50%", "View", "", lambda: self.on_zoom_preset_changed("50%"))
        cp.register_command("Zoom: 75%", "View", "", lambda: self.on_zoom_preset_changed("75%"))
        cp.register_command("Zoom: 100%", "View", "", lambda: self.on_zoom_preset_changed("100%"))
        cp.register_command("Zoom: 125%", "View", "", lambda: self.on_zoom_preset_changed("125%"))
        cp.register_command("Zoom: 150%", "View", "", lambda: self.on_zoom_preset_changed("150%"))
        cp.register_command("Zoom: 200%", "View", "", lambda: self.on_zoom_preset_changed("200%"))

    def setup_event_subscriptions(self):
        """Subscribes to system-wide EventBus topics."""
        event_bus.subscribe("BasketChanged", self.on_basket_event_changed)
        event_bus.subscribe("ExportCompleted", lambda data: self.update_status_bar("Batch Export Finished."))

    def on_basket_event_changed(self, data):
        self.lbl_queue.setText(f" Queue: {len(self.basket_manager.items)} ")
        self.sidebar.refresh_basket_list()

    def open_command_palette(self):
        if self.cmd_palette:
            pos = self.mapToGlobal(self.rect().center())
            self.cmd_palette.move(pos.x() - 310, pos.y() - 190)
            self.cmd_palette.search_input.clear()
            self.cmd_palette.show()
            self.cmd_palette.search_input.setFocus()

    def set_workspace(self, name: str):
        if name == "READING":
            self.splitter.setSizes([1300, 0])
        elif name == "LIBRARY":
            self.splitter.setSizes([500, 800])
            self.sidebar.tab_widget.setCurrentIndex(2)
        else:  # RESEARCH (Default)
            self.splitter.setSizes([940, 440])
            self.sidebar.tab_widget.setCurrentIndex(0)
        self.update_status_bar(f"Switched workspace to '{name}'.")
        self.persist_session()

    def restore_session_state(self):
        """Restores session snapshot from disk upon startup."""
        st = self.session_manager.state
        if st.pdf_path and Path(st.pdf_path).exists():
            self.load_pdf(Path(st.pdf_path))
            if st.current_page < self.total_pages:
                self.current_page = st.current_page
                self.render_current_page()

    def persist_session(self):
        """Persists current state snapshot."""
        st = SessionState(
            pdf_path=str(self.pdf_handler.file_path) if self.pdf_handler.file_path else None,
            current_page=self.current_page,
            zoom_factor=self.canvas_view.zoom_factor,
            mode=self.canvas_view.mode.value,
            sidebar_tab=self.sidebar.tab_widget.currentIndex(),
            splitter_sizes=self.splitter.sizes(),
        )
        self.session_manager.save_session(st)

    def closeEvent(self, event):
        self.persist_session()
        super().closeEvent(event)

    def toggle_mode(self):
        new_mode = AppMode.CLIPPING if self.canvas_view.mode == AppMode.READING else AppMode.READING
        self.canvas_view.set_mode(new_mode)

    def on_mode_changed(self, mode: AppMode):
        if mode == AppMode.READING:
            self.btn_mode_toggle.setText("📖 Reading Mode")
            self.btn_mode_toggle.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; padding: 6px 14px;")
            self.lbl_mode.setText(" READING MODE ")
            self.lbl_mode.setStyleSheet("background: #007ACC; color: white; font-weight: bold; border-radius: 4px; padding: 2px 8px;")
            self.update_status_bar("Reading Mode active. Click and drag to scroll newspaper.")
        else:
            self.btn_mode_toggle.setText("✂ Clipping Mode")
            self.btn_mode_toggle.setStyleSheet("background-color: #D32F2F; color: white; font-weight: bold; padding: 6px 14px;")
            self.lbl_mode.setText(" CLIPPING MODE ")
            self.lbl_mode.setStyleSheet("background: #D32F2F; color: white; font-weight: bold; border-radius: 4px; padding: 2px 8px;")
            self.update_status_bar("Clipping Mode active. Draw rectangle selection over article.")

    def open_download_newspaper_dialog(self):
        """Opens the English Newspaper Downloader dialog."""
        dlg = DownloadNewspaperDialog(parent=self)
        dlg.newspaper_downloaded.connect(lambda path_str: self.load_pdf(Path(path_str)))
        dlg.exec()

    def open_pdf_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open PDF Newspaper", "", "PDF Files (*.pdf);;All Files (*)"
        )
        if file_path:
            self.load_pdf(Path(file_path))

    def load_pdf(self, path: Path):
        try:
            self.total_pages = self.pdf_handler.open_pdf(path)
            self.current_page = 0
            self.canvas_view.clear_all_selections()
            self.undo_redo_manager.clear()
            self.canvas_view.rebuild_canvas_layout()
            self.lbl_page_info.setText(f" Page 1 / {self.total_pages} ")
            self.sidebar.load_pdf_thumbnails()
            self.update_status_bar(f"Loaded '{path.name}' ({self.total_pages} pages).")
            self.persist_session()
        except Exception as e:
            QMessageBox.critical(self, "Error Loading PDF", str(e))

    def render_current_page(self):
        if self.total_pages == 0:
            return
        self.canvas_view.rebuild_canvas_layout()
        self.lbl_page_info.setText(f" Page {self.current_page + 1} / {self.total_pages} ")

    def trigger_lazy_prerender(self):
        pass

    def jump_to_page(self, page_idx: int):
        if 0 <= page_idx < self.total_pages:
            self.current_page = page_idx
            self.canvas_view.jump_to_page(page_idx)
            self.lbl_page_info.setText(f" Page {self.current_page + 1} / {self.total_pages} ")
            self.sidebar.select_thumbnail(page_idx)
            self.persist_session()

    def prev_page(self):
        if self.current_page > 0:
            self.jump_to_page(self.current_page - 1)

    def next_page(self):
        if self.current_page < self.total_pages - 1:
            self.jump_to_page(self.current_page + 1)

    def on_canvas_page_changed(self, page_idx: int):
        self.current_page = page_idx
        self.lbl_page_info.setText(f" Page {self.current_page + 1} / {self.total_pages} ")
        self.sidebar.select_thumbnail(page_idx)

    def on_canvas_zoom_changed(self, zoom: float):
        zoom_pct = int(round(zoom * 100))
        pct_str = f"{zoom_pct}%"
        if self.zoom_combo.findText(pct_str) != -1:
            self.zoom_combo.blockSignals(True)
            self.zoom_combo.setCurrentText(pct_str)
            self.zoom_combo.blockSignals(False)

    def on_layout_mode_changed(self, mode: ViewLayoutMode):
        if mode == ViewLayoutMode.CONTINUOUS:
            self.btn_layout_toggle.setText("📜 Continuous Scroll")
            self.btn_layout_toggle.setStyleSheet("background-color: #1E293B; color: #38BDF8; font-weight: 600; padding: 6px 14px; border-radius: 6px; border: 1px solid #334155;")
            self.update_status_bar("Continuous Vertical Scroll Mode active.")
        else:
            self.btn_layout_toggle.setText("📄 Single Page")
            self.btn_layout_toggle.setStyleSheet("background-color: #18181B; color: #FAFAFA; font-weight: 500; padding: 6px 14px; border-radius: 6px; border: 1px solid #27272A;")
            self.update_status_bar("Single Page View Mode active.")

    def on_zoom_preset_changed(self, text: str):
        if self.total_pages == 0:
            return
        if text == "Fit Width":
            self.canvas_view.zoom_to_fit_width()
        elif text == "Fit Page":
            self.canvas_view.zoom_to_fit_page()
        else:
            try:
                val = float(text.replace("%", "").strip())
                self.canvas_view.set_zoom(val / 100.0)
            except ValueError:
                pass

    def on_reading_quality_changed(self, text: str):
        if text == "Performance":
            mult = ReadingQuality.PERFORMANCE.multiplier
        elif text == "Balanced":
            mult = ReadingQuality.BALANCED.multiplier
        elif text == "High Quality":
            mult = ReadingQuality.HIGH_QUALITY.multiplier
        else:
            mult = ReadingQuality.AUTO.multiplier

        self.config.reading_quality = text.lower().replace(" ", "_")
        self.config.save()
        self.canvas_view.set_reading_quality_multiplier(mult)
        self.update_status_bar(f"Reading view quality set to '{text}'.")

    def on_export_dpi_changed(self, text: str):
        if "150" in text:
            self.config.dpi = QualityDPI.NORMAL.value
        elif "600" in text:
            self.config.dpi = QualityDPI.ULTRA.value
        else:
            self.config.dpi = QualityDPI.HIGH.value
        self.config.save()
        self.update_status_bar(f"Configured export saved clip quality to {self.config.dpi} DPI (Viewing unaffected).")

    def on_canvas_selection_changed(self):
        selections = self.canvas_view.active_selections
        self.update_status_bar(f"Active selections on canvas: {len(selections)} region(s).")

    def on_add_next_page(self):
        if not self.canvas_view.active_selections:
            QMessageBox.information(
                self, "Add Next Page", "Select an article section on this page first."
            )
            return
        if self.current_page < self.total_pages - 1:
            self.next_page()
            self.update_status_bar("Navigated to next page. Draw continuation box.")

    def on_add_to_basket(self):
        selections = list(self.canvas_view.active_selections)
        if not selections:
            QMessageBox.warning(
                self, "No Selection", "Please draw a rectangular selection over the article first (Switch to Clipping Mode)."
            )
            return

        available_tags = self.db_manager.get_tags()
        dlg = AddToBasketDialog(available_tags, default_title=f"Article Page {self.current_page + 1}", parent=self)
        if dlg.exec() == QDialog.Accepted:
            data = dlg.get_data()

            thumb_img = self.pdf_handler.crop_selection(selections[0].page_index, selections[0].rect, dpi=100)
            thumb_b64 = pil_to_b64(thumb_img)

            basket_item = BasketItem(
                title=data["title"],
                selections=selections,
                newspaper=data["newspaper"],
                date=data["date"],
                tags=data["tags"],
                notes=data["notes"],
                dpi=self.config.dpi,
                thumbnail_b64=thumb_b64,
            )

            self.basket_manager.add_item(basket_item)
            self.canvas_view.clear_all_selections()
            event_bus.publish("BasketChanged", self.basket_manager.items)

            self.canvas_view.set_mode(AppMode.READING)
            self.update_status_bar(f"Added '{basket_item.title}' to Clip Basket. Continued Reading Mode.")

    def on_batch_save(self):
        items = list(self.basket_manager.items)
        if not items:
            QMessageBox.information(self, "Basket Empty", "Your Clip Basket is empty. Add articles to basket first.")
            return

        if self.export_worker and self.export_worker.isRunning():
            QMessageBox.warning(self, "Export Running", "Background export is already in progress.")
            return

        self.export_worker = BatchExportWorker(self.export_service, items)
        self.export_worker.progress_changed.connect(self.on_export_progress)
        self.export_worker.item_completed.connect(self.on_export_item_completed)
        self.export_worker.batch_finished.connect(self.on_export_batch_finished)
        self.export_worker.start()

        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.update_status_bar("Started background batch export...")

    def on_export_progress(self, current: int, total: int, status_text: str):
        pct = int((current / total) * 100)
        self.progress_bar.setValue(pct)
        self.update_status_bar(f"Saving article {current}/{total}... ({status_text})")

    def on_export_item_completed(self, item_id: str, article: Article):
        self.basket_manager.remove_item(item_id)
        event_bus.publish("BasketChanged", self.basket_manager.items)
        self.sidebar.refresh_tags()
        self.sidebar.refresh_articles()

    def on_export_batch_finished(self, success_count: int, fail_count: int):
        self.progress_bar.setVisible(False)
        event_bus.publish("BasketChanged", self.basket_manager.items)
        event_bus.publish("ExportCompleted", success_count)
        self.update_status_bar(f"✓ Batch export finished: {success_count} saved, {fail_count} failed.")
        QMessageBox.information(
            self,
            "Batch Export Complete",
            f"Batch processing completed!\n\nSuccessfully saved: {success_count} article(s)\nFailed: {fail_count}",
        )

    def on_export_zip(self):
        articles = self.db_manager.get_all_articles()
        if not articles:
            QMessageBox.warning(self, "No Articles", "No exported articles available in database to package into ZIP.")
            return

        file_path, _ = QFileDialog.getSaveFileName(self, "Export Articles ZIP Archive", "articles_export.zip", "ZIP Archives (*.zip)")
        if file_path:
            self.export_service.export_basket_to_zip(articles, Path(file_path))
            QMessageBox.information(self, "ZIP Export", f"ZIP archive exported successfully to:\n{file_path}")

    def on_export_pdf(self):
        articles = self.db_manager.get_all_articles()
        if not articles:
            QMessageBox.warning(self, "No Articles", "No exported articles available in database to build combined PDF.")
            return

        file_path, _ = QFileDialog.getSaveFileName(self, "Export Combined PDF Report", "clipped_articles_report.pdf", "PDF Documents (*.pdf)")
        if file_path:
            self.export_service.export_basket_to_combined_pdf(articles, Path(file_path))
            QMessageBox.information(self, "PDF Export", f"Combined PDF report exported successfully to:\n{file_path}")

    def on_undo_selection(self):
        self.canvas_view.remove_last_selection()

    def update_status_bar(self, msg: str):
        self.status_bar.showMessage(msg)
