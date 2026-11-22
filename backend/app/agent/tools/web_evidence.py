"""Read original, untrusted publisher HTML without search/model-generated evidence."""

import asyncio
import ipaddress
import json
import re
import socket
from urllib.parse import unquote, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

_MAX_BYTES = 1024 * 1024
_TOTAL_TIMEOUT = 15
_REQUEST_TIMEOUT = 8
_MAX_REDIRECTS = 3
_JSON_LD_DEPTH = 16
_UNSAFE_TEXT = re.compile(r"[\x00-\x20\x7f-\x9f\\]")
_LOCAL_SUFFIXES = (
    ".localhost", ".local", ".localdomain", ".internal", ".lan", ".home",
    ".home.arpa", ".invalid", ".test", ".example", ".onion",
)


def _check_url_text(value: str) -> None:
    # Check before URL parsers can silently strip controls. Encoded spaces in
    # paths are fine, but encoded controls and backslashes are not.
    if (not isinstance(value, str) or not value or _UNSAFE_TEXT.search(value)
            or re.search(r"[\x00-\x1f\x7f-\x9f\\]", unquote(value))):
        raise ValueError("Unsafe web evidence URL")


def _safe_url(value: str) -> httpx.URL:
    _check_url_text(value)
    try:
        parts = urlsplit(value)
        port = {"http": 80, "https": 443}.get(parts.scheme)
        host = parts.hostname
        if (not port or not host or "@" in parts.netloc or "%" in host
                or parts.port not in (None, port)):
            raise ValueError
        # Reject ambiguous authorities, including text after an IPv6 bracket.
        authority = f"[{host}]" if ":" in host else host
        if parts.netloc.lower() not in (authority, f"{authority}:{port}"):
            raise ValueError
        url = httpx.URL(value)
        host = url.raw_host.decode("ascii").lower().removesuffix(".")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if ("." not in host or host.endswith(_LOCAL_SUFFIXES)
                    or len(host) > 253
                    or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                           for label in host.split("."))):
                raise ValueError
        return url.copy_with(host=host, fragment=None)
    except (ValueError, httpx.InvalidURL, UnicodeError):
        raise ValueError("Unsafe web evidence URL") from None


def _public_ip(value: str) -> str:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        raise ValueError("Invalid web evidence address") from None
    if ("%" in value or not address.is_global or address.is_multicast
            or (getattr(address, "ipv4_mapped", None) is not None
                and not address.ipv4_mapped.is_global)):
        raise ValueError("Non-public web evidence address")
    return str(address)


async def _resolve_ip(url: httpx.URL) -> str:
    host = url.raw_host.decode("ascii")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        try:
            addresses = await asyncio.get_running_loop().getaddrinfo(
                host, url.port or (443 if url.scheme == "https" else 80),
                family=socket.AF_UNSPEC, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP,
            )
        except OSError:
            raise ValueError("Web evidence DNS lookup failed") from None
        if not addresses:
            raise ValueError("Web evidence DNS returned no addresses")
        # Validate EVERY answer before selecting one; never fall back to an
        # unvalidated address or let the HTTP client resolve the hostname again.
        ips = [_public_ip(item[4][0]) for item in addresses]
        return ips[0]
    return _public_ip(host)


def _json_ld_date(value, depth: int = 0) -> str | None:
    if depth > _JSON_LD_DEPTH:
        return None
    if isinstance(value, dict):
        date = value.get("datePublished")
        if isinstance(date, str) and date.strip():
            return date.strip()
        children = value.values()
    elif isinstance(value, list):
        children = value
    else:
        return None
    for child in children:
        date = _json_ld_date(child, depth + 1)
        if date:
            return date
    return None


def _publication_date(soup: BeautifulSoup) -> str | None:
    for tag in soup.select("meta, [itemprop], time[pubdate]"):
        keys = {
            key.lower() for attr in ("property", "name", "itemprop")
            for key in tag.get(attr, "").split()
        }
        if (keys & {"article:published_time", "datepublished", "pubdate"}
                or (tag.name == "time" and tag.has_attr("pubdate"))):
            value = tag.get("content") or tag.get("datetime") or tag.get_text(" ", strip=True)
            if value and value.strip():
                return value.strip()
    for script in soup.find_all("script"):
        if script.get("type", "").split(";", 1)[0].strip().lower() != "application/ld+json":
            continue
        try:
            value = json.loads(script.string or "")
        except (ValueError, RecursionError):
            continue
        date = _json_ld_date(value)
        if date:
            return date
    return None


def _extract_html(body: bytes, encoding: str | None, url: str) -> dict:
    soup = BeautifulSoup(body, "html.parser", from_encoding=encoding)

    def meta(key: str) -> str | None:
        for tag in soup.find_all("meta"):
            if (tag.get("property", "").lower() == key or tag.get("name", "").lower() == key):
                value = tag.get("content", "").strip()
                if value:
                    return value
        return None

    heading = soup.title or soup.h1
    title = meta("og:title") or (heading.get_text(" ", strip=True) if heading else "")
    source = meta("og:site_name")
    published_at_raw = _publication_date(soup)
    for tag in soup.select(
        "script, style, nav, footer, header, form, aside, noscript, iframe, "
        "object, embed, template, svg, canvas, button, input, select, textarea, "
        "head, [hidden], [aria-hidden='true']"
    ):
        if tag.name is not None:
            tag.decompose()
    root = soup.select_one('[itemprop~="articleBody"]') or soup.article or soup.main or soup.body or soup
    content = " ".join(root.get_text(" ", strip=True).split())[:5000]
    if not content:
        raise ValueError("Web evidence HTML has no readable body")
    return {
        "title": title,
        "content_excerpt": content,
        "published_at_raw": published_at_raw,
        "source": source,
        "url": url,
    }


async def fetch_web_evidence(url: str) -> dict:
    """Fetch original HTML evidence with pinned public addresses and bounded reads."""
    try:
        async with asyncio.timeout(_TOTAL_TIMEOUT):
            for hop in range(_MAX_REDIRECTS + 1):
                safe_url = _safe_url(url)
                ip = await _resolve_ip(safe_url)
                host = safe_url.raw_host.decode("ascii")
                headers = {
                    "Host": f"[{host}]" if ":" in host else host,
                    "Accept": "text/html, application/xhtml+xml",
                    "Accept-Encoding": "identity",
                    "User-Agent": "FinanceNewsHub-Evidence/1.0",
                }
                # A fresh client per hop also prevents cookies / TLS connection
                # reuse between different origins that happen to share an IP.
                async with asyncio.timeout(_REQUEST_TIMEOUT):
                    async with httpx.AsyncClient(
                        trust_env=False, follow_redirects=False, verify=True,
                        timeout=_REQUEST_TIMEOUT,
                    ) as client:
                        async with client.stream(
                            "GET", safe_url.copy_with(host=ip), headers=headers,
                            extensions={"sni_hostname": host},
                        ) as response:
                            if response.status_code in (301, 302, 303, 307, 308):
                                if hop == _MAX_REDIRECTS:
                                    raise ValueError("Too many web evidence redirects")
                                location = response.headers.get("location", "")
                                _check_url_text(location)
                                url = urljoin(str(safe_url), location)
                                continue
                            response.raise_for_status()
                            media_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                            if media_type not in {"text/html", "application/xhtml+xml"}:
                                raise ValueError("Web evidence response is not HTML")
                            if response.headers.get("content-encoding", "identity").lower() not in ("", "identity"):
                                raise ValueError("Web evidence requires uncompressed HTML")
                            body = bytearray()
                            # aiter_bytes counts decoded bytes, not Content-Length
                            # or compressed wire bytes; never buffer the full response.
                            async for chunk in response.aiter_bytes():
                                if len(body) + len(chunk) > _MAX_BYTES:
                                    raise ValueError("Web evidence response is too large")
                                body.extend(chunk)
                            encoding = response.charset_encoding
                # Keep bounded HTML parsing off the event loop, inside the total deadline.
                return await asyncio.to_thread(_extract_html, bytes(body), encoding, str(safe_url))
    except TimeoutError:
        raise httpx.TimeoutException("Web evidence fetch timed out") from None
    raise ValueError("Web evidence fetch failed")
