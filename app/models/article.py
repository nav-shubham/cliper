import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Dict
import json


@dataclass
class SelectionRect:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return abs(self.x1 - self.x0)

    @property
    def height(self) -> float:
        return abs(self.y1 - self.y0)

    def to_dict(self) -> dict:
        return {"x0": self.x0, "y0": self.y0, "x1": self.x1, "y1": self.y1}

    @classmethod
    def from_dict(cls, data: dict) -> "SelectionRect":
        return cls(x0=data["x0"], y0=data["y0"], x1=data["x1"], y1=data["y1"])


@dataclass
class PageSelection:
    page_index: int
    rect: SelectionRect

    def to_dict(self) -> dict:
        return {"page_index": self.page_index, "rect": self.rect.to_dict()}

    @classmethod
    def from_dict(cls, data: dict) -> "PageSelection":
        return cls(
            page_index=data["page_index"],
            rect=SelectionRect.from_dict(data["rect"]),
        )


def merge_overlapping_selections(selections: List[PageSelection], margin_padding: float = 5.0) -> List[PageSelection]:
    """
    Merges overlapping or touching selection rectangles on the same page
    into single continuous bounding boxes to prevent duplicate text or separate cropped photos.
    """
    if not selections:
        return []

    # Group selections by page_index
    page_map: Dict[int, List[SelectionRect]] = {}
    for sel in selections:
        page_map.setdefault(sel.page_index, []).append(sel.rect)

    merged_results: List[PageSelection] = []

    for page_idx in sorted(page_map.keys()):
        rects = page_map[page_idx]
        changed = True
        while changed:
            changed = False
            new_rects = []
            skip_indices = set()

            for i in range(len(rects)):
                if i in skip_indices:
                    continue
                current = rects[i]
                for j in range(i + 1, len(rects)):
                    if j in skip_indices:
                        continue
                    other = rects[j]

                    # Check if current and other overlap or touch within margin_padding
                    overlaps = not (
                        current.x1 + margin_padding < other.x0 or
                        current.x0 - margin_padding > other.x1 or
                        current.y1 + margin_padding < other.y0 or
                        current.y0 - margin_padding > other.y1
                    )

                    if overlaps:
                        # Merge into single continuous bounding box
                        current = SelectionRect(
                            x0=min(current.x0, other.x0),
                            y0=min(current.y0, other.y0),
                            x1=max(current.x1, other.x1),
                            y1=max(current.y1, other.y1),
                        )
                        skip_indices.add(j)
                        changed = True

                new_rects.append(current)
            rects = new_rects

        # Sort by vertical top position
        rects.sort(key=lambda r: r.y0)
        for r in rects:
            merged_results.append(PageSelection(page_index=page_idx, rect=r))

    return merged_results


@dataclass
class BasketItem:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    title: str = "Untitled Clip"
    selections: List[PageSelection] = field(default_factory=list)
    newspaper: str = "Newspaper"
    date: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    tags: List[str] = field(default_factory=list)
    notes: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    dpi: int = 300
    thumbnail_b64: Optional[str] = None

    def __post_init__(self):
        # Automatically merge overlapping selections on item initialization
        self.selections = merge_overlapping_selections(self.selections)

    @property
    def page_numbers_str(self) -> str:
        pages = sorted(list(set(s.page_index + 1 for s in self.selections)))
        if not pages:
            return "N/A"
        if len(pages) == 1:
            return f"Page {pages[0]}"
        return f"Pages {pages[0]}-{pages[-1]}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "selections": [s.to_dict() for s in self.selections],
            "newspaper": self.newspaper,
            "date": self.date,
            "tags": self.tags,
            "notes": self.notes,
            "timestamp": self.timestamp,
            "dpi": self.dpi,
            "thumbnail_b64": self.thumbnail_b64,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BasketItem":
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            title=data.get("title", "Untitled Clip"),
            selections=[PageSelection.from_dict(s) for s in data.get("selections", [])],
            newspaper=data.get("newspaper", "Newspaper"),
            date=data.get("date", datetime.now().strftime("%Y-%m-%d")),
            tags=data.get("tags", []),
            notes=data.get("notes", ""),
            timestamp=data.get("timestamp", datetime.now().strftime("%H:%M:%S")),
            dpi=data.get("dpi", 300),
            thumbnail_b64=data.get("thumbnail_b64"),
        )


@dataclass
class Article:
    id: Optional[int] = None
    title: str = "Untitled Article"
    date: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    newspaper: str = "Unknown Newspaper"
    page_numbers: List[int] = field(default_factory=list)
    filename: str = ""
    folder_path: str = ""
    tags: List[str] = field(default_factory=list)
    notes: str = ""
    ocr_text: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def tags_str(self) -> str:
        return ", ".join(self.tags)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "date": self.date,
            "newspaper": self.newspaper,
            "page_numbers": json.dumps(self.page_numbers),
            "filename": self.filename,
            "folder_path": self.folder_path,
            "tags": json.dumps(self.tags),
            "notes": self.notes,
            "ocr_text": self.ocr_text,
            "created_at": self.created_at,
        }
