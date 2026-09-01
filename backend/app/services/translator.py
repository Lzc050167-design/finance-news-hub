"""Translates news titles to Chinese using LLM."""
import json
import re
import httpx
from app.core.config import settings
from app.core.logging import logger

TRANSLATE_TIMEOUT = 60
TRANSLATE_PROMPT = (
    "You are a professional financial news translator. "
    "Translate the following news title into concise, natural Chinese. "
    "Keep proper nouns (company names, person names) in their original form if commonly used in English, "
    "but translate everything else. "
    "Output ONLY the translated title, nothing else. No quotes, no explanation.\n\n"
    "Title: {title}"
)

BATCH_PROMPT = (
    "You are a professional financial news translator. "
    "Translate the following news titles into concise, natural Chinese. "
    "Keep proper nouns (company names, person names) in their original form if commonly used in English. "
    "Output a JSON array of translated titles in the same order, nothing else.\n\n"
    "Titles:\n{titles}"
)

HEADLINE_PROMPT = (
    "你是一位专业的中文财经新闻编辑。请根据以下新闻的原始标题和正文内容，"
    "用一句简洁的中文标题概括这条新闻的核心内容。\n\n"
    "要求：\n"
    "- 标题控制在15-30个字\n"
    "- 必须包含关键信息（公司名/人物/事件/数据等）\n"
    "- 语言自然，像正规新闻网站的标题\n"
    "- 如果正文内容不足，则基于原始标题翻译\n"
    "- 只输出标题本身，不要引号、不要解释\n\n"
    "原始标题：{title}\n"
    "正文内容：{content}"
)

# ── SEC EDGAR filing form type mapping ──────────────────────────────
SEC_FORM_NAMES: dict[str, str] = {
    "10-K": "年度报告",
    "10-Q": "季度报告",
    "8-K": "重大事件报告",
    "13D": "持股超5%公告",
    "13D/A": "持股变动修正公告",
    "13G": "被动持股公告",
    "13G/A": "被动持股修正公告",
    "SC 13D": "持股超5%公告",
    "SC 13D/A": "持股变动修正公告",
    "SC 13G": "被动持股公告",
    "SC 13G/A": "被动持股修正公告",
    "S-1": "IPO注册声明",
    "S-3": " shelf注册声明",
    "DEF 14A": "股东委托书",
    "4": "内部人交易报告",
    "3": "内部人持股初始报告",
    "SD": "冲突矿产报告",
    "20-F": "外国发行人年报",
    "6-K": "外国发行人重大报告",
    "F-1": "外国发行人IPO",
    "N-CSR": "基金年度报告",
    "N-Q": "基金季度持仓",
    "N-PORT": "基金投资组合报告",
}


def _detect_sec_filing(title: str) -> dict | None:
    """Detect if a title is an SEC EDGAR filing and extract structured info.

    Matches patterns like:
      "13D/A表——AnKe Technology Co Ltd（0001844293）（提交方）"
      "附表13D/A - Medirom Healthcare Technologies Inc.（0001819704）（标的公司）"
      "8-K - Apple Inc."

    Returns dict with keys: form_type, company, role, ci — or None if not a filing.
    """
    import re as _re

    # Pattern 1: "13D/A表——Company（CI）（role）"
    m = _re.match(
        r'^([\d][\d\w/\s]*?)[表]?\s*[—\-–]+\s*(.+?)\s*[（(](\d{10})[）)]\s*[（(]([^）)]+?)[）)]',
        title
    )
    if m:
        form_raw = m.group(1).strip()
        company = m.group(2).strip()
        ci = m.group(3)
        role = m.group(4).strip()
        # Normalize form type
        form_key = form_raw.replace("表", "").strip()
        return {"form_type": form_key, "company": company, "ci": ci, "role": role}

    # Pattern 2: "附表13D/A - Company（CI）（role）"
    m = _re.match(
        r'^附表?\s*([\d][\d\w/\s]*?)\s*[—\-–]\s*(.+?)\s*[（(](\d{10})[）)]\s*[（(]([^）)]+?)[）)]',
        title
    )
    if m:
        form_key = m.group(1).strip()
        company = m.group(2).strip()
        ci = m.group(3)
        role = m.group(4).strip()
        return {"form_type": form_key, "company": company, "ci": ci, "role": role}

    # Pattern 3: "FormType - Company" (simpler format, handles hyphenated forms like 8-K, 10-K)
    # Known SEC form types with hyphens or single digits
    _KNOWN_FORMS = {
        "8-K", "10-K", "10-Q", "20-F", "6-K", "F-1", "F-3", "F-4", "F-6",
        "S-1", "S-3", "S-4", "S-8", "N-CSR", "N-Q", "N-PORT", "N-1A",
        "N-2", "N-3", "N-4", "N-6", "DEF 14A", "PRE 14A",
        "3", "4", "5",  # Insider trading forms
    }
    for _hf in sorted(_KNOWN_FORMS, key=len, reverse=True):
        if title.startswith(_hf + " -") or title.startswith(_hf + " \u2014"):
            rest = title[len(_hf):].lstrip(" \t\u2014-")
            if rest:
                return {"form_type": _hf, "company": rest.strip(), "ci": "", "role": ""}

    m = _re.match(r'^([\d][\d\w/\s]*?)\s*[\u2014\-]{2,}\s*([A-Z][\w\s&\.,\'\-]+?)(?:\s*$)', title)
    if m:
        form_key = m.group(1).strip()
        company = m.group(2).strip()
        return {"form_type": form_key, "company": company, "ci": "", "role": ""}

    return None


def _optimize_sec_filing_title(info: dict) -> str:
    """Generate a natural Chinese headline from parsed SEC filing info."""
    form_type = info["form_type"]
    company = info["company"]
    role = info.get("role", "")

    # Look up Chinese name for the form type
    form_cn = SEC_FORM_NAMES.get(form_type, SEC_FORM_NAMES.get(f"SC {form_type}", ""))
    if not form_cn:
        form_cn = f"{form_type}文件"

    # Determine the action verb based on role
    if "提交方" in role or "filer" in role.lower():
        action = "提交"
    elif "标的" in role or "subject" in role.lower():
        action = "涉及"
    elif "报告方" in role or "reporting" in role.lower():
        action = "报告"
    else:
        action = "发布"

    # Build the headline: "Company + action + form_cn"
    headline = f"{company}{action}{form_cn}"
    return headline


def optimize_structured_title(title: str) -> str | None:
    """Try to optimize a structured/formulaic title into a natural Chinese headline.

    Currently handles SEC EDGAR filing titles. Returns optimized title or None
    if the title doesn't match any known pattern.
    """
    if not title:
        return None

    # SEC EDGAR filing detection
    sec_info = _detect_sec_filing(title)
    if sec_info:
        return _optimize_sec_filing_title(sec_info)

    return None


async def generate_chinese_headline(title: str, content: str = "") -> str:
    """Use LLM to generate a concise Chinese headline summarizing the news.

    Falls back to simple title translation if content is empty or LLM fails.
    """
    if not title:
        return title

    # If no content available, fall back to simple translation
    if not content or len(content) < 30:
        return await translate_title(title)

    try:
        # Truncate content to avoid excessive token usage (keep first ~1500 chars)
        truncated = content[:1500]
        async with httpx.AsyncClient(timeout=TRANSLATE_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.LLM_BASE_URL}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.LLM_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.LLM_MODEL,
                    "messages": [
                        {"role": "user", "content": HEADLINE_PROMPT.format(
                            title=title, content=truncated
                        )}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 150,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            headline = data["choices"][0]["message"]["content"].strip().strip('"').strip("'")
            if headline and len(headline) > 1:
                logger.debug("Generated headline: '{}' from title: '{}'", headline, title[:50])
                return headline
    except Exception as exc:
        logger.debug("Headline generation failed for '{}', falling back to translation: {}", title[:50], exc)

    # Fallback to simple translation
    return await translate_title(title)


async def translate_title(title: str) -> str:
    """Translate a news title to Chinese. Returns original on failure."""
    if not title:
        return title
    try:
        async with httpx.AsyncClient(timeout=TRANSLATE_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.LLM_BASE_URL}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.LLM_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.LLM_MODEL,
                    "messages": [
                        {"role": "user", "content": TRANSLATE_PROMPT.format(title=title)}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 200,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            translated = data["choices"][0]["message"]["content"].strip().strip('"').strip("'")
            if translated and len(translated) > 1:
                return translated
    except Exception as exc:
        logger.debug("Title translation failed for '{}': {}", title, exc)
    return title


def translate_title_sync(title: str) -> str:
    """Synchronous version for use in non-async contexts (e.g. backfill scripts)."""
    if not title:
        return title
    try:
        with httpx.Client(timeout=TRANSLATE_TIMEOUT) as client:
            resp = client.post(
                f"{settings.LLM_BASE_URL}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.LLM_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.LLM_MODEL,
                    "messages": [
                        {"role": "user", "content": TRANSLATE_PROMPT.format(title=title)}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 200,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            translated = data["choices"][0]["message"]["content"].strip().strip('"').strip("'")
            if translated and len(translated) > 1:
                return translated
    except Exception as exc:
        logger.debug("Title translation failed for '{}': {}", title, exc)
    return title


def translate_titles_batch(titles: list[str], batch_size: int = 10) -> list[str]:
    """Translate a batch of titles in a single LLM call. Returns list of translated titles.

    Falls back to original titles for any that fail to translate.
    """
    if not titles:
        return []

    results = list(titles)  # default to original

    # Process in sub-batches to avoid overly long prompts
    for start in range(0, len(titles), batch_size):
        batch = titles[start:start + batch_size]
        numbered = "\n".join(f"{i+1}. {t}" for i, t in enumerate(batch))
        try:
            with httpx.Client(timeout=TRANSLATE_TIMEOUT) as client:
                resp = client.post(
                    f"{settings.LLM_BASE_URL}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.LLM_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.LLM_MODEL,
                        "messages": [
                            {"role": "user", "content": BATCH_PROMPT.format(titles=numbered)}
                        ],
                        "temperature": 0.3,
                        "max_tokens": 500,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                reply = data["choices"][0]["message"]["content"].strip()

                # Try to parse as JSON array
                translated_list = json.loads(reply)
                if isinstance(translated_list, list) and len(translated_list) == len(batch):
                    for j, t in enumerate(translated_list):
                        if t and len(str(t).strip()) > 1:
                            results[start + j] = str(t).strip()
                else:
                    # Fallback: try line-by-line parsing
                    lines = [l.strip() for l in reply.splitlines() if l.strip()]
                    # Remove numbering if present (e.g. "1. xxx")
                    cleaned = []
                    for line in lines:
                        m = re.match(r'^\d+[\.\)、]\s*(.+)$', line)
                        cleaned.append(m.group(1) if m else line)
                    for j, t in enumerate(cleaned):
                        if j < len(batch) and t and len(t) > 1:
                            results[start + j] = t

        except Exception as exc:
            logger.debug("Batch translation failed for batch starting at {}: {}", start, exc)
            # Keep original titles for this batch (already in results)

    return results
