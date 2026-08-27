from typing import Optional

from app.core.logging import logger


class NewsClassifier:
    """Keyword-based news classifier that assigns a category slug to a
    news item based on its title and summary."""

    _RULES: list[tuple[str, list[str]]] = [
        (
            "ai",
            [
                "AI", "大模型", "芯片", "算力", "机器人", "GPT", "LLM",
                "深度学习", "machine learning", "artificial intelligence",
            ],
        ),
        (
            "stocks",
            [
                "A股", "港股", "美股", "上市公司", "股价", "IPO",
                "涨停", "跌停", "stock", "shares",
            ],
        ),
        (
            "funds",
            ["基金", "ETF", "公募", "私募", "fund"],
        ),
        (
            "bonds",
            ["国债", "企业债", "利率", "债券", "bond", "treasury", "yield"],
        ),
        (
            "forex",
            ["汇率", "外汇", "美元", "人民币", "forex", "currency", "exchange rate"],
        ),
        (
            "new-energy",
            ["电动车", "电池", "光伏", "储能", "新能源", "EV", "battery", "solar"],
        ),
        (
            "real-estate",
            ["楼市", "地产", "房贷", "住房", "房价", "real estate", "property", "housing"],
        ),
        (
            "macro-economy",
            [
                "GDP", "CPI", "利率", "央行", "通胀", "货币政策",
                "interest rate", "inflation", "Fed", "Federal Reserve",
            ],
        ),
        (
            "corporate",
            ["财报", "并购", "CEO", "管理层", "earnings", "acquisition", "revenue"],
        ),
        (
            "technology",
            [
                "科技", "互联网", "软件", "硬件",
                "tech", "software", "hardware", "Apple", "Google",
            ],
        ),
        (
            "global-finance",
            ["IMF", "World Bank", "BIS", "ECB", "国际", "global", "international"],
        ),
    ]

    @classmethod
    def classify(cls, title: str, summary: Optional[str] = None) -> Optional[str]:
        """Determine the category slug for a news item.

        The title and summary are concatenated and checked against each
        rule in priority order.  The first matching rule wins.  If no
        rule matches, ``"other"`` is returned.

        Args:
            title: News headline.
            summary: Optional news summary / description.

        Returns:
            A category slug string, or ``None`` when classification is
            not possible (should not happen since ``"other"`` is the
            fallback).
        """
        text = title or ""
        if summary:
            text = f"{text} {summary}"
        text_lower = text.lower()

        for slug, keywords in cls._RULES:
            for keyword in keywords:
                if keyword.lower() in text_lower:
                    logger.debug(
                        "Classified '{}' as '{}' (keyword: '{}')",
                        title[:60],
                        slug,
                        keyword,
                    )
                    return slug

        logger.debug("No keyword match for '{}', defaulting to 'other'", title[:60])
        return "other"
