import json
from pathlib import Path
from typing import List, Optional
from PIL import Image
import io
import base64

from app.config import BASKET_STORAGE_PATH
from app.models.article import BasketItem, PageSelection
from app.utils.logger import logger


class BasketManager:
    """Manages temporary collection of article clips with disk persistence."""

    def __init__(self, storage_path: Path = BASKET_STORAGE_PATH):
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.items: List[BasketItem] = []
        self.load_basket()

    def add_item(self, item: BasketItem):
        """Adds a clip to basket and saves state to disk."""
        self.items.append(item)
        self.save_basket()
        logger.info(f"Added item '{item.title}' ({item.page_numbers_str}) to Clip Basket.")

    def remove_item(self, item_id: str) -> bool:
        """Removes a clip by ID."""
        initial_len = len(self.items)
        self.items = [it for it in self.items if it.id != item_id]
        if len(self.items) < initial_len:
            self.save_basket()
            return True
        return False

    def reorder_items(self, item_ids: List[str]):
        """Reorders items based on list of item IDs."""
        id_to_item = {it.id: it for it in self.items}
        reordered = []
        for i_id in item_ids:
            if i_id in id_to_item:
                reordered.append(id_to_item[i_id])
        # Append any missing ones
        for it in self.items:
            if it not in reordered:
                reordered.append(it)
        self.items = reordered
        self.save_basket()

    def duplicate_item(self, item_id: str) -> Optional[BasketItem]:
        """Duplicates an item in the basket."""
        for it in self.items:
            if it.id == item_id:
                dupe = BasketItem.from_dict(it.to_dict())
                dupe.id = str(uuid.uuid4()) if 'uuid' in globals() else f"{it.id}_copy"
                dupe.title = f"{it.title} (Copy)"
                self.items.append(dupe)
                self.save_basket()
                return dupe
        return None

    def merge_items(self, item_ids: List[str], merged_title: str) -> Optional[BasketItem]:
        """Merges multiple clips into a single multi-selection clip."""
        to_merge = [it for it in self.items if it.id in item_ids]
        if not to_merge:
            return None

        combined_selections: List[PageSelection] = []
        combined_tags = set()
        for it in to_merge:
            combined_selections.extend(it.selections)
            combined_tags.update(it.tags)

        # Sort selections by page index
        combined_selections.sort(key=lambda s: s.page_index)

        merged_item = BasketItem(
            title=merged_title,
            selections=combined_selections,
            newspaper=to_merge[0].newspaper,
            date=to_merge[0].date,
            tags=list(combined_tags),
            notes="Merged from multiple clips.",
            dpi=to_merge[0].dpi,
        )

        # Remove original merged items and append new one
        self.items = [it for it in self.items if it.id not in item_ids]
        self.items.append(merged_item)
        self.save_basket()
        return merged_item

    def split_item(self, item_id: str) -> List[BasketItem]:
        """Splits a multi-page clip into separate single-selection clips."""
        target = next((it for it in self.items if it.id == item_id), None)
        if not target or len(target.selections) <= 1:
            return []

        split_results = []
        for idx, sel in enumerate(target.selections, 1):
            clip = BasketItem(
                title=f"{target.title} (Part {idx})",
                selections=[sel],
                newspaper=target.newspaper,
                date=target.date,
                tags=list(target.tags),
                notes=target.notes,
                dpi=target.dpi,
            )
            split_results.append(clip)

        self.remove_item(item_id)
        self.items.extend(split_results)
        self.save_basket()
        return split_results

    def clear_basket(self):
        """Clears all basket items."""
        self.items.clear()
        self.save_basket()

    def save_basket(self):
        """Persists clip basket to disk JSON file."""
        try:
            data = [it.to_dict() for it in self.items]
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save clip basket to disk: {e}")

    def load_basket(self):
        """Restores clip basket from disk JSON file."""
        if not self.storage_path.exists():
            return
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.items = [BasketItem.from_dict(d) for d in data]
            logger.info(f"Restored {len(self.items)} items from Clip Basket storage.")
        except Exception as e:
            logger.error(f"Failed to load clip basket from disk: {e}")
            self.items = []


def pil_to_b64(img: Image.Image) -> str:
    """Converts a small PIL thumbnail image to base64 PNG string."""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def b64_to_pil(b64_str: str) -> Optional[Image.Image]:
    """Converts base64 PNG string back to PIL Image."""
    if not b64_str:
        return None
    try:
        data = base64.b64decode(b64_str)
        return Image.open(io.BytesIO(data))
    except Exception:
        return None
