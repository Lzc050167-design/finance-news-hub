"""Fetches full article content from original URLs."""

import codecs
import re
from html import escape
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Comment, NavigableString

from app.collectors.cleaner import NewsCleaner
from app.core.logging import logger

REQUEST_TIMEOUT = 15
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 "
    "FinanceNewsHub/1.0 (+https://zcliu.click; admin@zcliu.click)"
)
# MAX_CONTENT_BYTES is enforced by NewsCleaner.prepare_content on every return.

# Tags whose text is almost certainly non-article content
_SKIP_TAGS = frozenset({
    "nav", "footer", "aside", "script", "style",
    "noscript", "iframe", "svg", "form", "button",
    "header",
})

# Tags that represent meaningful article structure – keep these
_KEEP_STRUCTURAL_TAGS = frozenset({
    "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "br", "hr",
    "strong", "b", "em", "i", "u", "s", "del", "ins", "sub", "sup", "mark",
    "a", "img", "figure", "figcaption", "picture",
    "blockquote", "cite", "q",
    "pre", "code", "kbd", "samp",
    "ul", "ol", "li", "dl", "dt", "dd",
    "table", "caption", "colgroup", "col", "thead", "tbody", "tfoot", "tr", "th", "td",
    "div", "span", "section", "article", "main", "time", "abbr",
})

# Tags that are almost always non-content elements (ads, sharing, etc.)
_SKIP_CLASS_RE = re.compile(
    r"(?:^|[\s_-])(?:share|sharing|social|comments?|related|recommend|sidebar|widget|"
    r"advert|advertisement|ads?|banner|popup|modal|cookie|newsletter|"
    r"sign-up|signup|subscribe|follow-bar|author-bio)(?:$|[\s_-])",
    re.I,
)

# Only SEC archive document links may be followed from an index page.
_SEC_INDEX_RE = re.compile(r"-index\.html?$", re.I)


def _is_sec_edgar(url: str) -> bool:
    parsed = urlparse(url)
    return (parsed.scheme in {"http", "https"}
            and parsed.hostname in {"sec.gov", "www.sec.gov"}
            and parsed.path.startswith("/Archives/edgar/"))


def _extract_sec_filing_url(soup: BeautifulSoup, base_url: str) -> str | None:
    """Choose a filing document, never an external or navigation link."""
    table = soup.find("table", class_="tableFile")
    links = (table or soup).find_all("a", href=True)
    candidates = []
    for link in links:
        href = link["href"].strip()
        if not href or href.startswith("#"):
            continue
        full_url = urljoin(base_url, href)
        parsed = urlparse(full_url)
        if (not _is_sec_edgar(full_url)
                or not parsed.path.startswith("/Archives/edgar/data/")
                or _SEC_INDEX_RE.search(parsed.path)):
            continue
        if re.search(r"\.html?$", parsed.path, re.I):
            return full_url
        if parsed.path.lower().endswith(".txt"):
            candidates.append(full_url)
    return candidates[0] if candidates else None


def _extract_text_from_sec_filing(html_text: str) -> str:
    """Retain filing paragraphs/tables, escaping all decoded text exactly once."""
    soup = BeautifulSoup(html_text, "html.parser")
    root = soup.find("text") or soup.body or soup
    return NewsCleaner.prepare_content("\n".join(_extract_structured_html(root)))


def _response_text(response: httpx.Response) -> str | None:
    """Reject conflicting Latin-1/UTF-8 declarations instead of inventing repairs."""
    encodings = [response.encoding or "utf-8"]
    prefix = response.content[:8192].decode("ascii", errors="ignore")
    encodings.extend(re.findall(r"<meta\b[^>]*?charset\s*=\s*[\"']?\s*([\w-]+)", prefix, re.I))
    for declared in encodings:
        try:
            name = codecs.lookup(declared).name
        except LookupError:
            continue
        if name not in {"iso8859-1", "cp1252"}:
            continue
        try:
            utf8 = response.content.decode("utf-8")
        except UnicodeDecodeError:
            continue  # Genuine Latin-1 is not automatically corrupt.
        if any(ord(c) > 127 for c in utf8):
            logger.debug("encoding_damage: conflicting charset at {}", response.url)
            return None
    text = response.text
    if NewsCleaner.content_issue(text) in {"encoding_damage", "block_page"}:
        return None
    return text


def _abs_url(tag, attr: str, base_url: str) -> None:
    """Convert a relative URL attribute to absolute."""
    val = tag.get(attr, "")
    if val and not val.startswith(("http://", "https://", "//", "data:")):
        tag[attr] = urljoin(base_url, val)
    elif val and val.startswith("//"):
        tag[attr] = "https:" + val


def _extract_structured_html(element) -> list[str]:
    """Render safe blocks without reinterpreting decoded text as HTML.

    Whitespace belongs to text nodes: stripping each inline node joins English
    words. Only a complete top-level inline run is trimmed before wrapping it.
    """
    safe = BeautifulSoup(NewsCleaner.sanitize_content(str(element)), "html.parser")
    containers = {"div", "section", "article", "main"}
    blocks = {
        "h1", "h2", "h3", "h4", "h5", "h6", "p", "blockquote", "pre", "hr",
        "ul", "ol", "dl", "table", "figure",
    }
    parts: list[str] = []

    def render(node, depth: int = 0) -> str:
        if isinstance(node, Comment):
            return ""
        if isinstance(node, NavigableString):
            return escape(str(node), quote=False)
        if not getattr(node, "name", None) or node.name in _SKIP_TAGS:
            return ""
        if depth > 60:
            return escape(node.get_text(" ", strip=False), quote=False)
        name = node.name
        if name == "img":
            src = node.get("src", "")
            if not src:
                return ""
            alt = node.get("alt", "")
            return f'<img src="{escape(src, quote=True)}" alt="{escape(alt, quote=True)}"/>'
        if name in {"br", "hr", "col"}:
            attrs = "".join(f' {key}="{escape(str(value), quote=True)}"' for key, value in node.attrs.items())
            return f"<{name}{attrs}/>"
        if name == "pre":
            return "<pre><code>" + escape(node.get_text(), quote=False) + "</code></pre>"
        inner = "".join(render(child, depth + 1) for child in node.children)
        if name not in _KEEP_STRUCTURAL_TAGS:
            return inner
        attrs = "".join(f' {key}="{escape(str(value), quote=True)}"' for key, value in node.attrs.items())
        return f"<{name}{attrs}>{inner}</{name}>"

    def walk(node, depth: int = 0) -> None:
        inline: list[str] = []

        def flush() -> None:
            text = "".join(inline).strip()
            if text:
                parts.append(f"<p>{text}</p>")
            inline.clear()

        for child in node.children:
            name = getattr(child, "name", None)
            if name in containers and depth < 60:
                flush()
                walk(child, depth + 1)
            elif name in blocks:
                flush()
                rendered = render(child)
                if rendered:
                    parts.append(rendered)
            else:
                inline.append(render(child))
        flush()

    walk(safe)
    return parts


def _clean_candidate(element, base_url: str) -> None:
    """Remove page chrome before quality checks and resolve existing web assets."""
    for tag in list(element.find_all(list(_SKIP_TAGS))):
        if tag.name is not None:
            tag.decompose()
    for tag in list(element.find_all(class_=_SKIP_CLASS_RE)):
        if tag.name is not None:
            tag.decompose()
    for img in element.find_all("img"):
        width, height = img.get("width", ""), img.get("height", "")
        src = img.get("src", "")
        if (width in ("0", "1", "") and height in ("0", "1", "")
                and any(marker in src.lower() for marker in ("pixel", "track", "1x1"))):
            img.decompose()
            continue
        _abs_url(img, "src", base_url)
        _abs_url(img, "data-src", base_url)
        lazy_src = img.get("data-src", "")
        if lazy_src.startswith(("http://", "https://")):
            src = img.get("src", "")
            if not src or src.startswith("data:") or any(s in src.lower() for s in ("loading", "placeholder", "blank")):
                img["src"] = lazy_src
    for link in element.find_all("a", href=True):
        _abs_url(link, "href", base_url)


def _has_article_structure(element) -> bool:
    """Do not mistake a main/body navigation listing for an article."""
    safe = BeautifulSoup(NewsCleaner.sanitize_content(str(element)), "html.parser")
    text = safe.get_text(" ", strip=True)
    text_size = sum(not c.isspace() for c in text)
    linked_size = sum(len(a.get_text("", strip=True)) for a in safe.find_all("a"))
    if not text_size or linked_size > text_size * 0.5:
        return False
    return any(
        sum(c.isalpha() for c in block.get_text()) >= 15
        for block in safe.find_all(["p", "blockquote", "pre", "table"])
    )


def fetch_article_content(url: str) -> str:
    """Fetch once, preferring article markup; return empty for unsafe/unusable pages.

    All successful paths (including SEC and plain text filings) go through the
    shared sanitizer, quality policy and UTF-8 byte budget. No challenge bypass.
    """
    if not url:
        return ""

    try:
        with httpx.Client(
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            resp = client.get(url)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "").lower()
            page = _response_text(resp)
            if page is None:
                return ""
            base_url = str(resp.url)

            if _is_sec_edgar(base_url) and ("html" in content_type or "text/plain" in content_type):
                if "text/plain" in content_type:
                    return NewsCleaner.prepare_content("<p>" + escape(page, quote=False) + "</p>")
                soup = BeautifulSoup(page, "html.parser")
                if _SEC_INDEX_RE.search(urlparse(base_url).path):
                    filing_url = _extract_sec_filing_url(soup, base_url)
                    if filing_url:
                        logger.debug("SEC EDGAR: following filing link {}", filing_url)
                        filing_resp = client.get(filing_url)
                        filing_resp.raise_for_status()
                        filing_ct = filing_resp.headers.get("content-type", "").lower()
                        filing = _response_text(filing_resp)
                        if filing is None:
                            return ""
                        if "text/plain" in filing_ct:
                            return NewsCleaner.prepare_content("<p>" + escape(filing, quote=False) + "</p>")
                        if "html" in filing_ct:
                            return NewsCleaner.prepare_content(_extract_text_from_sec_filing(filing))
                        return ""
                return NewsCleaner.prepare_content(_extract_text_from_sec_filing(page))

            if "html" not in content_type:
                logger.debug("Skipping non-HTML content at {}", url)
                return ""
            soup = BeautifulSoup(page, "html.parser")
            articles = soup.find_all("article")
            # Never fall back to site chrome after an explicit article fails quality.
            candidates = articles or soup.select('[itemprop="articleBody"]')
            if not candidates:
                candidates = soup.find_all("main") or soup.select('[role="main"]')
            if not candidates:
                candidates = soup.find_all("div", class_=re.compile(r"(?:^|[-_])(?:article-)?content(?:$|[-_])", re.I))
            if not candidates and soup.body:
                candidates = [soup.body]
            for candidate in candidates:
                _clean_candidate(candidate, base_url)
                if candidate.name != "article" and not _has_article_structure(candidate):
                    continue
                result = NewsCleaner.prepare_content("\n".join(_extract_structured_html(candidate)))
                if result:
                    return result

    except httpx.TimeoutException:
        logger.debug("Timeout fetching content from {}", url)
    except httpx.HTTPStatusError as exc:
        logger.debug("HTTP {} fetching {}", exc.response.status_code, url)
    except Exception as exc:
        logger.debug("Error fetching content from {}: {}", url, exc)

    return ""
