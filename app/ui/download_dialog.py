import os
import re
from pathlib import Path
from typing import List, Tuple, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QComboBox,
    QLineEdit,
    QPushButton,
    QProgressBar,
    QCheckBox,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
)

from app.services.english_downloader import EnglishDownloaderService


class FetchPapersWorker(QThread):
    finished_signal = Signal(list, str)  # (papers, error_msg)

    def run(self):
        try:
            papers = EnglishDownloaderService.fetch_available_papers()
            self.finished_signal.emit(papers, "")
        except Exception as e:
            self.finished_signal.emit([], str(e))


class FetchEditionsWorker(QThread):
    finished_signal = Signal(list, str)  # (editions, error_msg)

    def __init__(self, paper_url: str):
        super().__init__()
        self.paper_url = paper_url

    def run(self):
        try:
            editions = EnglishDownloaderService.fetch_paper_editions(self.paper_url)
            self.finished_signal.emit(editions, "")
        except Exception as e:
            self.finished_signal.emit([], str(e))


class DownloadWorker(QThread):
    progress_signal = Signal(int, int)  # (downloaded, total)
    finished_signal = Signal(str, str)  # (dest_path, error_msg)

    def __init__(self, file_id: str, dest_path: Path):
        super().__init__()
        self.file_id = file_id
        self.dest_path = dest_path

    def run(self):
        try:
            def on_progress(downloaded, total):
                self.progress_signal.emit(downloaded, total)

            EnglishDownloaderService.download_file_from_gdrive(
                self.file_id, self.dest_path, progress_callback=on_progress
            )
            self.finished_signal.emit(str(self.dest_path), "")
        except Exception as e:
            self.finished_signal.emit("", str(e))


class DownloadNewspaperDialog(QDialog):
    """Modern PySide6 dialog to browse and download English newspapers."""
    newspaper_downloaded = Signal(str)  # Emits file path upon successful download

    def __init__(self, download_dir: Optional[Path] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Download English Newspapers")
        self.setMinimumSize(560, 480)

        script_dir = Path(__file__).resolve().parent.parent.parent
        self.download_dir = download_dir or (script_dir / "Articles")
        self.download_dir.mkdir(parents=True, exist_ok=True)

        self.all_papers: List[Tuple[str, str]] = []
        self.current_editions: List[Tuple[str, str, str]] = []

        self.worker_papers: Optional[FetchPapersWorker] = None
        self.worker_editions: Optional[FetchEditionsWorker] = None
        self.worker_download: Optional[DownloadWorker] = None

        self.init_ui()
        self.load_papers()

    def closeEvent(self, event):
        self.cleanup_workers()
        super().closeEvent(event)

    def reject(self):
        self.cleanup_workers()
        super().reject()

    def cleanup_workers(self):
        for w in [self.worker_papers, self.worker_editions, self.worker_download]:
            if w and w.isRunning():
                try:
                    w.finished_signal.disconnect()
                except Exception:
                    pass
                w.quit()
                w.wait(1000)

    def init_ui(self):
        layout = QVBoxLayout(self)

        # Title / Description
        lbl_header = QLabel("Browse and Download English ePapers")
        lbl_header.setStyleSheet("font-size: 16px; font-weight: bold; color: #007ACC;")
        layout.addWidget(lbl_header)

        # Search Bar
        search_layout = QHBoxLayout()
        search_layout.addWidget(QLabel("Search Paper:"))
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("e.g. Economic Times, Mint, Business Standard...")
        self.txt_search.textChanged.connect(self.filter_papers)
        search_layout.addWidget(self.txt_search)
        layout.addLayout(search_layout)

        # Papers List Widget
        layout.addWidget(QLabel("Select English Newspaper:"))
        self.list_papers = QListWidget()
        self.list_papers.setMinimumHeight(140)
        self.list_papers.itemSelectionChanged.connect(self.on_paper_selected)
        layout.addWidget(self.list_papers)

        # Form Layout for Date Edition Selection
        form_layout = QFormLayout()
        self.combo_editions = QComboBox()
        form_layout.addRow("Available Date:", self.combo_editions)
        layout.addLayout(form_layout)

        # Open immediately Checkbox
        self.chk_open_immediately = QCheckBox("Open downloaded newspaper in Clipper immediately")
        self.chk_open_immediately.setChecked(True)
        layout.addWidget(self.chk_open_immediately)

        # Progress Bar & Status Label
        self.lbl_status = QLabel("Loading available newspapers...")
        self.lbl_status.setStyleSheet("color: #A1A1AA; font-style: italic;")
        layout.addWidget(self.lbl_status)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Buttons
        btn_layout = QHBoxLayout()
        self.btn_cancel = QPushButton("Close")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_download = QPushButton("📥 Download ePaper")
        self.btn_download.setStyleSheet("background-color: #007ACC; font-weight: bold; padding: 8px 16px;")
        self.btn_download.setEnabled(False)
        self.btn_download.clicked.connect(self.start_download)

        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.btn_download)
        layout.addLayout(btn_layout)

    def load_papers(self):
        self.lbl_status.setText("Fetching English newspapers directory...")
        self.worker_papers = FetchPapersWorker()
        self.worker_papers.finished_signal.connect(self.on_papers_fetched)
        self.worker_papers.start()

    def on_papers_fetched(self, papers: List[Tuple[str, str]], error: str):
        if error:
            self.lbl_status.setText(f"Error fetching papers: {error}")
            QMessageBox.warning(self, "Network Error", f"Failed to fetch newspapers list.\n{error}")
            return

        self.all_papers = papers
        self.filter_papers()
        self.lbl_status.setText(f"Loaded {len(papers)} English newspapers. Select a newspaper above.")

    def filter_papers(self):
        query = self.txt_search.text().strip().lower()
        self.list_papers.clear()

        for name, url in self.all_papers:
            if not query or query in name.lower():
                item = QListWidgetItem(f"📰 {name}")
                item.setData(Qt.UserRole, (name, url))
                self.list_papers.addItem(item)

        if self.list_papers.count() > 0:
            self.list_papers.setCurrentRow(0)

    def on_paper_selected(self):
        curr = self.list_papers.currentItem()
        if not curr:
            self.combo_editions.clear()
            self.btn_download.setEnabled(False)
            return

        if self.worker_editions and self.worker_editions.isRunning():
            try:
                self.worker_editions.finished_signal.disconnect()
            except Exception:
                pass
            self.worker_editions.quit()
            self.worker_editions.wait(1000)

        name, url = curr.data(Qt.UserRole)
        self.lbl_status.setText(f"Fetching dates for {name}...")
        self.btn_download.setEnabled(False)
        self.combo_editions.clear()

        self.worker_editions = FetchEditionsWorker(url)
        self.worker_editions.finished_signal.connect(self.on_editions_fetched)
        self.worker_editions.start()

    def on_editions_fetched(self, editions: List[Tuple[str, str, str]], error: str):
        if error:
            self.lbl_status.setText(f"Error fetching dates: {error}")
            return

        self.current_editions = editions
        self.combo_editions.clear()

        for date_str, drive_url, file_id in editions:
            self.combo_editions.addItem(f"📅 {date_str}", (date_str, drive_url, file_id))

        if editions:
            self.lbl_status.setText(f"Found {len(editions)} available edition(s). Ready to download.")
            self.btn_download.setEnabled(True)
        else:
            self.lbl_status.setText("No download editions found for this paper.")
            self.btn_download.setEnabled(False)

    def start_download(self):
        curr_paper = self.list_papers.currentItem()
        if not curr_paper or self.combo_editions.currentIndex() < 0:
            return

        name, _ = curr_paper.data(Qt.UserRole)
        date_str, drive_url, file_id = self.combo_editions.currentData()

        clean_paper_name = re.sub(r'[^a-zA-Z0-9_]', '_', name.replace(' ', '_'))
        clean_date = date_str.replace(" ", "-")
        filename = f"{clean_paper_name}_{clean_date}.pdf"

        target_folder = self.download_dir / clean_paper_name
        target_folder.mkdir(parents=True, exist_ok=True)
        dest_path = target_folder / filename

        self.btn_download.setEnabled(False)
        self.btn_cancel.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.lbl_status.setText(f"Downloading {name} ({date_str})...")

        self.worker_download = DownloadWorker(file_id, dest_path)
        self.worker_download.progress_signal.connect(self.on_download_progress)
        self.worker_download.finished_signal.connect(self.on_download_finished)
        self.worker_download.start()

    def on_download_progress(self, downloaded: int, total: int):
        if total > 0:
            pct = int((downloaded / total) * 100)
            self.progress_bar.setValue(pct)
            self.lbl_status.setText(f"Downloading... {downloaded / (1024*1024):.2f} MB / {total / (1024*1024):.2f} MB ({pct}%)")
        else:
            self.lbl_status.setText(f"Downloading... {downloaded / (1024*1024):.2f} MB")

    def on_download_finished(self, dest_path: str, error: str):
        self.progress_bar.setVisible(False)
        self.btn_download.setEnabled(True)
        self.btn_cancel.setEnabled(True)

        if error:
            self.lbl_status.setText(f"Download failed: {error}")
            QMessageBox.critical(self, "Download Error", f"Failed to download newspaper PDF.\n\n{error}")
            return

        self.lbl_status.setText("Download completed successfully!")

        if self.chk_open_immediately.isChecked():
            self.newspaper_downloaded.emit(dest_path)
            self.accept()
        else:
            QMessageBox.information(
                self,
                "Download Complete",
                f"Newspaper downloaded successfully:\n{dest_path}"
            )

