"""Fetches full article content from original URLs."""

import re
import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin

from app.core.logging import logger

REQUEST_TIMEOUT = 15
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 "
    "FinanceNewsHub/1.0 (+https://zcliu.click; admin@zcliu.click)"
)
MAX_CONTENT_CHARS = 50_000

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
    "strong", "b", "em", "i", "u", "s", "sub", "sup",
    "a", "img", "figure", "figcaption", "picture", "source",
    "blockquote", "cite", "q",
    "pre", "code",
    "ul", "ol", "li", "dl", "dt", "dd",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "div", "span", "section", "article", "main",
})

# Tags that are almost always non-content elements (ads, sharing, etc.)
_SKIP_CLASS_RE = re.compile(
    r"(share|social|comment|related|recommend|sidebar|widget|"
    r"advert|ad-|banner|popup|modal|cookie|newsletter|"
    r"sign-up|signup|subscribe|follow-bar|author-bio)",
    re.I,
)

# SEC EDGAR patterns
_SEC_INDEX_RE = re.compile(r"/Archives/edgar/data/\d+/\d+-\d+-\d+-index\.htm", re.I)
_SEC_FILING_RE = re.compile(r"/Archives/edgar/data/\d+/\d{10}-\d{2}-\d{6}/", re.I)


def _is_sec_edgar(url: str) -> bool:
    return "sec.gov/Archives/edgar/" in url


def _extract_sec_filing_url(soup: BeautifulSoup, base_url: str) -> str | None:
    """From an SEC EDGAR index page, find the primary filing document URL."""
    # SEC index pages have a table with filing documents.
    # The primary document is usually the first non-index .htm link in the document table.
    for a in soup.find_all("a", href=True):
        href = a["href"]
        # Skip the index page itself, CSS, and navigation
        if "-index.htm" in href or href.endswith(".css") or href.startswith("#"):
            continue
        full_url = urljoin(base_url, href)
        # Prefer .htm/.html filing documents
        if re.search(r"\.html?(\?.*)?$", full_url, re.I):
            return full_url
    # Fallback: any non-index link
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "-index.htm" in href or href.endswith(".css") or href.startswith("#"):
            continue
        full_url = urljoin(base_url, href)
        if full_url.startswith("https://www.sec.gov/Archives/"):
            return full_url
    return None


def _extract_text_from_sec_filing(html_text: str) -> str:
    """Extract readable text from an SEC filing HTML document."""
    soup = BeautifulSoup(html_text, "html.parser")
    # Remove scripts, styles
    for tag in soup.find_all(["script", "style"]):
        tag.decompose()

    # SEC filings often use <TEXT> blocks or plain body text
    text_tag = soup.find("text")
    if text_tag:
        raw = text_tag.get_text("\n", strip=True)
    else:
        raw = soup.get_text("\n", strip=True)

    # Clean up: collapse multiple blank lines, filter very short lines
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    # Filter out lines that are just numbers, dashes, or very short
    meaningful = [
        line for line in lines
        if len(line) >= 10 and not re.match(r"^[\d\s\-\.\|]+$", line)
    ]
    if not meaningful:
        meaningful = [line for line in lines if len(line) >= 5]

    # Convert to HTML paragraphs
    paragraphs = []
    for line in meaningful[:80]:  # cap at 80 lines
        paragraphs.append(f"<p>{line}</p>")
    return "\n".join(paragraphs)[:MAX_CONTENT_CHARS]


def _abs_url(tag, attr: str, base_url: str) -> None:
    """Convert a relative URL attribute to absolute."""
    val = tag.get(attr, "")
    if val and not val.startswith(("http://", "https://", "//", "data:")):
        tag[attr] = urljoin(base_url, val)
    elif val and val.startswith("//"):
        tag[attr] = "https:" + val


def _extract_structured_html(element) -> list[str]:
    """Walk *element* and return a list of HTML strings preserving
    article structure: headings, paragraphs, images, lists, blockquotes,
    code blocks, and tables.  Inline formatting tags (strong, em, a, etc.)
    are kept inside their parent block element.
    """
    BLOCK_TAGS = frozenset({
        "h1", "h2", "h3", "h4", "h5", "h6",
        "p", "blockquote", "pre", "hr",
        "ul", "ol", "table", "figure",
        "div", "section",
    })
    parts: list[str] = []

    def _render_children(node, depth: int = 0) -> str:
        """Recursively render child nodes, preserving block structure."""
        chunks: list[str] = []
        for child in node.children:
            if isinstance(child, str):
                text = child.strip()
                if text:
                    chunks.append(text)
                continue
            if not hasattr(child, "name") or child.name is None:
                continue
            if child.name in BLOCK_TAGS:
                chunks.append(_render_block(child, depth))
            else:
                # Inline element – render as-is
                chunks.append(str(child))
        return "".join(chunks)

    def _render_block(tag, depth: int = 0) -> str:
        """Render a block-level tag as a self-contained HTML string."""
        if depth > 6:
            return ""  # prevent infinite nesting

        name = tag.name

        # Headings
        if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            inner = _render_children(tag, depth + 1).strip()
            if inner:
                return f"<{name}>{inner}</{name}>"
            return ""

        # Images (self-closing, no children)
        if name == "img":
            src = tag.get("src", "")
            if not src or src.startswith("data:"):
                return ""
            alt = tag.get("alt", "")
            return f'<img src="{src}" alt="{alt}"/>'

        # Horizontal rule
        if name == "hr":
            return "<hr/>"

        # Line break
        if name == "br":
            return "<br/>"

        # Code blocks – preserve content verbatim
        if name == "pre":
            code_tag = tag.find("code")
            text = code_tag.get_text() if code_tag else tag.get_text()
            if text.strip():
                return f"<pre><code>{text}</code></pre>"
            return ""

        # Lists – render recursively
        if name in ("ul", "ol"):
            items = []
            for li in tag.find_all("li", recursive=False):
                inner = _render_children(li, depth + 1).strip()
                if inner:
                    items.append(f"<li>{inner}</li>")
            if items:
                return f"<{name}>" + "".join(items) + f"</{name}>"
            return ""

        # Tables – keep structure
        if name == "table":
            return str(tag)

        # Blockquote
        if name == "blockquote":
            inner = _render_children(tag, depth + 1).strip()
            if inner:
                return f"<blockquote>{inner}</blockquote>"
            return ""

        # Figure (image with caption)
        if name == "figure":
            inner = _render_children(tag, depth + 1).strip()
            if inner:
                return f"<figure>{inner}</figure>"
            return ""

        # Generic div/section/p – render children, wrap in <p> if contains text
        inner = _render_children(tag, depth + 1).strip()
        if not inner:
            return ""

        # If the inner content already has block elements, return unwrapped
        if re.search(r"<(?:h[1-6]|p|blockquote|pre|ul|ol|table|figure|hr|div|section)\b", inner):
            return inner

        # Otherwise wrap in <p>
        return f"<p>{inner}</p>"

    # Process direct children of the content element
    for child in element.children:
        if isinstance(child, str):
            text = child.strip()
            if text and len(text) > 2:
                parts.append(f"<p>{text}</p>")
            continue
        if not hasattr(child, "name") or child.name is None:
            continue
        rendered = _render_block(child)
        if rendered:
            parts.append(rendered)

    return parts


def fetch_article_content(url: str) -> str:
    """Fetch a web page and extract the main article text as HTML paragraphs.

    Strategy:
      1. For SEC EDGAR index pages: follow link to actual filing document.
      2. For regular pages: try ``<article>`` -> ``<main>`` -> ``<body>``.
      3. Return ``""`` on any failure.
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

            content_type = resp.headers.get("content-type", "")

            # --- SEC EDGAR special handling ---
            if _is_sec_edgar(url) and "html" in content_type:
                soup = BeautifulSoup(resp.text, "html.parser")
                filing_url = _extract_sec_filing_url(soup, url)
                if filing_url:
                    logger.debug("SEC EDGAR: following filing link {}", filing_url)
                    try:
                        filing_resp = client.get(filing_url)
                        filing_resp.raise_for_status()
                        filing_ct = filing_resp.headers.get("content-type", "")
                        if "html" in filing_ct or "text" in filing_ct:
                            return _extract_text_from_sec_filing(filing_resp.text)
                    except Exception as exc:
                        logger.debug("SEC filing fetch failed {}: {}", filing_url, exc)
                # Fallback: extract what we can from the index page itself
                return _extract_text_from_sec_filing(resp.text)

            # --- Regular HTML pages ---
            if "html" not in content_type and "xhtml" not in content_type:
                logger.debug("Skipping non-HTML content at {}", url)
                return ""

            soup = BeautifulSoup(resp.text, "html.parser")
            base_url = url

            # --- locate the main content area ---
            content_el = (
                soup.find("article")
                or soup.find("main")
                or soup.find(attrs={"role": "main"})
                or soup.find("div", class_=lambda c: c and "content" in c.lower() if c else False)
                or soup.body
            )
            if not content_el:
                return ""

            # --- remove non-article elements ---
            for tag in content_el.find_all(list(_SKIP_TAGS)):
                tag.decompose()

            # Remove elements with ad/share/comment class names
            for tag in content_el.find_all(class_=_SKIP_CLASS_RE):
                tag.decompose()

            # Remove tracking pixels (1x1 images)
            for img in content_el.find_all("img"):
                w = img.get("width", "")
                h = img.get("height", "")
                if w in ("1", "0", "") and h in ("1", "0", ""):
                    src = img.get("src", "")
                    if "pixel" in src.lower() or "track" in src.lower() or "1x1" in src:
                        img.decompose()
                        continue
                # Convert relative image URLs to absolute
                _abs_url(img, "src", base_url)
                _abs_url(img, "data-src", base_url)

            # Convert relative links to absolute
            for a_tag in content_el.find_all("a", href=True):
                _abs_url(a_tag, "href", base_url)
                # Remove javascript: links
                href = a_tag.get("href", "")
                if href.startswith("javascript:"):
                    a_tag.unwrap()

            # Strip inline style attributes (they leak site-specific CSS)
            for tag in content_el.find_all(True):
                if tag.get("style"):
                    del tag["style"]
                if tag.get("class"):
                    del tag["class"]
                if tag.get("id"):
                    del tag["id"]
                # Remove data-* attributes
                for attr in list(tag.attrs.keys()):
                    if attr.startswith("data-"):
                        del tag.attrs[attr]

            # Build the output HTML preserving structural tags
            html_parts = _extract_structured_html(content_el)
            result = "\n".join(html_parts)

            # Final cleanup: collapse excessive blank lines
            result = re.sub(r"(\s*<br\s*/?>\s*){3,}", "\n<br/>\n", result)
            result = re.sub(r"(\s*\n\s*){3,}", "\n\n", result)

            return result[:MAX_CONTENT_CHARS]

    except httpx.TimeoutException:
        logger.debug("Timeout fetching content from {}", url)
    except httpx.HTTPStatusError as exc:
        logger.debug("HTTP {} fetching {}", exc.response.status_code, url)
    except Exception as exc:
        logger.debug("Error fetching content from {}: {}", url, exc)

    return ""
