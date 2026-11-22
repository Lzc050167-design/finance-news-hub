import hashlib
import re
import unicodedata
from datetime import datetime
from html import escape
from typing import Optional
from urllib.parse import urlparse, urlunparse

from bs4 import BeautifulSoup, Comment, Declaration, Doctype, NavigableString, ProcessingInstruction

from app.collectors.base import NormalizedNewsItem


# MySQL TEXT is limited in bytes, not Unicode code points. Leave headroom.
MAX_CONTENT_BYTES = 60_000
_SAFE_TAGS = frozenset({
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "br", "hr",
    "strong", "b", "em", "i", "u", "s", "del", "ins", "sub", "sup", "mark",
    "a", "img", "figure", "figcaption", "picture", "blockquote", "cite", "q",
    "pre", "code", "kbd", "samp", "ul", "ol", "li", "dl", "dt", "dd",
    "table", "caption", "colgroup", "col", "thead", "tbody", "tfoot", "tr", "th", "td",
    "div", "span", "section", "article", "main", "time", "abbr",
})
_DROP_TAGS = frozenset({
    "head", "script", "style", "iframe", "object", "embed", "template", "noscript",
    "svg", "math", "form", "input", "button", "select", "textarea", "option",
    "link", "meta", "base", "applet", "frame", "frameset", "audio", "video",
})
_SAFE_ATTRS = {
    "a": {"href"}, "img": {"src", "alt", "width", "height"},
    "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan", "scope"},
    "col": {"span"}, "colgroup": {"span"},
    "ol": {"start", "reversed", "type"}, "li": {"value"}, "time": {"datetime"},
}
_INVISIBLE_STYLE_RE = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", re.I)
_BLOCK_HEADING_RE = re.compile(
    r"(?:403(?:\s*[-:])?\s*)?(?:access denied|forbidden)|"
    r"just a moment[.!…]*|attention required[!\s]*(?:\|\s*cloudflare)?|"
    r"(?:security|human) verification|captcha required|verify (?:that )?you are (?:a )?human|"
    r"checking your browser(?: before accessing.*)?|request (?:blocked|rate threshold exceeded)|"
    r"your request originates from an undeclared automated tool|访问被拒绝|安全验证|请完成验证",
    re.I,
)
_BLOCK_PROMPT_RE = re.compile(
    r"^(?:(?:403|access denied|just a moment|attention required)[.!:\s-]*)?"
    r"(?:(?:please\s+)?(?:enable|turn on)\s+(?:javascript|cookies)\b|"
    r"(?:please\s+)?verify (?:that )?you are (?:a )?human\b|"
    r"(?:please\s+)?complete (?:the|this) (?:captcha|security check)\b|"
    r"checking (?:your browser|if (?:the )?site connection is secure)\b|"
    r"you (?:do not|don't) have permission to access\b|"
    r"your request originates from an undeclared automated tool\b|"
    r"(?:please\s+)?(?:sign in|log in|subscribe) to (?:continue reading|read (?:the|this|full) article)\b|"
    r"请(?:开启|启用)\s*javascript|请(?:完成验证码|验证您是人类)|访问被拒绝)",
    re.I,
)
_BOILERPLATE_RE = re.compile(
    r"(?:the investing club holds its [\"“]morning meeting[\"”] every weekday at 10:20 a\.m\. ET\.?|"
    r"this is today[’']s edition of the download,? our weekday newsletter that provides "
    r"a daily dose of what[’']s going on in the world of technology\.?)",
    re.I,
)
_NUMERIC_CELL_RE = re.compile(r"[\d\s.,%‰+\-−–—()$€£¥￥/:]+")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def _safe_uri(value: str) -> bool:
    """Only web URLs and relative references; never browser-executable schemes."""
    if not value or "\\" in value or any(unicodedata.category(c) in {"Cc", "Cs"} for c in value):
        return False
    compact = re.sub(r"\s+", "", value)
    try:
        parsed = urlparse(compact)
    except ValueError:
        return False
    if parsed.scheme:
        return parsed.scheme.lower() in {"http", "https"}
    return ":" not in compact.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]


def _limit_content_html(content: str, budget: int = MAX_CONTENT_BYTES) -> str:
    """Keep complete blocks; an oversized single block becomes escaped plain text."""
    if len(content.encode("utf-8")) <= budget:
        return content
    soup = BeautifulSoup(content, "html.parser")
    # A layout wrapper should not turn a many-paragraph article into one block.
    for tag in soup.find_all(["div", "section", "article", "main"]):
        tag.unwrap()
    parts = []
    remaining = budget
    for node in soup.contents:
        block = escape(str(node), quote=False) if isinstance(node, NavigableString) else str(node)
        size = len(block.encode("utf-8"))
        if size <= remaining:
            parts.append(block)
            remaining -= size
            continue
        if size > budget and remaining > 7:
            plain = str(node) if isinstance(node, NavigableString) else node.get_text(" ", strip=False)
            low, high = 0, len(plain)
            while low < high:
                middle = (low + high + 1) // 2
                if len(escape(plain[:middle], quote=False).encode("utf-8")) + 7 <= remaining:
                    low = middle
                else:
                    high = middle - 1
            if low:
                parts.append("<p>" + escape(plain[:low], quote=False) + "</p>")
        break
    return "".join(parts)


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
        if not text or _SURROGATE_RE.search(text):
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
        """Keep safe article markup, web/relative links, and a small attribute allowlist."""
        if not text or _SURROGATE_RE.search(text):
            return ""
        soup = BeautifulSoup(text, "html.parser")
        for node in soup.find_all(string=lambda s: isinstance(
            s, (Comment, Declaration, Doctype, ProcessingInstruction)
        )):
            node.extract()
        for tag in list(soup.find_all(True)):
            if tag.name is None or tag.attrs is None:  # A parent may already have been decomposed.
                continue
            if (tag.name in _DROP_TAGS or tag.has_attr("hidden")
                    or str(tag.get("aria-hidden", "")).lower() == "true"
                    or _INVISIBLE_STYLE_RE.search(str(tag.get("style", "")))):
                tag.decompose()
                continue
            if tag.name not in _SAFE_TAGS:
                tag.unwrap()
                continue
            allowed = _SAFE_ATTRS.get(tag.name, set()) | {"title", "lang", "dir"}
            for attr in list(tag.attrs):
                value = str(tag.attrs[attr])
                if attr not in allowed:
                    del tag.attrs[attr]
                elif attr in {"href", "src"}:
                    if _safe_uri(value.strip()):
                        tag.attrs[attr] = value.strip()
                    else:
                        del tag.attrs[attr]
                elif attr in {"width", "height", "colspan", "rowspan", "span"}:
                    if not re.fullmatch(r"[1-9]\d{0,3}", value):
                        del tag.attrs[attr]
                elif attr in {"start", "value"} and not re.fullmatch(r"-?\d{1,9}", value):
                    del tag.attrs[attr]
                elif attr == "dir" and value.lower() not in {"ltr", "rtl", "auto"}:
                    del tag.attrs[attr]
                elif attr == "scope" and value not in {"row", "col", "rowgroup", "colgroup"}:
                    del tag.attrs[attr]
        return str(soup).strip()

    @staticmethod
    def content_issue(content: str | None) -> str | None:
        """Assess visible text for missing, corrupt, blocked or boilerplate content."""
        if not content:
            return "empty"
        if _SURROGATE_RE.search(content):
            return "encoding_damage"
        original = BeautifulSoup(content, "html.parser")
        soup = BeautifulSoup(NewsCleaner.sanitize_content(content), "html.parser")
        headings = [NewsCleaner.clean_whitespace(tag.get_text(" "))
                    for tag in soup.find_all(["h1", "h2"], limit=4)]
        if original.title:
            headings.append(NewsCleaner.clean_whitespace(original.title.get_text(" ")))
        heading_block = any(_BLOCK_HEADING_RE.fullmatch(h) for h in headings)
        raw = soup.get_text(" ", strip=False)
        significant = [c for c in raw if not c.isspace()]
        if not significant:
            return "block_page" if heading_block else "empty"
        damaged = sum(c == "\ufffd" or (
            unicodedata.category(c) in {"Cc", "Cs"} and c not in "\t\r\n"
        ) for c in raw)
        if (any(unicodedata.category(c) == "Cs" for c in raw)
                or damaged >= max(2, len(significant) * 0.01)
                or (damaged and damaged / len(significant) >= 0.04)):
            return "encoding_damage"
        # Repeated UTF-8-as-Latin-1 signatures only; never guess a repaired text.
        mojibake = re.findall(r"(?:Ã[\u0080-\u00bf]|Â[\u0080-\u00bf]|â€|ï¿½)", raw)
        if len(mojibake) >= 4 and sum(map(len, mojibake)) / len(significant) >= 0.05:
            return "encoding_damage"
        visible = NewsCleaner.clean_whitespace(raw)
        if _BOILERPLATE_RE.fullmatch(visible):
            return "boilerplate"
        if ((len(visible) <= 1000 and (
                heading_block or _BLOCK_HEADING_RE.fullmatch(visible)
                or _BLOCK_PROMPT_RE.match(visible)))
                or (heading_block and _BLOCK_PROMPT_RE.match(visible))):
            return "block_page"
        letters = sum(c.isalpha() for c in significant)
        if letters == 0:
            return "symbol_heavy"
        if letters < 15:
            return "too_short"
        # A huge encoded token or a JS-only fragment is not an article. Requiring
        # dominance / a code prefix avoids rejecting reporting about these topics.
        for match in re.finditer(r"[A-Za-z0-9+/]{200,}={0,2}", visible):
            token = match.group()
            if (len(token) >= len(significant) * 0.7
                    and sum(c.isdigit() for c in token) >= 3
                    and any(c.islower() for c in token) and any(c.isupper() for c in token)):
                return "symbol_heavy"
        js_signals = sum(bool(re.search(pattern, visible)) for pattern in (
            r"\bfunction\s*\(", r"\b(?:window|document)\.", r"\b(?:var|let|const)\s+\w+\s*=",
            r"\batob\s*\(", r"\b_0x[0-9a-f]+\b", r"=>",
        ))
        if (re.match(r"^(?:\(?function\b|(?:var|let|const)\s|window\.|document\.)", visible)
                and js_signals >= 2
                and sum(c in "{}();=[]" for c in significant) / len(significant) >= 0.12):
            return "symbol_heavy"
        denominator = len(significant)
        for cell in soup.find_all(["td", "th"]):
            value = cell.get_text(" ", strip=True)
            if not cell.find(["td", "th"]) and _NUMERIC_CELL_RE.fullmatch(value) and any(c.isdigit() for c in value):
                denominator -= max(0, sum(not c.isspace() for c in value) - 1)
        if letters / max(letters, denominator) < 0.2:
            return "symbol_heavy"
        return None

    @staticmethod
    def prepare_summary(summary: str | None) -> str:
        if NewsCleaner.content_issue(summary) not in {None, "too_short"}:
            return ""
        return NewsCleaner.clean_whitespace(NewsCleaner.clean_html(NewsCleaner.sanitize_content(summary or "")))

    @staticmethod
    def prepare_content(content: str | None) -> str:
        """Sanitize, validate, and byte-limit usable HTML; otherwise return empty."""
        sanitized = NewsCleaner.sanitize_content(content or "")
        if NewsCleaner.content_issue(sanitized) is not None:
            return ""
        # Sanitization drops <head>; retain its exact blocking-title signal without
        # displaying metadata or accepting any unsanitized markup.
        if content and re.search(r"<title\b", content, re.I) and NewsCleaner.content_issue(content) == "block_page":
            return ""
        bounded = _limit_content_html(sanitized)
        return bounded if NewsCleaner.content_issue(bounded) is None else ""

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
