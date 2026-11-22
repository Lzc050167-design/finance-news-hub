"""OpenAI-compatible tool definitions for the News Agent."""

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_local_news",
            "description": (
                "Search public published AND archived local news across title, summary and full content. "
                "No implicit date restriction in the executor. For 最近/近期 (recent), service supplies days=7 "
                "unless the user requests another range. Always retain that range on every retry/tool call. "
                "Exact title/phrase first, then AND terms; "
                "OR-only matches are returned separately as related_candidates, NEVER as the target article. "
                "Read scope, match_mode and searched: tool errors are not empty search results. "
                "Returns article IDs, summaries, content excerpts, sources, dates, URLs and citation_index. "
                "Ranks relevance before explainable URL-domain quality and time within an expanded candidate pool. "
                "Duplicates retain source_attributions and duplicate_count; these are not independent confirmations. "
                "A report's existence or official domain does not independently verify its claims. "
                "Preserve requested dates and valid categories. "
                "For invalid_category inspect available_categories; an unfiltered retry must be disclosed."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "Full title or meaningful terms; literal SQL wildcard characters are escaped. Matches title > summary > content.",
                        "minLength": 1,
                        "maxLength": 1000,
                    },
                    "category": {
                        "type": "string",
                        "description": (
                            "Use a slug or name from get_news_sources.categories (the actual database list). "
                            "Do not guess slugs. Unknown values return invalid_category and available_categories."
                        ),
                        "minLength": 1,
                        "maxLength": 50,
                    },
                    "days": {
                        "type": "integer",
                        "description": "Preserve requested days; service supplies 7 for 最近/近期 without another range. Omitted means ALL dates. UTC window ends at now, excluding future articles. Uses published_at, falling back to collected_at.",
                        "minimum": 1,
                        "maximum": 36500,
                    },
                    "start_date": {
                        "type": "string",
                        "description": "Explicit inclusive UTC start date, YYYY-MM-DD. Intersects days if both supplied.",
                        "format": "date",
                    },
                    "end_date": {
                        "type": "string",
                        "description": "Explicit inclusive UTC end date, YYYY-MM-DD. Never infer a filter from a headline's wire-service dateline.",
                        "format": "date",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results to return (default: 10, max: 20)",
                        "minimum": 1,
                        "maximum": 20,
                        "default": 10,
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_latest_news",
            "description": (
                "Get the most recent published-only news headlines, optionally filtered by a database category. "
                "Archived, draft and hidden articles are excluded. This tool does not enforce a date window. "
                "For 最近/近期 or any requested time range, use search_local_news with the service-supplied days/date filters instead."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Slug or name from get_news_sources.categories; invalid values return available_categories.",
                        "minLength": 1,
                        "maxLength": 50,
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of headlines to return (default: 5, max: 15)",
                        "minimum": 1,
                        "maximum": 15,
                        "default": 5,
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_news_sources",
            "description": (
                "List enabled news sources with types and URLs, plus categories with actual database slugs and names. "
                "Use this when the user asks about data sources or where the news comes from."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web ONLY when a supported provider and API key are configured AND local material is "
                "insufficient or external checking is needed. Preserve the user's scope and all service-supplied "
                "time filters on every call; service supplies days=7 for 最近/近期 without another requested range. "
                "Returns status, searched, results, count, scope, source attribution and publication-date/quality metadata. "
                "Read scope exclusions: undated results are excluded when time-constrained; crawl dates are not publication dates. "
                "Snippets, media names and official domains do not independently verify claims. "
                "ok with count=0 means searched with no qualifying results; not_configured and tool_failed mean "
                "search was unavailable/unsuccessful, NOT that no report exists. Follow message/action, disclose limits, "
                "and never remove requested filters to manufacture evidence."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "The search query. Be specific and include financial terms. "
                            "Examples: 'Fed interest rate decision today', "
                            "'AAPL stock price', 'China GDP Q4 2026'"
                        ),
                        "minLength": 1,
                        "maxLength": 1000,
                    },
                    "days": {
                        "type": "integer",
                        "description": "Requested UTC lookback ending now. Service supplies 7 for 最近/近期 unless another range is requested; no implicit default in executor. Intersects explicit dates; never drop on retry.",
                        "minimum": 1,
                        "maximum": 36500,
                    },
                    "start_date": {
                        "type": "string",
                        "description": "Requested inclusive UTC start date, YYYY-MM-DD; intersects days. Preserve on all searches and retries.",
                        "format": "date",
                    },
                    "end_date": {
                        "type": "string",
                        "description": "Requested inclusive UTC end date, YYYY-MM-DD; intersects days. Do not infer from a headline's dateline.",
                        "format": "date",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of results to return (default: 5, max: 10)",
                        "minimum": 1,
                        "maximum": 10,
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
]
