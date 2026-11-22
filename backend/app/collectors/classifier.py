import re
from collections import defaultdict
from typing import Optional


class NewsClassifier:
    _RULES = (
        ("llm-products", 4, (
            "模型发布", "新模型", "大模型发布", "模型升级", "模型定价", "API定价",
            "模型能力", "上下文窗口", "model release", "new model", "model pricing",
            "context window", "foundation model", "language model", "语言模型",
            "模型评测", "模型评估", "AI模型",
        )),
        ("llm-products", 1, (
            "大模型", "LLM", "GPT", "ChatGPT", "Claude", "Gemini", "Llama",
            "OpenAI", "Anthropic", "DeepSeek", "通义千问", "文心", "Kimi",
            "Mistral", "Qwen", "月之暗面",
        )),
        ("compute-infra", 4, (
            "芯片", "算力", "GPU", "NPU", "TPU", "数据中心", "data center",
            "data centers", "datacenter", "semiconductor", "半导体", "AI服务器",
            "云计算", "cloud computing", "液冷", "智算", "超算", "H100", "H200",
            "B200", "Blackwell", "AI infrastructure", "AI基础设施",
            "AI工作站", "AI PC", "RTX",
        )),
        ("compute-infra", 1, ("NVIDIA", "AMD", "Intel", "英伟达")),
        ("ai-agent", 4, (
            "AI agent", "AI agents", "智能体", "AI应用", "企业AI", "AI assistant",
            "AI assistants", "copilot", "function calling", "tool use",
            "retrieval augmented generation", "retrieval-augmented generation",
            "model context protocol", "AI solution", "AI落地", "AI赋能",
            "AI搜索", "AI写作", "AI编程", "AI医疗", "AI教育", "AI金融", "AI法律",
            "AIGC", "AI生成", "Sora", "Midjourney", "Stable Diffusion",
            "医疗健康AI", "医疗健康 AI", "AI嗅觉",
        )),
        ("ai-agent", 2, ("RAG", "MCP")),
        ("embodied-ai", 4, (
            "机器人", "人形机器人", "具身智能", "embodied AI", "自动驾驶",
            "autonomous driving", "self-driving", "无人机", "drone", "drones",
            "robot", "robots", "robotics", "humanoid", "humanoids", "Tesla Bot",
            "宇树", "Unitree", "智元机器人", "Agibot",
        )),
        ("policy-regulation", 5, (
            "政策", "监管", "法规", "法案", "数据安全", "regulation", "regulations",
            "regulatory", "legislation", "compliance", "GDPR", "AI Act", "立法",
            "货币政策", "Federal Reserve", "美联储", "央行", "利率", "通胀",
            "interest rate", "interest rates", "inflation", "tariff", "tariffs", "关税",
            "出口管制", "export controls", "贸易政策", "制裁", "sanctions",
            "披露制度", "披露规则", "批复", "建设指引", "试点申报",
            "司法", "法治", "联邦通信委员会", "Federal Communications Commission",
        )),
        ("funding-ma", 5, (
            "融资", "并购", "IPO", "招股", "估值", "收购", "funding", "fundraising",
            "acquisition", "acquire", "acquires", "merger", "valuation", "Series A",
            "Series B", "venture capital", "风投", "财报", "earnings",
            "裁员", "layoff", "layoffs", "季度报告", "商业合作",
        )),
        ("funding-ma", 1, ("营收", "revenue")),
        ("open-source", 5, (
            "开源", "open source", "open-source", "open weights", "open-weights",
            "weight release", "模型权重", "开发者生态", "developer ecosystem",
        )),
        ("open-source", 1, ("GitHub", "Hugging Face", "SDK")),
    )
    _CASE_SENSITIVE = frozenset({"RAG", "MCP", "AMD"})
    _NEWSLETTER_PREFIX = re.compile(
        r"^this is today[’']s edition of the download,?\s*our weekday newsletter.*?"
        r"world of technology\.\s*", re.IGNORECASE,
    )

    @classmethod
    def _matches(cls, text: str, keyword: str) -> bool:
        # ASCII boundaries prevent Intel/intelligence, RAG/leverage and API/capital collisions.
        pattern = re.escape(keyword).replace(r"\ ", r"\s+")
        if keyword == "利率":
            pattern = r"(?<![毛净盈获纯红])" + pattern
        if keyword[0].isascii() and keyword[0].isalnum():
            pattern = r"(?<![A-Za-z0-9_])" + pattern
        if keyword[-1].isascii() and keyword[-1].isalnum():
            pattern += r"(?![A-Za-z0-9_])"
        flags = 0 if keyword in cls._CASE_SENSITIVE else re.IGNORECASE
        return re.search(pattern, text, flags) is not None

    @classmethod
    def classify(cls, title: str, summary: Optional[str] = None) -> str:
        title = title or ""
        summary = re.split(r"相关阅读\s*[：:]|相关推荐\s*[：:]", cls._NEWSLETTER_PREFIX.sub("", summary or ""), maxsplit=1)[0][:600]
        title_scores: dict[str, int] = defaultdict(int)
        summary_scores: dict[str, int] = defaultdict(int)
        strong_title: set[str] = set()
        first_title_hit: dict[str, int] = {}
        for slug, weight, keywords in cls._RULES:
            title_hits = sum(cls._matches(title, keyword) for keyword in keywords)
            summary_hits = sum(cls._matches(summary, keyword) for keyword in keywords)
            title_scores[slug] += weight * min(title_hits, 2)
            summary_scores[slug] += weight * min(summary_hits, 2)
            if title_hits and weight >= 4:
                strong_title.add(slug)
                positions = [title.casefold().find(keyword.casefold()) for keyword in keywords if cls._matches(title, keyword)]
                first_title_hit[slug] = min([first_title_hit.get(slug, len(title))] + [p for p in positions if p >= 0])

        candidates = strong_title or {
            slug for slug in title_scores
            if (title_scores[slug] and slug != "compute-infra") or (summary_scores[slug] >= 4 and slug != "funding-ma")
        }
        if not candidates:
            return "other"
        if strong_title:
            score = lambda slug: (title_scores[slug], -first_title_hit[slug], summary_scores[slug], slug)
        else:
            score = lambda slug: (2 * title_scores[slug] + summary_scores[slug], title_scores[slug], slug)
        winner = max(candidates, key=score)
        if winner == "ai-agent" and title_scores[winner] < 4 and summary_scores[winner] < 4:
            return "other"
        return winner
