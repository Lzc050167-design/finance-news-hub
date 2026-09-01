from typing import Optional

from app.core.logging import logger


class NewsClassifier:
    """Keyword-based news classifier that assigns a category slug to a
    news item based on its title and summary.

    Categories follow the monthly AI industry report structure:
    00 monthly-highlights  (editorial curation, not auto-classified)
    01 llm-products
    02 compute-infra
    03 ai-agent
    04 embodied-ai
    05 policy-regulation
    06 funding-ma
    07 open-source
    other                  (fallback)
    """

    _RULES: list[tuple[str, list[str]]] = [
        # 01 — 大模型与产品发布
        (
            "llm-products",
            [
                "大模型", "GPT", "LLM", "语言模型", "foundation model",
                "Claude", "Gemini", "Llama", "ChatGPT", "模型发布",
                "model release", "product launch", "产品发布",
                "OpenAI", "Anthropic", "Google DeepMind", "Meta AI",
                "DeepSeek", "通义", "文心", "Kimi", "月之暗面",
                "模型能力", "benchmark", "评测", "定价", "pricing",
                "API调用", "token", "上下文窗口", "context window",
            ],
        ),
        # 02 — 算力芯片与基础设施
        (
            "compute-infra",
            [
                "芯片", "算力", "GPU", "NPU", "TPU", "数据中心",
                "data center", "cloud computing", "云计算", "服务器",
                "NVIDIA", "AMD", "Intel", "semiconductor", "半导体",
                "H100", "H200", "B200", "Blackwell", "算力集群",
                "自研芯片", "国产替代", "智算", "超算",
                "算力租赁", "算力资本", "IDC", "液冷",
            ],
        ),
        # 03 — AI Agent与行业应用
        (
            "ai-agent",
            [
                "Agent", "智能体", "AI应用", "行业应用", "企业AI",
                "AI assistant", "copilot", "automation", "自动化",
                "RAG", "function calling", "tool use", "MCP",
                "AI solution", "AI落地", "AI赋能",
                "AI搜索", "AI写作", "AI编程", "AI医疗", "AI教育",
                "AI金融", "AI法律", "AIGC", "AI生成",
                "Sora", "Midjourney", "Stable Diffusion",
                "科技", "互联网", "软件", "硬件",
                "tech", "software", "hardware",
            ],
        ),
        # 04 — 具身智能与机器人
        (
            "embodied-ai",
            [
                "机器人", "人形机器人", "具身智能", "embodied",
                "自动驾驶", "autonomous driving", "无人机", "drone",
                "robotics", "humanoid", "Figure", "Tesla Bot", "Optimus",
                "宇树", "Unitree", "智元", "Agibot",
            ],
        ),
        # 05 — 政策监管与标准
        (
            "policy-regulation",
            [
                "政策", "监管", "法规", "伦理", "数据安全",
                "regulation", "policy", "compliance", "GDPR", "AI Act",
                "立法", "治理", "governance", "safety", "alignment",
                "安全红线", "备案", "审查",
                "SEC", "Federal Reserve", "央行", "Fed",
                "GDP", "CPI", "利率", "通胀", "货币政策",
                "interest rate", "inflation", "tariff", "关税",
                "贸易", "trade", "geopolitical", "地缘",
            ],
        ),
        # 06 — 融资并购与商业动态
        (
            "funding-ma",
            [
                "融资", "并购", "投资", "IPO", "估值", "收购",
                "funding", "acquisition", "merger", "valuation",
                "Series A", "Series B", "venture capital", "风投",
                "startup", "创业", "商业合作", "partnership",
                "财报", "earnings", "revenue", "quarterly", "季度报告",
                "CEO", "管理层", "executive", "高管",
                "裁员", "layoff", "战略", "strategic",
            ],
        ),
        # 07 — 开源与开发者生态
        (
            "open-source",
            [
                "开源", "GitHub", "开发者", "open source", "Hugging Face",
                "community", "社区", "framework", "框架", "SDK",
                "API", "developer", "模型开源", "weight release",
                "Mistral", "Qwen", "Yi", "百川",
            ],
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
