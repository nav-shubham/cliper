from enum import Enum
from typing import Optional, List, Dict, Tuple
from PIL import Image

from PySide6.QtCore import Qt, QRectF, Signal, QPointF, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import (
    QPixmap,
    QPainter,
    QPen,
    QColor,
    QBrush,
    QImage,
    QCursor,
    QTransform,
    QFont,
)
from PySide6.QtWidgets import (
    QGraphicsView,
    QGraphicsScene,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsSimpleTextItem,
    QGraphicsItem,
    QStyleOptionGraphicsItem,
    QWidget,
    QHBoxLayout,
    QPushButton,
    QSlider,
    QLabel,
    QGraphicsOpacityEffect,
)

from app.config import AppMode
from app.models.article import SelectionRect, PageSelection, merge_overlapping_selections
from app.pdf.pdf_handler import PDFHandler
from app.utils.render_worker import PageRenderWorker
from app.utils.logger import logger


class ViewLayoutMode(Enum):
    SINGLE_PAGE = "SINGLE_PAGE"
    CONTINUOUS = "CONTINUOUS"


def pil_to_qpixmap(pil_img: Image.Image, dpr: float = 1.0) -> QPixmap:
    """Converts a PIL Image to PySide6 QPixmap with exact Device Pixel Ratio set."""
    if pil_img.mode != "RGB":
        pil_img = pil_img.convert("RGB")
    data = pil_img.tobytes("raw", "RGB")
    qimg = QImage(data, pil_img.width, pil_img.height, pil_img.width * 3, QImage.Format_RGB888)
    qpixmap = QPixmap.fromImage(qimg)
    qpixmap.setDevicePixelRatio(dpr)
    return qpixmap


class ZoomToastWidget(QLabel):
    """Subtle floating toast overlay indicating current zoom percentage upon changes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("""
            QLabel {
                background-color: rgba(24, 24, 27, 0.92);
                color: #FAFAFA;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 6px 16px;
                font-size: 14px;
                font-weight: 600;
            }
        """)

        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self.opacity_effect.setOpacity(0.0)

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.setInterval(900)
        self.hide_timer.timeout.connect(self.fade_out)

    def show_toast(self, text: str):
        self.setText(text)
        self.adjustSize()

        if self.parent():
            pw = self.parent().width()
            ph = self.parent().height()
            self.move((pw - self.width()) // 2, ph - 110)

        self.show()
        self.raise_()
        self.opacity_effect.setOpacity(1.0)
        self.hide_timer.start()

    def fade_out(self):
        self.anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.anim.setDuration(250)
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.finished.connect(self.hide)
        self.anim.start()


class CanvasHUDWidget(QWidget):
    """
    Glassmorphic floating control overlay embedded in PDF canvas view.
    Provides professional quick-zoom slider, percentage readout, fit buttons, and view mode toggle.
    """

    zoom_in_requested = Signal()
    zoom_out_requested = Signal()
    zoom_slider_changed = Signal(int)
    fit_width_requested = Signal()
    fit_page_requested = Signal()
    layout_toggle_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            QWidget#CanvasHUDWidget {
                background-color: rgba(18, 18, 21, 0.92);
                border: 1px solid #27272A;
                border-radius: 10px;
            }
            QPushButton {
                background-color: #18181B;
                border: 1px solid #27272A;
                border-radius: 5px;
                color: #FAFAFA;
                padding: 4px 10px;
                font-weight: 500;
                font-size: 12px;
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
            QSlider::groove:horizontal {
                height: 4px;
                background: #27272A;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #2563EB;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #FAFAFA;
                border: 1px solid #3F3F46;
                width: 14px;
                margin-top: -5px;
                margin-bottom: -5px;
                border-radius: 7px;
            }
            QSlider::handle:horizontal:hover {
                background: #3B82F6;
            }
            QLabel {
                color: #A1A1AA;
                font-weight: 600;
                font-size: 12px;
            }
        """)
        self.setObjectName("CanvasHUDWidget")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(8)

        # Zoom Out
        self.btn_out = QPushButton("−")
        self.btn_out.setToolTip("Zoom Out (Ctrl+Minus)")
        self.btn_out.setFixedSize(26, 26)
        self.btn_out.clicked.connect(self.zoom_out_requested.emit)
        layout.addWidget(self.btn_out)

        # Zoom Slider (25% to 500%)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(25, 500)
        self.slider.setValue(100)
        self.slider.setFixedWidth(110)
        self.slider.setToolTip("Drag to zoom (25% to 500%)")
        self.slider.valueChanged.connect(self.zoom_slider_changed.emit)
        layout.addWidget(self.slider)

        # Zoom Percent Button (Clicking resets to 100%)
        self.btn_percent = QPushButton("100%")
        self.btn_percent.setToolTip("Click to reset zoom to 100%")
        self.btn_percent.clicked.connect(lambda: self.zoom_slider_changed.emit(100))
        layout.addWidget(self.btn_percent)

        # Zoom In
        self.btn_in = QPushButton("+")
        self.btn_in.setToolTip("Zoom In (Ctrl+Plus)")
        self.btn_in.setFixedSize(26, 26)
        self.btn_in.clicked.connect(self.zoom_in_requested.emit)
        layout.addWidget(self.btn_in)

        # Fit Width
        self.btn_fit_w = QPushButton("↔ Fit Width")
        self.btn_fit_w.setToolTip("Fit PDF Page to Canvas Width")
        self.btn_fit_w.clicked.connect(self.fit_width_requested.emit)
        layout.addWidget(self.btn_fit_w)

        # Fit Page
        self.btn_fit_p = QPushButton("⤢ Fit Page")
        self.btn_fit_p.setToolTip("Fit Entire PDF Page in Canvas View")
        self.btn_fit_p.clicked.connect(self.fit_page_requested.emit)
        layout.addWidget(self.btn_fit_p)

        # Layout Mode Toggle Button
        self.btn_layout = QPushButton("📜 Continuous")
        self.btn_layout.setToolTip("Toggle Page Layout: Continuous Vertical Scroll vs Single Page View")
        self.btn_layout.setStyleSheet("background-color: #1E293B; border: 1px solid #334155; color: #38BDF8; font-weight: 600;")
        self.btn_layout.clicked.connect(self.layout_toggle_requested.emit)
        layout.addWidget(self.btn_layout)

    def set_zoom_value(self, val_percent: int):
        self.slider.blockSignals(True)
        self.slider.setValue(max(25, min(500, val_percent)))
        self.slider.blockSignals(False)
        self.btn_percent.setText(f"{val_percent}%")

    def set_layout_mode_text(self, mode: ViewLayoutMode):
        if mode == ViewLayoutMode.CONTINUOUS:
            self.btn_layout.setText("📜 Continuous")
            self.btn_layout.setStyleSheet("background-color: #1E293B; border: 1px solid #334155; color: #38BDF8; font-weight: 600;")
        else:
            self.btn_layout.setText("📄 Single Page")
            self.btn_layout.setStyleSheet("background-color: #18181B; border: 1px solid #27272A; color: #FAFAFA; font-weight: 500;")


class ResizableRectItem(QGraphicsRectItem):
    """
    Selection rectangle with 8 interactive resize handles (corners & edges)
    and drag-to-move capabilities across single or multi-page vertical layouts.
    """

    HANDLE_SIZE = 8.0

    HANDLE_TOP_LEFT = "top_left"
    HANDLE_TOP = "top"
    HANDLE_TOP_RIGHT = "top_right"
    HANDLE_RIGHT = "right"
    HANDLE_BOTTOM_RIGHT = "bottom_right"
    HANDLE_BOTTOM = "bottom"
    HANDLE_BOTTOM_LEFT = "bottom_left"
    HANDLE_LEFT = "left"

    def __init__(self, rect: QRectF, page_index: int, page_y_offset: float = 0.0, parent=None):
        super().__init__(rect, parent)
        self.page_index = page_index
        self.page_y_offset = page_y_offset

        self.setFlags(
            QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)

        self.pen_active = QPen(QColor(0, 150, 255, 240), 2, Qt.SolidLine)
        self.brush_active = QBrush(QColor(0, 150, 255, 45))

        self.setPen(self.pen_active)
        self.setBrush(self.brush_active)

        self.active_handle: Optional[str] = None
        self.mouse_press_pos: QPointF = QPointF()
        self.mouse_press_rect: QRectF = QRectF()

    def get_handles(self) -> Dict[str, QRectF]:
        r = self.rect()
        hs = self.HANDLE_SIZE
        hs2 = hs / 2.0

        return {
            self.HANDLE_TOP_LEFT: QRectF(r.left() - hs2, r.top() - hs2, hs, hs),
            self.HANDLE_TOP: QRectF(r.center().x() - hs2, r.top() - hs2, hs, hs),
            self.HANDLE_TOP_RIGHT: QRectF(r.right() - hs2, r.top() - hs2, hs, hs),
            self.HANDLE_RIGHT: QRectF(r.right() - hs2, r.center().y() - hs2, hs, hs),
            self.HANDLE_BOTTOM_RIGHT: QRectF(r.right() - hs2, r.bottom() - hs2, hs, hs),
            self.HANDLE_BOTTOM: QRectF(r.center().x() - hs2, r.bottom() - hs2, hs, hs),
            self.HANDLE_BOTTOM_LEFT: QRectF(r.left() - hs2, r.bottom() - hs2, hs, hs),
            self.HANDLE_LEFT: QRectF(r.left() - hs2, r.center().y() - hs2, hs, hs),
        }

    def get_handle_at(self, pos: QPointF) -> Optional[str]:
        for handle_name, rect in self.get_handles().items():
            if rect.contains(pos):
                return handle_name
        return None

    def get_cursor_for_handle(self, handle: Optional[str]) -> Qt.CursorShape:
        if handle in (self.HANDLE_TOP_LEFT, self.HANDLE_BOTTOM_RIGHT):
            return Qt.SizeFDiagCursor
        elif handle in (self.HANDLE_TOP_RIGHT, self.HANDLE_BOTTOM_LEFT):
            return Qt.SizeBDiagCursor
        elif handle in (self.HANDLE_TOP, self.HANDLE_BOTTOM):
            return Qt.SizeVerCursor
        elif handle in (self.HANDLE_LEFT, self.HANDLE_RIGHT):
            return Qt.SizeHorCursor
        return Qt.SizeAllCursor

    def hoverMoveEvent(self, event):
        handle = self.get_handle_at(event.pos())
        self.setCursor(self.get_cursor_for_handle(handle))
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self.get_handle_at(event.pos())
            if handle:
                self.active_handle = handle
                self.mouse_press_pos = event.pos()
                self.mouse_press_rect = self.rect()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.active_handle:
            delta = event.pos() - self.mouse_press_pos
            r = QRectF(self.mouse_press_rect)

            if self.active_handle == self.HANDLE_TOP_LEFT:
                r.setTopLeft(r.topLeft() + delta)
            elif self.active_handle == self.HANDLE_TOP:
                r.setTop(r.top() + delta.y())
            elif self.active_handle == self.HANDLE_TOP_RIGHT:
                r.setTopRight(r.topRight() + delta)
            elif self.active_handle == self.HANDLE_RIGHT:
                r.setRight(r.right() + delta.x())
            elif self.active_handle == self.HANDLE_BOTTOM_RIGHT:
                r.setBottomRight(r.bottomRight() + delta)
            elif self.active_handle == self.HANDLE_BOTTOM:
                r.setBottom(r.bottom() + delta.y())
            elif self.active_handle == self.HANDLE_BOTTOM_LEFT:
                r.setBottomLeft(r.bottomLeft() + delta)
            elif self.active_handle == self.HANDLE_LEFT:
                r.setLeft(r.left() + delta.x())

            r = r.normalized()
            if r.width() > 15 and r.height() > 15:
                self.setRect(r)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.active_handle:
            self.active_handle = None
            if self.scene() and self.scene().views():
                canvas_view = self.scene().views()[0]
                if hasattr(canvas_view, "sync_selections_from_canvas_items"):
                    canvas_view.sync_selections_from_canvas_items()
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if self.scene() and self.scene().views():
            canvas_view = self.scene().views()[0]
            if hasattr(canvas_view, "sync_selections_from_canvas_items"):
                canvas_view.sync_selections_from_canvas_items()

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget = None):
        super().paint(painter, option, widget)
        painter.setPen(QPen(QColor(0, 150, 255), 1))
        painter.setBrush(QBrush(QColor(255, 255, 255)))

        for rect in self.get_handles().values():
            painter.drawRect(rect)

    def get_selection_rect(self) -> SelectionRect:
        r = self.rect()
        pos = self.pos()
        x0 = r.x() + pos.x()
        scene_y0 = r.y() + pos.y()
        x1 = x0 + r.width()
        scene_y1 = scene_y0 + r.height()

        # Map vertical coordinates back to page-relative 72 DPI PDF point coordinates
        y0 = scene_y0 - self.page_y_offset
        y1 = scene_y1 - self.page_y_offset

        return SelectionRect(x0=min(x0, x1), y0=min(y0, y1), x1=max(x0, x1), y1=max(y0, y1))


class PDFCanvasView(QGraphicsView):
    """
    Professional PDF Canvas View featuring:
    - Mouse cursor focal-point zooming (25% to 500%).
    - Continuous Vertical Scrolling page layout with paper margins & page badges.
    - Glassmorphic floating control overlay (CanvasHUDWidget) & visual zoom toast.
    - HiDPI Device Pixel Ratio awareness & 150ms debounced vector rendering for crisp text.
    - Interactive 8-handle region selection and overlapping region merging across pages.
    """

    selection_changed = Signal()
    page_changed = Signal(int)
    mode_changed = Signal(AppMode)
    layout_mode_changed = Signal(ViewLayoutMode)
    zoom_changed = Signal(float)
    render_status_changed = Signal(str)

    PAGE_GAP = 24.0  # Gap between pages in vertical continuous layout (PDF points)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        # High-DPI & Quality Render Hints
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        # Anchors for mouse cursor focal point zooming
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)

        self.pdf_handler: Optional[PDFHandler] = None
        self.current_page_idx: int = 0
        self.zoom_factor: float = 1.0
        self.quality_multiplier: float = 1.0
        self.mode: AppMode = AppMode.READING
        self.layout_mode: ViewLayoutMode = ViewLayoutMode.CONTINUOUS

        # Vertical layout metadata: List of (y_top, y_bottom, page_width, page_height)
        self.page_offsets: List[Tuple[float, float, float, float]] = []
        self.page_pixmap_items: Dict[int, QGraphicsPixmapItem] = {}
        self.page_bg_items: Dict[int, QGraphicsRectItem] = {}

        # Zoom Debouncer (150 ms)
        self.zoom_debounce_timer = QTimer(self)
        self.zoom_debounce_timer.setSingleShot(True)
        self.zoom_debounce_timer.setInterval(150)
        self.zoom_debounce_timer.timeout.connect(self._trigger_background_render_all_visible)

        # Active Background Render Workers per page
        self.render_workers: Dict[int, PageRenderWorker] = {}

        # Interaction state
        self.is_drawing: bool = False
        self.draw_start_pt: QPointF = QPointF()
        self.current_draw_rect_item: Optional[QGraphicsRectItem] = None
        self.is_panning: bool = False
        self.pan_start_pos = None

        self.active_selections: List[PageSelection] = []
        self.selection_items: List[ResizableRectItem] = []

        # Floating HUD Overlay Widget
        self.hud_widget = CanvasHUDWidget(self)
        self.hud_widget.zoom_in_requested.connect(self.zoom_in)
        self.hud_widget.zoom_out_requested.connect(self.zoom_out)
        self.hud_widget.zoom_slider_changed.connect(lambda val: self.set_zoom(val / 100.0))
        self.hud_widget.fit_width_requested.connect(self.zoom_to_fit_width)
        self.hud_widget.fit_page_requested.connect(self.zoom_to_fit_page)
        self.hud_widget.layout_toggle_requested.connect(self.toggle_layout_mode)

        # Floating Zoom Toast
        self.zoom_toast = ZoomToastWidget(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Position floating HUD in bottom-right corner
        margin = 16
        hw = self.hud_widget.sizeHint().width()
        hh = self.hud_widget.sizeHint().height()
        self.hud_widget.setGeometry(self.width() - hw - margin, self.height() - hh - margin, hw, hh)
        self.hud_widget.raise_()

    def get_dpr(self) -> float:
        return max(1.0, self.devicePixelRatioF())

    def set_pdf_handler(self, handler: PDFHandler):
        self.pdf_handler = handler

    def set_mode(self, mode: AppMode):
        self.mode = mode
        if self.mode == AppMode.READING:
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.setCursor(Qt.ArrowCursor)
        else:
            self.setDragMode(QGraphicsView.NoDrag)
            self.setCursor(Qt.CrossCursor)
        self.mode_changed.emit(self.mode)

    def set_layout_mode(self, mode: ViewLayoutMode):
        if self.layout_mode == mode:
            return
        self.layout_mode = mode
        self.hud_widget.set_layout_mode_text(self.layout_mode)
        self.rebuild_canvas_layout()
        self.layout_mode_changed.emit(self.layout_mode)

    def toggle_layout_mode(self):
        new_mode = ViewLayoutMode.SINGLE_PAGE if self.layout_mode == ViewLayoutMode.CONTINUOUS else ViewLayoutMode.CONTINUOUS
        self.set_layout_mode(new_mode)

    def rebuild_canvas_layout(self):
        """Rebuilds scene graph according to layout_mode (CONTINUOUS vs SINGLE_PAGE)."""
        if not self.pdf_handler or self.pdf_handler.page_count == 0:
            return

        # Cancel any active render workers
        for w in self.render_workers.values():
            if w.isRunning():
                w.terminate()
        self.render_workers.clear()

        self.scene.clear()
        self.selection_items.clear()
        self.page_offsets.clear()
        self.page_pixmap_items.clear()
        self.page_bg_items.clear()

        total_pages = self.pdf_handler.page_count

        if self.layout_mode == ViewLayoutMode.SINGLE_PAGE:
            w, h = self.pdf_handler.get_page_size(self.current_page_idx)
            self.page_offsets.append((0.0, h, w, h))

            # Paper background rect
            bg_rect = self.scene.addRect(0, 0, w, h, QPen(QColor("#27272A"), 1), QBrush(QColor("#FFFFFF")))
            bg_rect.setZValue(0)
            self.page_bg_items[self.current_page_idx] = bg_rect

            # Placeholder pixmap item
            pix_item = QGraphicsPixmapItem()
            pix_item.setPos(0, 0)
            pix_item.setZValue(1)
            self.scene.addItem(pix_item)
            self.page_pixmap_items[self.current_page_idx] = pix_item

            self.scene.setSceneRect(-20, -20, w + 40, h + 40)
        else:
            # CONTINUOUS mode: Stack pages vertically along Y axis
            y_curr = 0.0
            max_w = 0.0

            for i in range(total_pages):
                pw, ph = self.pdf_handler.get_page_size(i)
                max_w = max(max_w, pw)
                y_top = y_curr
                y_bottom = y_curr + ph
                self.page_offsets.append((y_top, y_bottom, pw, ph))

                # Paper background rect
                bg_rect = self.scene.addRect(0, y_top, pw, ph, QPen(QColor("#27272A"), 1), QBrush(QColor("#FFFFFF")))
                bg_rect.setZValue(0)
                self.page_bg_items[i] = bg_rect

                # Page label badge above top-left corner
                label_item = QGraphicsSimpleTextItem(f"Page {i + 1}", bg_rect)
                label_item.setPos(0, y_top - 18)
                label_item.setBrush(QBrush(QColor("#A1A1AA")))
                label_font = QFont("Segoe UI", 9, QFont.Bold)
                label_item.setFont(label_font)

                # Pixmap item
                pix_item = QGraphicsPixmapItem()
                pix_item.setPos(0, y_top)
                pix_item.setZValue(1)
                self.scene.addItem(pix_item)
                self.page_pixmap_items[i] = pix_item

                y_curr += ph + self.PAGE_GAP

            total_h = max(0, y_curr - self.PAGE_GAP)
            self.scene.setSceneRect(-30, -30, max_w + 60, total_h + 60)

        self.redraw_active_selection_items()
        self._trigger_background_render_all_visible()

    def set_page_image_initial(self, pil_img: Image.Image, page_idx: int, effective_scale: float):
        self.current_page_idx = page_idx
        self.rebuild_canvas_layout()

    def scrollContentsBy(self, dx: int, dy: int):
        super().scrollContentsBy(dx, dy)
        if not self.pdf_handler or self.pdf_handler.page_count == 0:
            return

        if self.layout_mode == ViewLayoutMode.CONTINUOUS and self.page_offsets:
            # Determine which page is currently centered in viewport
            vp_rect = self.mapToScene(self.viewport().rect()).boundingRect()
            center_y = vp_rect.center().y()

            visible_page_idx = self.current_page_idx
            for idx, (y_top, y_bottom, _, _) in enumerate(self.page_offsets):
                if y_top <= center_y <= y_bottom:
                    visible_page_idx = idx
                    break

            if visible_page_idx != self.current_page_idx:
                self.current_page_idx = visible_page_idx
                self.page_changed.emit(self.current_page_idx)

            self.zoom_debounce_timer.start()

    def jump_to_page(self, page_idx: int):
        """Scrolls or navigates to specified page_idx."""
        if not self.pdf_handler or not (0 <= page_idx < self.pdf_handler.page_count):
            return

        self.current_page_idx = page_idx
        if self.layout_mode == ViewLayoutMode.CONTINUOUS and page_idx < len(self.page_offsets):
            y_top = self.page_offsets[page_idx][0]
            pw = self.page_offsets[page_idx][2]
            self.centerOn(pw / 2.0, y_top + 150)
            self.page_changed.emit(self.current_page_idx)
            self._trigger_background_render_all_visible()
        else:
            self.rebuild_canvas_layout()
            self.page_changed.emit(self.current_page_idx)

    # --- Zoom Controls ---
    def zoom_in(self):
        self.set_zoom(self.zoom_factor * 1.15)

    def zoom_out(self):
        self.set_zoom(self.zoom_factor / 1.15)

    def set_zoom(self, zoom: float):
        zoom = max(0.25, min(5.0, zoom))
        if abs(self.zoom_factor - zoom) < 0.001:
            return

        scale_change = zoom / self.zoom_factor
        self.zoom_factor = zoom
        self.scale(scale_change, scale_change)

        self.hud_widget.set_zoom_value(int(round(self.zoom_factor * 100)))
        self.zoom_toast.show_toast(f"{int(round(self.zoom_factor * 100))}%")
        self.zoom_changed.emit(self.zoom_factor)
        self.zoom_debounce_timer.start()

    def reset_zoom(self):
        self.set_zoom(1.0)

    def zoom_to_fit_width(self):
        if not self.pdf_handler or self.pdf_handler.page_count == 0:
            return
        vw = self.viewport().width()
        fit_zoom = self.pdf_handler.calculate_fit_width_zoom(vw, self.current_page_idx)
        self.set_zoom(fit_zoom)

    def zoom_to_fit_page(self):
        if not self.pdf_handler or self.pdf_handler.page_count == 0:
            return
        vw = self.viewport().width()
        vh = self.viewport().height()
        fit_zoom = self.pdf_handler.calculate_fit_page_zoom(vw, vh, self.current_page_idx)
        self.set_zoom(fit_zoom)

    def set_reading_quality_multiplier(self, mult: float):
        self.quality_multiplier = mult
        self._trigger_background_render_all_visible()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            angle = event.angleDelta().y()
            if angle > 0:
                self.set_zoom(self.zoom_factor * 1.12)
            else:
                self.set_zoom(self.zoom_factor / 1.12)
            event.accept()
        else:
            super().wheelEvent(event)

    # --- Render Worker Queue ---
    def _trigger_background_render_all_visible(self):
        if not self.pdf_handler or self.pdf_handler.page_count == 0:
            return

        vp_rect = self.mapToScene(self.viewport().rect()).boundingRect()
        dpr = self.get_dpr()

        visible_pages: List[int] = []
        if self.layout_mode == ViewLayoutMode.SINGLE_PAGE:
            visible_pages = [self.current_page_idx]
        else:
            for idx, (y_top, y_bottom, _, _) in enumerate(self.page_offsets):
                if (y_top <= vp_rect.bottom() and y_bottom >= vp_rect.top()):
                    visible_pages.append(idx)

            # Add +/- 1 page buffer for smooth scrolling
            min_v = min(visible_pages) if visible_pages else self.current_page_idx
            max_v = max(visible_pages) if visible_pages else self.current_page_idx
            if min_v > 0:
                visible_pages.insert(0, min_v - 1)
            if max_v < self.pdf_handler.page_count - 1:
                visible_pages.append(max_v + 1)

        self.render_status_changed.emit("Rendering Chrome-quality PDF vector pages...")

        for p_idx in visible_pages:
            if p_idx in self.render_workers and self.render_workers[p_idx].isRunning():
                continue

            worker = PageRenderWorker(
                pdf_handler=self.pdf_handler,
                page_index=p_idx,
                zoom_factor=self.zoom_factor,
                dpr=dpr,
                quality_multiplier=self.quality_multiplier,
            )
            worker.render_completed.connect(self._on_page_render_completed)
            self.render_workers[p_idx] = worker
            worker.start()

    def _on_page_render_completed(
        self, page_index: int, target_zoom: float, pil_img: Image.Image, effective_scale: float
    ):
        if page_index not in self.page_pixmap_items:
            return

        dpr = self.get_dpr()
        pixmap = pil_to_qpixmap(pil_img, dpr=dpr)
        item = self.page_pixmap_items[page_index]
        item.setPixmap(pixmap)

        item_scale = 1.0 / (effective_scale / dpr) if effective_scale > 0 else 1.0
        item.setScale(item_scale)

        self.render_status_changed.emit(
            f"Rendered Page {page_index + 1} ({int(72 * (effective_scale / dpr))} DPI @ {dpr:.1f}x DPR)."
        )

    # --- Selections & Rectangles ---
    def sync_selections_from_canvas_items(self):
        """Re-reads selection rectangles from modified canvas item geometry."""
        updated_selections: List[PageSelection] = []
        for item in self.selection_items:
            sel_rect = item.get_selection_rect()
            updated_selections.append(PageSelection(page_index=item.page_index, rect=sel_rect))

        self.active_selections = merge_overlapping_selections(updated_selections)
        self.redraw_active_selection_items()
        self.selection_changed.emit()

    def redraw_active_selection_items(self):
        """Redraws active selection items anchored at exact page vertical offsets."""
        for item in self.selection_items:
            self.scene.removeItem(item)
        self.selection_items.clear()

        for sel in self.active_selections:
            p_idx = sel.page_index
            page_y_top = self.page_offsets[p_idx][0] if p_idx < len(self.page_offsets) else 0.0

            r = sel.rect
            rect_item = ResizableRectItem(
                QRectF(r.x0, r.y0 + page_y_top, r.width, r.height),
                page_index=p_idx,
                page_y_offset=page_y_top,
            )
            self.scene.addItem(rect_item)
            self.selection_items.append(rect_item)

    def _get_page_index_at_scene_y(self, scene_y: float) -> int:
        """Determines which page index contains scene_y."""
        if not self.page_offsets:
            return self.current_page_idx
        for idx, (y_top, y_bottom, _, _) in enumerate(self.page_offsets):
            if y_top <= scene_y <= y_bottom + self.PAGE_GAP:
                return idx
        return max(0, min(self.pdf_handler.page_count - 1, self.current_page_idx))

    # --- Mouse Events ---
    def mousePressEvent(self, event):
        if self.mode == AppMode.READING:
            if event.button() == Qt.MiddleButton:
                self.is_panning = True
                self.pan_start_pos = event.pos()
                self.setCursor(Qt.ClosedHandCursor)
                event.accept()
                return
            super().mousePressEvent(event)
            return

        if event.button() == Qt.MiddleButton or (
            event.button() == Qt.LeftButton and (event.modifiers() & Qt.AltModifier)
        ):
            self.is_panning = True
            self.pan_start_pos = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.LeftButton:
            scene_pos = self.mapToScene(event.pos())
            item = self.scene.itemAt(scene_pos, self.transform())
            if isinstance(item, ResizableRectItem):
                super().mousePressEvent(event)
                return

            self.is_drawing = True
            self.draw_start_pt = scene_pos
            rect_item = QGraphicsRectItem(QRectF(scene_pos, scene_pos))
            rect_item.setPen(QPen(QColor(0, 150, 255, 240), 2, Qt.DashLine))
            rect_item.setBrush(QBrush(QColor(0, 150, 255, 40)))
            rect_item.setZValue(10)
            self.scene.addItem(rect_item)
            self.current_draw_rect_item = rect_item
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.is_panning and self.pan_start_pos:
            delta = event.pos() - self.pan_start_pos
            self.pan_start_pos = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return

        if self.is_drawing and self.current_draw_rect_item:
            current_pt = self.mapToScene(event.pos())
            rect = QRectF(self.draw_start_pt, current_pt).normalized()
            self.current_draw_rect_item.setRect(rect)
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_panning:
            self.is_panning = False
            self.setCursor(Qt.CrossCursor if self.mode == AppMode.CLIPPING else Qt.ArrowCursor)
            event.accept()
            return

        if self.is_drawing and self.current_draw_rect_item:
            self.is_drawing = False
            r = self.current_draw_rect_item.rect().normalized()
            self.scene.removeItem(self.current_draw_rect_item)
            self.current_draw_rect_item = None

            if r.width() > 15 and r.height() > 15:
                p_idx = self._get_page_index_at_scene_y(r.y())
                page_y_top = self.page_offsets[p_idx][0] if p_idx < len(self.page_offsets) else 0.0

                sel_rect = SelectionRect(
                    x0=r.x(),
                    y0=r.y() - page_y_top,
                    x1=r.x() + r.width(),
                    y1=r.y() + r.height() - page_y_top,
                )
                page_sel = PageSelection(page_index=p_idx, rect=sel_rect)
                self.active_selections.append(page_sel)

                self.active_selections = merge_overlapping_selections(self.active_selections)
                self.redraw_active_selection_items()
                self.selection_changed.emit()

            event.accept()
            return

        super().mouseReleaseEvent(event)

    def remove_last_selection(self):
        if self.active_selections:
            self.active_selections.pop()
            self.redraw_active_selection_items()
            self.selection_changed.emit()

    def clear_all_selections(self):
        self.active_selections.clear()
        for item in self.selection_items:
            self.scene.removeItem(item)
        self.selection_items.clear()
        self.selection_changed.emit()
