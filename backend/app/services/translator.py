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
