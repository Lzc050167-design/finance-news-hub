"""RSS source definitions for Finance News Hub.

Priority levels:
- P0: Regulatory bodies & breaking news — fetch every 5-10 minutes
- P1: Major tech/AI media — fetch every 15-30 minutes
- P2: Financial media — fetch every 15-30 minutes
- P3: Deep analysis & niche sources — fetch every 1-3 hours
"""

RSS_SOURCES = [
    # ── P0: Regulatory bodies (5-10 min) ─────────────────────────
    {
        "name": "SEC Press Releases",
        "source_type": "RSS",
        "base_url": "https://www.sec.gov",
        "feed_url": "https://www.sec.gov/news/pressreleases.rss",
        "fetch_interval": 10,
        "enabled": True,
    },
    {
        "name": "Federal Reserve - All Press",
        "source_type": "RSS",
        "base_url": "https://www.federalreserve.gov",
        "feed_url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "fetch_interval": 10,
        "enabled": True,
    },
    # ── P1: Chinese tech/AI media (15-30 min) ─────────────────────
    {
        "name": "36氪",
        "source_type": "RSS",
        "base_url": "https://36kr.com",
        "feed_url": "https://36kr.com/feed",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "IT之家",
        "source_type": "RSS",
        "base_url": "https://www.ithome.com",
        "feed_url": "https://www.ithome.com/rss/",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "机器之心",
        "source_type": "RSS",
        "base_url": "https://www.jiqizhixin.com",
        "feed_url": "https://www.jiqizhixin.com/rss",
        "fetch_interval": 20,
        "enabled": True,
    },
    {
        "name": "量子位",
        "source_type": "RSS",
        "base_url": "https://www.qbitai.com",
        "feed_url": "https://www.qbitai.com/feed",
        "fetch_interval": 20,
        "enabled": True,
    },
    {
        "name": "AIbase",
        "source_type": "RSS",
        "base_url": "https://news.aibase.cn",
        "feed_url": "https://news.aibase.cn/rss",
        "fetch_interval": 20,
        "enabled": True,
    },
    {
        "name": "CSDN",
        "source_type": "RSS",
        "base_url": "https://blog.csdn.net",
        "feed_url": "https://blog.csdn.net/nav/ai",
        "fetch_interval": 30,
        "enabled": True,
    },
    {
        "name": "DOIT",
        "source_type": "RSS",
        "base_url": "https://www.doit.com.cn",
        "feed_url": "https://www.doit.com.cn/newsflash/",
        "fetch_interval": 30,
        "enabled": True,
    },
    {
        "name": "澎湃新闻-科技",
        "source_type": "RSS",
        "base_url": "https://www.thepaper.cn",
        "feed_url": "https://www.thepaper.cn/rss_newsDetail.jsp",
        "fetch_interval": 30,
        "enabled": True,
    },
    # ── P1b: Chinese media via RSSHub (15-30 min) ─────────────────
    {
        "name": "界面新闻",
        "source_type": "RSS",
        "base_url": "https://www.jiemian.com",
        "feed_url": "http://fnh-rsshub:1200/jiemian/list/4",
        "fetch_interval": 20,
        "enabled": False,  # RSSHub route returns 404 in current version
    },
    {
        "name": "财联社-电报",
        "source_type": "RSS",
        "base_url": "https://www.cls.cn",
        "feed_url": "http://fnh-rsshub:1200/cls/telegraph",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "凤凰网-科技",
        "source_type": "RSS",
        "base_url": "https://tech.ifeng.com",
        "feed_url": "http://fnh-rsshub:1200/ifeng/news",
        "fetch_interval": 20,
        "enabled": False,  # Duplicate of 凤凰网-综合 (same RSSHub route)
    },
    {
        "name": "腾讯新闻",
        "source_type": "RSS",
        "base_url": "https://news.qq.com",
        "feed_url": "http://fnh-rsshub:1200/qq/news",
        "fetch_interval": 30,
        "enabled": False,  # RSSHub route not available in current version
    },
    {
        "name": "科技日报",
        "source_type": "RSS",
        "base_url": "https://www.stdaily.com",
        "feed_url": "http://fnh-rsshub:1200/stdaily/digitalpaper",
        "fetch_interval": 30,
        "enabled": True,
    },
    # ── P1c: Chinese financial media via RSSHub (15-30 min) ───────
    {
        "name": "新浪财经-国内",
        "source_type": "RSS",
        "base_url": "https://finance.sina.com.cn",
        "feed_url": "http://fnh-rsshub:1200/sina/finance/china",
        "fetch_interval": 20,
        "enabled": True,
    },
    {
        "name": "凤凰网-综合",
        "source_type": "RSS",
        "base_url": "https://finance.ifeng.com",
        "feed_url": "http://fnh-rsshub:1200/ifeng/news",
        "fetch_interval": 20,
        "enabled": True,
    },
    {
        "name": "每日经济新闻",
        "source_type": "RSS",
        "base_url": "https://www.nbd.com.cn",
        "feed_url": "http://fnh-rsshub:1200/nbd/daily",
        "fetch_interval": 30,
        "enabled": False,  # RSSHub route returns 503 in current version
    },
    {
        "name": "经济日报",
        "source_type": "RSS",
        "base_url": "https://www.ce.cn",
        "feed_url": "http://fnh-rsshub:1200/ce.cn/topic/more",
        "fetch_interval": 30,
        "enabled": False,  # RSSHub route returns 404 in current version
    },
    # ── P1d: Government & industry (30 min) ───────────────────────
    {
        "name": "工信部-最新政策",
        "source_type": "RSS",
        "base_url": "https://www.miit.gov.cn",
        "feed_url": "http://fnh-rsshub:1200/gov/miit/zcwj",
        "fetch_interval": 30,
        "enabled": True,
    },
    {
        "name": "英伟达新闻",
        "source_type": "RSS",
        "base_url": "https://nvidianews.nvidia.com",
        "feed_url": "https://nvidianews.nvidia.com/releases.xml",
        "fetch_interval": 30,
        "enabled": True,
    },
    # ── P2: English tech/AI media (15-30 min) ─────────────────────
    {
        "name": "TechCrunch AI",
        "source_type": "RSS",
        "base_url": "https://techcrunch.com",
        "feed_url": "https://techcrunch.com/category/artificial-intelligence/feed/",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "The Verge",
        "source_type": "RSS",
        "base_url": "https://www.theverge.com",
        "feed_url": "https://www.theverge.com/rss/index.xml",
        "fetch_interval": 20,
        "enabled": True,
    },
    {
        "name": "Ars Technica",
        "source_type": "RSS",
        "base_url": "https://arstechnica.com",
        "feed_url": "https://feeds.arstechnica.com/arstechnica/index",
        "fetch_interval": 20,
        "enabled": True,
    },
    {
        "name": "MIT Technology Review",
        "source_type": "RSS",
        "base_url": "https://www.technologyreview.com",
        "feed_url": "https://www.technologyreview.com/feed/",
        "fetch_interval": 30,
        "enabled": True,
    },
    {
        "name": "Hacker News",
        "source_type": "RSS",
        "base_url": "https://news.ycombinator.com",
        "feed_url": "https://hnrss.org/frontpage",
        "fetch_interval": 10,
        "enabled": True,
    },
    {
        "name": "GitHub Trending",
        "source_type": "RSS",
        "base_url": "https://github.com",
        "feed_url": "http://fnh-rsshub:1200/github/trending/daily/any",
        "fetch_interval": 30,
        "enabled": False,  # RSSHub route returns 503 in current version
    },
    # ── P2b: English financial media (15-30 min) ──────────────────
    {
        "name": "CNBC Top News",
        "source_type": "RSS",
        "base_url": "https://www.cnbc.com",
        "feed_url": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "CNBC Technology",
        "source_type": "RSS",
        "base_url": "https://www.cnbc.com",
        "feed_url": "https://www.cnbc.com/id/19854910/device/rss/rss.html",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "MarketWatch Top Stories",
        "source_type": "RSS",
        "base_url": "https://www.marketwatch.com",
        "feed_url": "https://feeds.marketwatch.com/marketwatch/topstories/",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "Dow Jones Realtime Headlines",
        "source_type": "RSS",
        "base_url": "https://www.dowjones.com",
        "feed_url": "https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines",
        "fetch_interval": 10,
        "enabled": True,
    },
    {
        "name": "Seeking Alpha",
        "source_type": "RSS",
        "base_url": "https://seekingalpha.com",
        "feed_url": "https://seekingalpha.com/market_currents.xml",
        "fetch_interval": 20,
        "enabled": True,
    },
]
