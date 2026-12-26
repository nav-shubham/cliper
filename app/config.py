from dataclasses import dataclass, field
from pathlib import Path
import json
from enum import Enum


class AppMode(Enum):
    READING = "READING"
    CLIPPING = "CLIPPING"


class QualityDPI(Enum):
    NORMAL = 150
    HIGH = 300
    ULTRA = 600


class ReadingQuality(Enum):
    AUTO = "auto"
    PERFORMANCE = "performance"
    BALANCED = "balanced"
    HIGH_QUALITY = "high_quality"

    @property
    def multiplier(self) -> float:
        if self == ReadingQuality.PERFORMANCE:
            return 0.8
        elif self == ReadingQuality.BALANCED:
            return 1.0
        elif self == ReadingQuality.HIGH_QUALITY:
            return 1.5
        return 1.0


DEFAULT_ARTICLES_DIR = Path.home() / "Pictures" / "Cliper_Articles"
DEFAULT_DB_PATH = Path.home() / ".cliper" / "articles.db"
BASKET_STORAGE_PATH = Path.home() / ".cliper" / "basket.json"
CONFIG_FILE_PATH = Path.home() / ".cliper" / "config.json"

DEFAULT_TAGS = [
    "Tax",
    "GST",
    "Audit",
    "Economy",
    "AI",
    "Editorial",
    "Misc",
]


@dataclass
class AppConfig:
    articles_dir: Path = DEFAULT_ARTICLES_DIR
    db_path: Path = DEFAULT_DB_PATH
    dpi: int = QualityDPI.HIGH.value
    reading_quality: str = ReadingQuality.AUTO.value
    export_format: str = "jpg"
    auto_crop: bool = True
    ai_optimize_images: bool = True  # AI reading prep (contrast boost, 2200px max dim, opt JPEG)
    dark_mode: bool = True
    ocr_language: str = "eng"
    recent_files: list[str] = field(default_factory=list)

    def save(self):
        CONFIG_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "articles_dir": str(self.articles_dir),
            "db_path": str(self.db_path),
            "dpi": self.dpi,
            "reading_quality": self.reading_quality,
            "export_format": self.export_format,
            "auto_crop": self.auto_crop,
            "ai_optimize_images": self.ai_optimize_images,
            "dark_mode": self.dark_mode,
            "ocr_language": self.ocr_language,
            "recent_files": self.recent_files[:10],
        }
        with open(CONFIG_FILE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    @classmethod
    def load(cls) -> "AppConfig":
        if not CONFIG_FILE_PATH.exists():
            config = cls()
            config.save()
            return config
        try:
            with open(CONFIG_FILE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            return cls(
                articles_dir=Path(data.get("articles_dir", DEFAULT_ARTICLES_DIR)),
                db_path=Path(data.get("db_path", DEFAULT_DB_PATH)),
                dpi=data.get("dpi", QualityDPI.HIGH.value),
                reading_quality=data.get("reading_quality", ReadingQuality.AUTO.value),
                export_format=data.get("export_format", "jpg"),
                auto_crop=data.get("auto_crop", True),
                ai_optimize_images=data.get("ai_optimize_images", True),
                dark_mode=data.get("dark_mode", True),
                ocr_language=data.get("ocr_language", "eng"),
                recent_files=data.get("recent_files", []),
            )
        except Exception:
            return cls()
