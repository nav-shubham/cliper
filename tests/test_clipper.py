import sys
import tempfile
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFont
import fitz

from app.config import AppConfig, QualityDPI
from app.database.db_manager import DatabaseManager
from app.pdf.pdf_handler import PDFHandler
from app.services.article_service import ArticleService
from app.services.basket_manager import BasketManager
from app.services.export_service import ExportService
from app.models.article import SelectionRect, PageSelection, BasketItem, merge_overlapping_selections


def create_dummy_newspaper_pdf(pdf_path: Path):
    """Generates a 2-page dummy newspaper PDF for testing."""
    doc = fitz.open()

    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((50, 50), "THE DAILY TIMES - 2026-07-27", fontsize=18)
    p1.insert_text((50, 100), "MAJOR TAX REFORM ANNOUNCED IN PARLIAMENT", fontsize=14)
    p1.insert_text(
        (50, 130),
        "The Finance Minister today introduced key amendments to the GST Act.\n"
        "Taxpayers will see simplified compliance procedures starting next quarter.\n"
        "Continued on page 2...",
        fontsize=11,
    )

    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((50, 50), "PAGE 2 - CONTINUED FROM PAGE 1", fontsize=12)
    p2.insert_text(
        (50, 80),
        "Experts welcome the move as a major boost to economic growth.\n"
        "Audit guidelines will also be streamlined accordingly.",
        fontsize=11,
    )

    doc.save(str(pdf_path))
    doc.close()


def test_overlapping_selections_merge():
    """Tests that overlapping rectangles on the same page merge into a single continuous bounding box."""
    sel1 = PageSelection(page_index=0, rect=SelectionRect(x0=50, y0=100, x1=400, y1=300))
    sel2 = PageSelection(page_index=0, rect=SelectionRect(x0=50, y0=280, x1=400, y1=500))  # Overlaps y=280..300

    merged = merge_overlapping_selections([sel1, sel2])
    assert len(merged) == 1
    assert merged[0].rect.x0 == 50
    assert merged[0].rect.y0 == 100
    assert merged[0].rect.x1 == 400
    assert merged[0].rect.y1 == 500
    print("Overlapping selections merge unit test passed!")


def test_pdf_clipper_workflow():
    test_overlapping_selections_merge()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        tmp_path = Path(tmp_dir)
        pdf_path = tmp_path / "test_newspaper.pdf"
        db_path = tmp_path / "test_articles.db"
        basket_path = tmp_path / "basket.json"
        export_dir = tmp_path / "Articles"

        create_dummy_newspaper_pdf(pdf_path)

        config = AppConfig(articles_dir=export_dir, db_path=db_path, dpi=QualityDPI.HIGH.value, auto_crop=True)
        db_manager = DatabaseManager(db_path)
        pdf_handler = PDFHandler()
        basket_manager = BasketManager(basket_path)
        article_service = ArticleService(config, db_manager, pdf_handler)
        export_service = ExportService(article_service, pdf_handler)

        pages_count = pdf_handler.open_pdf(pdf_path)
        assert pages_count == 2

        # 3. Simulate overlapping selections on Page 1 & Page 2
        sel1 = PageSelection(page_index=0, rect=SelectionRect(x0=40, y0=90, x1=550, y1=250))
        sel1_overlap = PageSelection(page_index=0, rect=SelectionRect(x0=40, y0=240, x1=550, y1=350))

        sel2 = PageSelection(page_index=1, rect=SelectionRect(x0=40, y0=40, x1=550, y1=150))

        basket_item = BasketItem(
            title="GST Tax Reform 2026",
            selections=[sel1, sel1_overlap, sel2],
            newspaper="The Daily Times",
            tags=["Tax", "GST"],
            notes="Important reference for audit.",
            date="2026-07-27",
            dpi=300,
        )

        # Overlapping selections on Page 1 should be merged into 1 continuous selection
        assert len(basket_item.selections) == 2  # 1 continuous selection on Page 1, 1 on Page 2

        basket_manager.add_item(basket_item)
        assert len(basket_manager.items) == 1

        exported_article = export_service.export_single_basket_item(basket_item)

        assert exported_article.id is not None
        assert exported_article.title == "GST Tax Reform 2026"
        assert exported_article.page_numbers == [1, 2]

        art_folder = Path(exported_article.folder_path)
        assert art_folder.exists()
        assert len(list(art_folder.glob("*.jpg"))) == 1
        assert len(list(art_folder.glob("*.txt"))) == 1
        assert len(list(art_folder.glob("*.md"))) == 1

        pdf_handler.close()
        print("All integration & Clip Basket tests passed successfully!")


def test_canvas_zoom_and_continuous_scroll():
    from PySide6.QtWidgets import QApplication
    from app.ui.pdf_canvas import PDFCanvasView, ViewLayoutMode

    app = QApplication.instance() or QApplication([])

    canvas = PDFCanvasView()
    assert canvas.layout_mode == ViewLayoutMode.CONTINUOUS
    assert canvas.zoom_factor == 1.0

    canvas.zoom_in()
    assert canvas.zoom_factor > 1.0

    canvas.zoom_out()
    assert abs(canvas.zoom_factor - 1.0) < 0.05

    canvas.set_layout_mode(ViewLayoutMode.SINGLE_PAGE)
    assert canvas.layout_mode == ViewLayoutMode.SINGLE_PAGE

    canvas.toggle_layout_mode()
    assert canvas.layout_mode == ViewLayoutMode.CONTINUOUS

    print("Canvas Zoom & Continuous Scroll unit test passed!")


if __name__ == "__main__":
    test_pdf_clipper_workflow()
    test_canvas_zoom_and_continuous_scroll()
