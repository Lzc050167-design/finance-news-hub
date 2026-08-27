"""OpenAI-compatible tool definitions for the News Agent."""

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_local_news",
            "description": (
                "Search the local news database for financial news articles. "
                "Use this to find previously collected news by keyword, category, "
                "or date range. Returns matching headlines with summaries and sources."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "Search keyword to match against titles and summaries",
                    },
                    "category": {
                        "type": "string",
                        "description": (
                            "Category slug to filter by. Options: macro-economy, stocks, "
                            "funds, bonds, forex, new-energy, real-estate, ai, technology, "
                            "corporate, global-finance, other"
                        ),
                    },
                    "days": {
                        "type": "integer",
                        "description": "Number of recent days to search (default: 7)",
                        "default": 7,
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results to return (default: 10, max: 20)",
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
                "Get the most recent news headlines, optionally filtered by category "
                "or source. Use this when the user asks about the latest news or "
                "recent developments in a specific area."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Category slug to filter by",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of headlines to return (default: 5, max: 15)",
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
                "List all available news sources with their types and base URLs. "
                "Use this when the user asks about data sources or where the news comes from."
            ),
            "parameters": {
                "type": "object",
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
                "Search the web for real-time financial information, market data, "
                "or breaking news. Use this when the local database doesn't have "
                "the information the user needs, or when you need the most up-to-date "
                "market prices, economic indicators, or recent events. "
                "Returns search result snippets with titles, URLs, and descriptions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "The search query. Be specific and include financial terms. "
                            "Examples: 'Fed interest rate decision today', "
                            "'AAPL stock price', 'China GDP Q4 2025'"
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of results to return (default: 5, max: 10)",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
]
