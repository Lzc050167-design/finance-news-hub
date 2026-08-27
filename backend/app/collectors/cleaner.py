import hashlib
import re
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse, urlunparse

from bs4 import BeautifulSoup

from app.collectors.base import NormalizedNewsItem


class NewsCleaner:
    """Collection of static helper methods for cleaning and normalizing
    news data before it is stored in the database."""

    @staticmethod
    def clean_html(text: str) -> str:
        """Remove HTML tags and decode HTML entities.

        Args:
            text: Raw HTML or text string.

        Returns:
            Plain text with all HTML stripped.
        """
        if not text:
            return ""
        soup = BeautifulSoup(text, "html.parser")
        return soup.get_text(separator=" ", strip=False)

    @staticmethod
    def clean_whitespace(text: str) -> str:
        """Strip leading/trailing whitespace and collapse internal runs.

        Args:
            text: Input text.

        Returns:
            Text with normalized whitespace.
        """
        if not text:
            return ""
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def normalize_title(title: str) -> str:
        """Normalize a news title: strip, collapse whitespace, title-case.

        Args:
            title: Raw title string.

        Returns:
            Cleaned title string.
        """
        if not title:
            return ""
        cleaned = re.sub(r"\s+", " ", title).strip()
        return cleaned

    @staticmethod
    def normalize_url(url: str) -> str:
        """Normalize a URL: strip whitespace, remove trailing slash,
        lowercase scheme and host.

        Args:
            url: Raw URL string.

        Returns:
            Normalized URL string.
        """
        if not url:
            return ""
        url = url.strip()
        try:
            parsed = urlparse(url)
            scheme = parsed.scheme.lower()
            host = parsed.hostname.lower() if parsed.hostname else ""
            port = f":{parsed.port}" if parsed.port else ""
            path = parsed.path.rstrip("/")
            query = f"?{parsed.query}" if parsed.query else ""
            fragment = f"#{parsed.fragment}" if parsed.fragment else ""
            return urlunparse((scheme, f"{host}{port}", path, parsed.params, query, fragment))
        except Exception:
            return url.rstrip("/")

    @staticmethod
    def truncate_summary(text: str, max_len: int = 1000) -> str:
        """Truncate summary text at a word boundary.

        Args:
            text: Summary text.
            max_len: Maximum character length.

        Returns:
            Truncated text that does not exceed *max_len* characters.
        """
        if not text:
            return ""
        if len(text) <= max_len:
            return text
        truncated = text[:max_len]
        last_space = truncated.rfind(" ")
        if last_space > max_len * 0.8:
            truncated = truncated[:last_space]
        return truncated.rstrip() + "..."

    @staticmethod
    def validate_item(item: NormalizedNewsItem) -> bool:
        """Validate that a normalized item has the minimum required fields.

        An item is considered valid when it has a non-empty title and a
        non-empty ``original_url``.

        Args:
            item: The NormalizedNewsItem to validate.

        Returns:
            ``True`` if valid, ``False`` otherwise.
        """
        if not item.title or not item.title.strip():
            return False
        if not item.original_url or not item.original_url.strip():
            return False
        return True

    @staticmethod
    def sanitize_content(text: str) -> str:
        """Remove potentially dangerous HTML elements and strip inline
        styles/classes so that content renders cleanly with our own
        article typography CSS.

        Args:
            text: Raw HTML content.

        Returns:
            Sanitized HTML string.
        """
        if not text:
            return ""
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup.find_all(["script", "style", "iframe", "object", "embed"]):
            tag.decompose()
        # Strip inline styles, classes, ids, and data-* attributes
        # so that site-specific CSS doesn't leak into our display
        for tag in soup.find_all(True):
            if tag.get("style"):
                del tag["style"]
            if tag.get("class"):
                del tag["class"]
            if tag.get("id"):
                del tag["id"]
            for attr in list(tag.attrs.keys()):
                if attr.startswith("data-"):
                    del tag.attrs[attr]
        return str(soup)

    @staticmethod
    def compute_content_hash(
        title: str,
        source_name: str,
        published_date: Optional[datetime],
    ) -> str:
        """Compute a SHA-256 hash from the normalized title, source name,
        and published date for deduplication purposes.

        Args:
            title: News title.
            source_name: Name of the news source.
            published_date: Publication datetime (may be ``None``).

        Returns:
            Hex-encoded SHA-256 digest string.
        """
        normalized_title = re.sub(r"\s+", " ", title).strip().lower()
        normalized_source = source_name.strip().lower()
        date_str = published_date.isoformat() if published_date else "none"
        raw = f"{normalized_title}|{normalized_source}|{date_str}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
