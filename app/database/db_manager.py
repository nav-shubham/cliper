import sqlite3
import json
from pathlib import Path
from typing import List, Optional
from app.models.article import Article
from app.config import DEFAULT_TAGS
from app.utils.logger import logger


class DatabaseManager:
    """Manages SQLite database storage for articles, tags, and search index."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initializes database schema and FTS virtual table if available."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Articles Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS articles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    date TEXT NOT NULL,
                    newspaper TEXT,
                    page_numbers TEXT,
                    filename TEXT NOT NULL,
                    folder_path TEXT NOT NULL,
                    tags TEXT,
                    notes TEXT,
                    ocr_text TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            # Tags Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tags (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL
                )
            """)

            # Insert default tags if empty
            cursor.execute("SELECT COUNT(*) FROM tags")
            if cursor.fetchone()[0] == 0:
                for tag in DEFAULT_TAGS:
                    cursor.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag,))

            # FTS5 Virtual Table for Instant Search
            try:
                cursor.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
                        title,
                        ocr_text,
                        notes,
                        tags,
                        content='articles',
                        content_rowid='id'
                    )
                """)

                # Triggers to keep FTS index synced with articles table
                cursor.execute("""
                    CREATE TRIGGER IF NOT EXISTS articles_ai AFTER INSERT ON articles BEGIN
                        INSERT INTO articles_fts(rowid, title, ocr_text, notes, tags)
                        VALUES (new.id, new.title, new.ocr_text, new.notes, new.tags);
                    END;
                """)
                cursor.execute("""
                    CREATE TRIGGER IF NOT EXISTS articles_ad AFTER DELETE ON articles BEGIN
                        INSERT INTO articles_fts(articles_fts, rowid, title, ocr_text, notes, tags)
                        VALUES('delete', old.id, old.title, old.ocr_text, old.notes, old.tags);
                    END;
                """)
                cursor.execute("""
                    CREATE TRIGGER IF NOT EXISTS articles_au AFTER UPDATE ON articles BEGIN
                        INSERT INTO articles_fts(articles_fts, rowid, title, ocr_text, notes, tags)
                        VALUES('delete', old.id, old.title, old.ocr_text, old.notes, old.tags);
                        INSERT INTO articles_fts(rowid, title, ocr_text, notes, tags)
                        VALUES (new.id, new.title, new.ocr_text, new.notes, new.tags);
                    END;
                """)
            except Exception as e:
                logger.warning(f"FTS5 setup skipped/not available, falling back to LIKE: {e}")

            conn.commit()

    def add_article(self, article: Article) -> int:
        """Inserts a new article into the database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO articles (
                    title, date, newspaper, page_numbers, filename,
                    folder_path, tags, notes, ocr_text, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    article.title,
                    article.date,
                    article.newspaper,
                    json.dumps(article.page_numbers),
                    article.filename,
                    article.folder_path,
                    json.dumps(article.tags),
                    article.notes,
                    article.ocr_text,
                    article.created_at,
                ),
            )
            article_id = cursor.lastrowid
            conn.commit()
            logger.info(f"Article saved to DB with ID: {article_id}")
            return article_id

    def update_article(self, article: Article):
        """Updates an existing article in the database."""
        if not article.id:
            raise ValueError("Article ID is required for update.")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE articles SET
                    title = ?, date = ?, newspaper = ?, page_numbers = ?,
                    filename = ?, folder_path = ?, tags = ?, notes = ?, ocr_text = ?
                WHERE id = ?
            """,
                (
                    article.title,
                    article.date,
                    article.newspaper,
                    json.dumps(article.page_numbers),
                    article.filename,
                    article.folder_path,
                    json.dumps(article.tags),
                    article.notes,
                    article.ocr_text,
                    article.id,
                ),
            )
            conn.commit()

    def delete_article(self, article_id: int):
        """Deletes an article by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM articles WHERE id = ?", (article_id,))
            conn.commit()

    def get_article(self, article_id: int) -> Optional[Article]:
        """Retrieves an article by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM articles WHERE id = ?", (article_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_article(row)
        return None

    def get_all_articles(self) -> List[Article]:
        """Returns all articles sorted by date descending."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM articles ORDER BY id DESC")
            rows = cursor.fetchall()
            return [self._row_to_article(r) for r in rows]

    def search_articles(self, query: str = "", tag_filter: Optional[str] = None) -> List[Article]:
        """Performs full-text or fallback search across title, OCR text, notes, and tags."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            query_clean = query.strip()
            
            # Check FTS availability
            fts_available = True
            try:
                cursor.execute("SELECT rowid FROM articles_fts LIMIT 1")
            except Exception:
                fts_available = False

            if query_clean and fts_available:
                # FTS Search
                safe_query = f'"{query_clean}"*'
                cursor.execute(
                    """
                    SELECT a.* FROM articles a
                    JOIN articles_fts fts ON a.id = fts.rowid
                    WHERE articles_fts MATCH ?
                    ORDER BY a.id DESC
                """,
                    (safe_query,),
                )
                rows = cursor.fetchall()
            elif query_clean:
                # Fallback LIKE search
                like_pattern = f"%{query_clean}%"
                cursor.execute(
                    """
                    SELECT * FROM articles
                    WHERE title LIKE ? OR ocr_text LIKE ? OR notes LIKE ? OR tags LIKE ?
                    ORDER BY id DESC
                """,
                    (like_pattern, like_pattern, like_pattern, like_pattern),
                )
                rows = cursor.fetchall()
            else:
                cursor.execute("SELECT * FROM articles ORDER BY id DESC")
                rows = cursor.fetchall()

            articles = [self._row_to_article(r) for r in rows]

            if tag_filter and tag_filter.lower() != "all":
                articles = [a for a in articles if tag_filter in a.tags]

            return articles

    def get_tags(self) -> List[str]:
        """Gets all available tag names."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM tags ORDER BY name ASC")
            rows = cursor.fetchall()
            return [r["name"] for r in rows]

    def add_tag(self, tag_name: str):
        """Adds a new tag if not exists."""
        clean_tag = tag_name.strip()
        if not clean_tag:
            return
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (clean_tag,))
            conn.commit()

    def _row_to_article(self, row: sqlite3.Row) -> Article:
        return Article(
            id=row["id"],
            title=row["title"],
            date=row["date"],
            newspaper=row["newspaper"] or "",
            page_numbers=json.loads(row["page_numbers"]) if row["page_numbers"] else [],
            filename=row["filename"],
            folder_path=row["folder_path"],
            tags=json.loads(row["tags"]) if row["tags"] else [],
            notes=row["notes"] or "",
            ocr_text=row["ocr_text"] or "",
            created_at=row["created_at"],
        )
