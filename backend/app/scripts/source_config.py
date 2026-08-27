"""RSS source definitions for Finance News Hub.

Priority levels:
- P0: SEC, Federal Reserve, ECB — fetch every 5-10 minutes
- P1: BIS — fetch every 15-30 minutes
- P2: FT, DJ/WSJ — fetch every 10-20 minutes
- P2b: CNBC, MarketWatch, Nasdaq, Seeking Alpha — fetch every 10-20 minutes
- P3: Deep analysis media — fetch every 1-3 hours
"""

RSS_SOURCES = [
    # P0 — Regulatory bodies (5-10 min)
    {
        "name": "SEC Press Releases",
        "source_type": "RSS",
        "base_url": "https://www.sec.gov",
        "feed_url": "https://www.sec.gov/news/pressreleases.rss",
        "fetch_interval": 10,
        "enabled": True,
    },
    {
        "name": "SEC EDGAR Current",
        "source_type": "RSS",
        "base_url": "https://www.sec.gov",
        "feed_url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&output=atom",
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
    {
        "name": "Federal Reserve - Monetary Policy",
        "source_type": "RSS",
        "base_url": "https://www.federalreserve.gov",
        "feed_url": "https://www.federalreserve.gov/feeds/press_monetary.xml",
        "fetch_interval": 10,
        "enabled": True,
    },
    {
        "name": "Federal Reserve - Speeches",
        "source_type": "RSS",
        "base_url": "https://www.federalreserve.gov",
        "feed_url": "https://www.federalreserve.gov/feeds/speeches.xml",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "ECB Press",
        "source_type": "RSS",
        "base_url": "https://www.ecb.europa.eu",
        "feed_url": "https://www.ecb.europa.eu/rss/press.html",
        "fetch_interval": 10,
        "enabled": True,
    },
    # P1 — International banks (15-30 min)
    {
        "name": "BIS Press Releases",
        "source_type": "RSS",
        "base_url": "https://www.bis.org",
        "feed_url": "https://www.bis.org/doclist/all_pressrels.rss",
        "fetch_interval": 30,
        "enabled": True,
    },
    {
        "name": "BIS Speeches",
        "source_type": "RSS",
        "base_url": "https://www.bis.org",
        "feed_url": "https://www.bis.org/doclist/cbspeeches.rss",
        "fetch_interval": 30,
        "enabled": True,
    },
    # P2 — Financial media (10-20 min)
    {
        "name": "Financial Times",
        "source_type": "RSS",
        "base_url": "https://www.ft.com",
        "feed_url": "https://www.ft.com/rss/home",
        "fetch_interval": 15,
        "enabled": False,  # Timeout from China server
    },
    {
        "name": "Dow Jones Markets",
        "source_type": "RSS",
        "base_url": "https://www.wsj.com",
        "feed_url": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml",
        "fetch_interval": 15,
        "enabled": True,
    },
    # P2b — Major financial media (10-15 min)
    {
        "name": "CNBC Top News",
        "source_type": "RSS",
        "base_url": "https://www.cnbc.com",
        "feed_url": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
        "fetch_interval": 15,
        "enabled": True,
    },
    {
        "name": "CNBC Economy",
        "source_type": "RSS",
        "base_url": "https://www.cnbc.com",
        "feed_url": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
        "fetch_interval": 15,
        "enabled": False,  # Timeout from China server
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
        "name": "MarketWatch Markets",
        "source_type": "RSS",
        "base_url": "https://www.marketwatch.com",
        "feed_url": "https://feeds.marketwatch.com/marketwatch/marketpulse/",
        "fetch_interval": 10,
        "enabled": True,
    },
    {
        "name": "Nasdaq Markets",
        "source_type": "RSS",
        "base_url": "https://www.nasdaq.com",
        "feed_url": "https://www.nasdaq.com/feed/rssoutbound?category=Markets",
        "fetch_interval": 15,
        "enabled": False,  # Connection fails from China server
    },
    {
        "name": "Seeking Alpha",
        "source_type": "RSS",
        "base_url": "https://seekingalpha.com",
        "feed_url": "https://seekingalpha.com/market_currents.xml",
        "fetch_interval": 20,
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
]
