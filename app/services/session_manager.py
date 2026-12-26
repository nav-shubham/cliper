import json
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
from app.utils.logger import logger

SESSION_STORAGE_PATH = Path.home() / ".cliper" / "session.json"


@dataclass
class SessionState:
    pdf_path: Optional[str] = None
    current_page: int = 0
    zoom_factor: float = 1.0
    mode: str = "READING"
    workspace: str = "RESEARCH"
    reading_quality: str = "auto"
    sidebar_tab: int = 0
    splitter_sizes: list[int] = field(default_factory=lambda: [940, 440])

    def to_dict(self) -> dict:
        return {
            "pdf_path": self.pdf_path,
            "current_page": self.current_page,
            "zoom_factor": self.zoom_factor,
            "mode": self.mode,
            "workspace": self.workspace,
            "reading_quality": self.reading_quality,
            "sidebar_tab": self.sidebar_tab,
            "splitter_sizes": self.splitter_sizes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SessionState":
        return cls(
            pdf_path=data.get("pdf_path"),
            current_page=data.get("current_page", 0),
            zoom_factor=data.get("zoom_factor", 1.0),
            mode=data.get("mode", "READING"),
            workspace=data.get("workspace", "RESEARCH"),
            reading_quality=data.get("reading_quality", "auto"),
            sidebar_tab=data.get("sidebar_tab", 0),
            splitter_sizes=data.get("splitter_sizes", [940, 440]),
        )


class SessionManager:
    """Manages automatic session persistence and recovery across application restarts."""

    def __init__(self, storage_path: Path = SESSION_STORAGE_PATH):
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.state = SessionState()
        self.load_session()

    def save_session(self, state: Optional[SessionState] = None):
        """Persists current session state snapshot to disk."""
        if state:
            self.state = state
        try:
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(self.state.to_dict(), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save session state: {e}")

    def load_session(self) -> SessionState:
        """Restores session state snapshot from disk."""
        if not self.storage_path.exists():
            return self.state
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.state = SessionState.from_dict(data)
            logger.info(f"Restored session state (PDF: {self.state.pdf_path}, Page: {self.state.current_page + 1})")
        except Exception as e:
            logger.error(f"Failed to load session state: {e}")
            self.state = SessionState()
        return self.state
