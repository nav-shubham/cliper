import os
import re
import sys
import urllib.request
import http.cookiejar
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Tuple, Optional, Callable


class EnglishNewspapersParser(HTMLParser):
    """Parses the main index page to get available English newspapers."""
    def __init__(self):
        super().__init__()
        self.papers: List[Tuple[str, str]] = []  # (name, page_url)
        self.in_td = False
        self.in_text_container = False
        self.current_name = ""
        self.current_url = None

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        if tag == 'td':
            self.in_td = True
            self.current_name = ""
            self.current_url = None
        elif self.in_td and tag == 'div' and 'wptb-text-container' in attrs_dict.get('class', ''):
            self.in_text_container = True
        elif self.in_td and tag == 'a':
            self.current_url = attrs_dict.get('href', '')

    def handle_endtag(self, tag):
        if tag == 'td':
            self.in_td = False
            name = self.current_name.strip()
            name = re.sub(r'\s+', ' ', name).strip()
            name = name.replace('\xa0', '').strip()
            if name and self.current_url:
                self.papers.append((name, self.current_url))
            self.current_name = ""
            self.current_url = None
        elif tag == 'div':
            self.in_text_container = False

    def handle_data(self, data):
        if self.in_td and self.in_text_container:
            self.current_name += data


class PaperEditionsParser(HTMLParser):
    """Parses an individual paper page for edition dates and Google Drive links."""
    def __init__(self):
        super().__init__()
        self.links: List[Tuple[str, str, str]] = []  # (date_str, drive_url, file_id)
        self.current_date = None
        self.date_pattern = re.compile(r'(\d{1,2}\s+[A-Za-z]{3}\s+\d{4})')
        self.drive_pattern = re.compile(r'(?:drive|docs)\.google\.com/(?:file/d/|open\?id=)([A-Za-z0-9_-]+)')

    def handle_starttag(self, tag, attrs):
        if tag == 'a' and self.current_date:
            attrs_dict = dict(attrs)
            href = attrs_dict.get('href', '')
            drive_match = self.drive_pattern.search(href)
            if drive_match:
                file_id = drive_match.group(1)
                if not any(x[0] == self.current_date for x in self.links):
                    self.links.append((self.current_date, href, file_id))
                self.current_date = None

    def handle_data(self, data):
        data_clean = data.strip()
        match = self.date_pattern.search(data_clean)
        if match:
            self.current_date = match.group(1)


class EnglishDownloaderService:
    INDEX_URL = "https://dailyepaper.in/english-newspapers/"
    HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }

    @classmethod
    def fetch_available_papers(cls) -> List[Tuple[str, str]]:
        """Fetches list of available English newspapers from website."""
        req = urllib.request.Request(cls.INDEX_URL, headers=cls.HEADERS)
        with urllib.request.urlopen(req, timeout=15) as response:
            html = response.read().decode('utf-8', errors='ignore')
        parser = EnglishNewspapersParser()
        parser.feed(html)
        return parser.papers

    @classmethod
    def fetch_paper_editions(cls, paper_url: str) -> List[Tuple[str, str, str]]:
        """Fetches available date editions for a given newspaper URL."""
        req = urllib.request.Request(paper_url, headers=cls.HEADERS)
        with urllib.request.urlopen(req, timeout=15) as response:
            html = response.read().decode('utf-8', errors='ignore')
        parser = PaperEditionsParser()
        parser.feed(html)
        return parser.links

    @classmethod
    def download_file_from_gdrive(
        cls,
        file_id: str,
        dest_path: Path,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> bool:
        """Downloads PDF file from Google Drive with optional progress callback (downloaded_bytes, total_bytes)."""
        cj = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        opener.addheaders = [('User-Agent', cls.HEADERS['User-Agent'])]

        url = f"https://drive.google.com/uc?export=download&id={file_id}"
        dest_path = Path(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            response = opener.open(url)
            content_type = response.info().get_content_type()

            if 'text/html' in content_type:
                content = response.read()
                html_text = content.decode('utf-8', errors='ignore')

                confirm_match = re.search(r'confirm=([A-Za-z0-9_]+)', html_text)
                if not confirm_match:
                    confirm_match = re.search(r'"downloadUrl"\s*:\s*"[^"]*confirm=([A-Za-z0-9_]+)', html_text)

                if confirm_match:
                    confirm_code = confirm_match.group(1)
                    download_url = f"https://drive.google.com/uc?export=download&confirm={confirm_code}&id={file_id}"
                    response = opener.open(download_url)
                else:
                    if "Quota exceeded" in html_text or "too many users have viewed" in html_text:
                        raise Exception("Google Drive download quota exceeded for this file.")
                    raise Exception("Google Drive returned warning page instead of PDF.")

            total_size = response.info().get('Content-Length')
            total_size_int = int(total_size) if total_size else 0

            block_size = 1024 * 64
            downloaded = 0

            with open(dest_path, 'wb') as f:
                while True:
                    buffer = response.read(block_size)
                    if not buffer:
                        break
                    downloaded += len(buffer)
                    f.write(buffer)
                    if progress_callback:
                        progress_callback(downloaded, total_size_int)

            if dest_path.exists() and dest_path.stat().st_size > 0:
                with open(dest_path, 'rb') as f:
                    header = f.read(4)
                    if header != b'%PDF':
                        dest_path.unlink(missing_ok=True)
                        raise Exception("Downloaded file is not a valid PDF document.")
                return True
            else:
                raise Exception("Empty file downloaded.")

        except Exception as e:
            if dest_path.exists():
                try:
                    dest_path.unlink(missing_ok=True)
                except Exception:
                    pass
            raise e
