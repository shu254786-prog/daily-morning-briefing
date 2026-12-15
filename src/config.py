"""Configuration, expanded multi-region data sources, market tickers, and runtime settings."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import timedelta, timezone
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv

# Load .env from project root if present (never overrides existing CI env vars)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

# Beijing Time (UTC+8) — timezone-fixed so Windows without tzdata never fails
BJT = timezone(timedelta(hours=8), name="CST")

# Standard browser-like User-Agent to avoid 403s from strict RSS servers
HTTP_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# =============================================================================
# 1. Expanded Global RSS & API Data Sources (7 Rich Intelligence Domains)
# =============================================================================

RSS_SOURCES: Dict[str, List[Dict[str, str]]] = {
    # 1. 国际政治 / 战争 / 全球重大突发（欧美 + 中东 + 国际组织 + 中文视角）
    "world": [
        {"name": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
        {"name": "Al Jazeera", "url": "https://www.aljazeera.com/xml/rss/all.xml"},
        {"name": "France 24", "url": "https://www.france24.com/en/rss"},
        {"name": "DW 德国之声", "url": "https://rss.dw.com/rdf/rss-en-world"},
        {"name": "NPR World", "url": "https://feeds.npr.org/1004/rss.xml"},
        {"name": "UN News", "url": "https://news.un.org/feed/subscribe/en/news/all/rss.xml"},
        {"name": "NYT World", "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"},
        {"name": "Foreign Policy", "url": "https://foreignpolicy.com/feed/"},
        {
            "name": "Google News 国际(中文)",
            "url": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        },
        {
            "name": "Google News World(EN)",
            "url": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en",
        },
    ],
    # 2. 中国与亚太焦点（东亚 / 东南亚 / 印度 / 澳洲 / 港澳台）
    "asia_china": [
        {"name": "BBC Asia", "url": "https://feeds.bbci.co.uk/news/world/asia/rss.xml"},
        {"name": "SCMP 南华早报", "url": "https://www.scmp.com/rss/91/feed"},
        {"name": "SCMP China", "url": "https://www.scmp.com/rss/4/feed"},
        {"name": "CNA 亚洲新闻台", "url": "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6511"},
        {"name": "The Diplomat", "url": "https://thediplomat.com/feed/"},
        {"name": "Japan Times", "url": "https://www.japantimes.co.jp/feed/"},
        {
            "name": "Google News 中国(中文)",
            "url": "https://news.google.com/rss/headlines/section/topic/NATION?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        },
    ],
    # 3. 地震与自然灾害（配合 USGS GeoJSON 实时地震接口）
    "disasters_rss": [
        {"name": "ReliefWeb 全球灾害速报", "url": "https://reliefweb.int/disasters/rss.xml"},
    ],
    # 4. 金融、宏观经济与商业（配合 yfinance 20 项行情）
    "finance": [
        {
            "name": "CNBC Markets",
            "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664",
        },
        {
            "name": "CNBC Top News",
            "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
        },
        {
            "name": "CNBC Economy",
            "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
        },
        {"name": "MarketWatch", "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"},
        {"name": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
        {"name": "WSJ Markets", "url": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml"},
        {"name": "FT World", "url": "https://www.ft.com/rss/home"},
        {
            "name": "Google News 财经(中文)",
            "url": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        },
        {
            "name": "Google News Business(EN)",
            "url": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
        },
    ],
    # 5. 科技、AI 与硬核工程（配合 Hacker News + arXiv + Hugging Face Daily Papers）
    "tech_ai": [
        {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/"},
        {"name": "TechCrunch", "url": "https://techcrunch.com/feed/"},
        {"name": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
        {"name": "MIT Tech Review", "url": "https://www.technologyreview.com/feed/"},
        {"name": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/index"},
        {"name": "Wired", "url": "https://www.wired.com/feed/rss"},
        {"name": "IEEE Spectrum", "url": "https://spectrum.ieee.org/feeds/feed.rss"},
        {"name": "少数派 SSPai", "url": "https://sspai.com/feed"},
        {"name": "IT之家", "url": "https://www.ithome.com/rss/"},
        {
            "name": "Google News 科技(中文)",
            "url": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        },
    ],
    # 6. 医学、生命科学与硬核科学
    "medicine": [
        {"name": "Nature", "url": "https://www.nature.com/nature.rss"},
        {"name": "Science Magazine", "url": "https://www.science.org/rss/news_current.xml"},
        {"name": "ScienceDaily Health", "url": "https://www.sciencedaily.com/rss/health_medicine.xml"},
        {"name": "WHO News", "url": "https://www.who.int/rss-feeds/news-english.xml"},
        {"name": "STAT News", "url": "https://www.statnews.com/feed/"},
        {"name": "The Lancet", "url": "https://www.thelancet.com/rssfeed/lancet_current.xml"},
        {"name": "NEJM", "url": "https://www.nejm.org/action/showFeed?jc=nejm&type=etoc&feed=rss"},
        {"name": "Medical Xpress", "url": "https://medicalxpress.com/rss-feed/"},
    ],
    # 7. 航天、能源与前沿探索
    "space_energy": [
        {"name": "NASA Breaking News", "url": "https://www.nasa.gov/rss/dyn/breaking_news.rss"},
        {"name": "SpaceNews", "url": "https://spacenews.com/feed/"},
        {"name": "Phys.org Science", "url": "https://phys.org/rss-feed/"},
        {"name": "CleanTechnica", "url": "https://cleantechnica.com/feed/"},
    ],
    # 8. 体育全视野（NBA / 足球 / 欧冠 / F1 / 综合体育）
    "sports": [
        {"name": "BBC Sport", "url": "https://feeds.bbci.co.uk/sport/rss.xml"},
        {"name": "BBC 足球", "url": "https://feeds.bbci.co.uk/sport/football/rss.xml"},
        {"name": "BBC 篮球/NBA", "url": "https://feeds.bbci.co.uk/sport/basketball/rss.xml"},
        {"name": "BBC F1赛车", "url": "https://feeds.bbci.co.uk/sport/formula1/rss.xml"},
        {"name": "Sky Sports", "url": "https://www.skysports.com/rss/12040"},
        {"name": "CBS Sports", "url": "https://www.cbssports.com/rss/headlines/"},
        {"name": "Yahoo Sports", "url": "https://sports.yahoo.com/rss/"},
        {
            "name": "Google News 体育(中文)",
            "url": "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        },
    ],
    # 9. 娱乐大瓜、明星绯闻八卦、影视与游戏潮流
    "entertainment": [
        {
            "name": "Google News 娱乐(中文)",
            "url": "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        },
        {"name": "Page Six 欧美八卦", "url": "https://pagesix.com/feed/"},
        {"name": "TMZ 娱乐突发", "url": "https://www.tmz.com/rss.xml"},
        {"name": "E! Online", "url": "https://www.eonline.com/syndication/feeds/rssfeeds/topstories.xml"},
        {"name": "Variety 好莱坞", "url": "https://variety.com/feed/"},
        {"name": "Hollywood Reporter", "url": "https://www.hollywoodreporter.com/feed/"},
        {"name": "BBC Entertainment", "url": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"},
        {"name": "IGN 游戏影视", "url": "https://feeds.feedburner.com/ign/all"},
    ],
}

# 国内实时热搜与吃瓜视频官方公开接口
TOUTIAO_HOT_URL = "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc"
BAIDU_HOT_URL = "https://top.baidu.com/api/board?platform=wise&tab=realtime"
BILIBILI_POPULAR_URL = "https://api.bilibili.com/x/web-interface/popular?ps=30&pn=1"
BILIBILI_HOTSEARCH_URL = "https://api.bilibili.com/x/web-interface/wbi/search/square?limit=20"

# USGS 24h M4.5+ Earthquakes GeoJSON Feed
USGS_EARTHQUAKE_URL = (
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
)

# Hacker News Firebase Official API
HN_TOP_STORIES_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL_TEMPLATE = "https://hacker-news.firebaseio.com/v0/item/{item_id}.json"

# arXiv AI / NLP / Robotics Latest Papers API
ARXIV_API_URL = (
    "https://export.arxiv.org/api/query?"
    "search_query=cat:cs.AI+OR+cat:cs.CL+OR+cat:cs.RO&sortBy=submittedDate&sortOrder=descending&max_results=16"
)

# Hugging Face Daily Papers Official API (free, curated top AI papers)
HF_DAILY_PAPERS_URL = "https://huggingface.co/api/daily_papers"

# =============================================================================
# 2. Expanded Global Financial Market Tickers (20 Core Indicators via yfinance)
# =============================================================================

MARKET_TICKERS: List[Dict[str, str]] = [
    # 美股
    {"symbol": "^GSPC", "name": "标普 500", "group": "美股", "unit": ""},
    {"symbol": "^IXIC", "name": "纳斯达克综合", "group": "美股", "unit": ""},
    {"symbol": "^DJI", "name": "道琼斯工业", "group": "美股", "unit": ""},
    {"symbol": "^VIX", "name": "恐慌指数 VIX", "group": "美股", "unit": ""},
    # 亚太
    {"symbol": "^HSI", "name": "恒生指数", "group": "亚太", "unit": ""},
    {"symbol": "000001.SS", "name": "上证指数", "group": "亚太", "unit": ""},
    {"symbol": "399001.SZ", "name": "深证成指", "group": "亚太", "unit": ""},
    {"symbol": "^N225", "name": "日经 225", "group": "亚太", "unit": ""},
    # 欧洲
    {"symbol": "^FTSE", "name": "英国富时 100", "group": "欧洲", "unit": ""},
    {"symbol": "^GDAXI", "name": "德国 DAX", "group": "欧洲", "unit": ""},
    # 大宗商品
    {"symbol": "GC=F", "name": "COMEX 黄金", "group": "大宗商品", "unit": "USD/oz"},
    {"symbol": "SI=F", "name": "COMEX 白银", "group": "大宗商品", "unit": "USD/oz"},
    {"symbol": "CL=F", "name": "WTI 原油", "group": "大宗商品", "unit": "USD/bbl"},
    {"symbol": "BZ=F", "name": "布伦特原油", "group": "大宗商品", "unit": "USD/bbl"},
    # 外汇与债市
    {"symbol": "DX-Y.NYB", "name": "美元指数 DXY", "group": "外汇债市", "unit": ""},
    {"symbol": "CNY=X", "name": "美元/人民币", "group": "外汇债市", "unit": ""},
    {"symbol": "JPY=X", "name": "美元/日元", "group": "外汇债市", "unit": ""},
    {"symbol": "^TNX", "name": "10年期美债收益率", "group": "外汇债市", "unit": "%"},
    # 加密资产
    {"symbol": "BTC-USD", "name": "比特币 (BTC)", "group": "加密", "unit": "USD"},
    {"symbol": "ETH-USD", "name": "以太坊 (ETH)", "group": "加密", "unit": "USD"},
]


# =============================================================================
# 3. Runtime Settings from Environment Variables
# =============================================================================


def _env_bool(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_float(key: str, default: float) -> float:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


@dataclass
class Settings:
    # LLM configuration
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "auto").strip().lower())
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip())
    gemini_fallback_models: List[str] = field(
        default_factory=lambda: [
            m.strip()
            for m in os.getenv(
                "GEMINI_FALLBACK_MODELS", "gemini-4-hydrogen,gemini-3.1-flash-lite"
            ).split(",")
            if m.strip()
        ]
    )

    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", "").strip())
    openai_base_url: str = field(default_factory=lambda: os.getenv("OPENAI_BASE_URL", "").strip())
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip())

    github_token: str = field(default_factory=lambda: os.getenv("GITHUB_TOKEN", "").strip())
    github_model: str = field(default_factory=lambda: os.getenv("GITHUB_MODEL", "openai/gpt-4.1-mini").strip())
    github_models_base_url: str = field(
        default_factory=lambda: os.getenv("GITHUB_MODELS_BASE_URL", "https://models.github.ai/inference").strip()
    )

    llm_fallback_raw: bool = field(default_factory=lambda: _env_bool("LLM_FALLBACK_RAW", True))

    # Web UI / GitHub Pages settings
    site_base_url: str = field(default_factory=lambda: os.getenv("SITE_BASE_URL", "").strip().rstrip("/"))
    site_output_dir: str = field(default_factory=lambda: os.getenv("SITE_OUTPUT_DIR", "docs").strip() or "docs")

    # Notification configuration
    notify_channels: List[str] = field(
        default_factory=lambda: [
            c.strip().lower()
            for c in os.getenv("NOTIFY_CHANNEL", "wecom_aibot").split(",")
            if c.strip()
        ]
    )
    wecom_aibot_id: str = field(default_factory=lambda: os.getenv("WECOM_AIBOT_ID", "").strip())
    wecom_aibot_secret: str = field(default_factory=lambda: os.getenv("WECOM_AIBOT_SECRET", "").strip())
    wecom_aibot_chatid: str = field(default_factory=lambda: os.getenv("WECOM_AIBOT_CHATID", "").strip())
    wecom_aibot_chat_type: int = field(default_factory=lambda: _env_int("WECOM_AIBOT_CHAT_TYPE", 1))
    wecom_aibot_ws_url: str = field(
        default_factory=lambda: os.getenv("WECOM_AIBOT_WS_URL", "wss://openws.work.weixin.qq.com").strip()
    )
    wecom_corp_id: str = field(default_factory=lambda: os.getenv("WECOM_CORP_ID", "").strip())
    wecom_agent_id: str = field(default_factory=lambda: os.getenv("WECOM_AGENT_ID", "").strip())
    wecom_secret: str = field(default_factory=lambda: os.getenv("WECOM_SECRET", "").strip())
    wecom_to_user: str = field(default_factory=lambda: os.getenv("WECOM_TO_USER", "@all").strip() or "@all")
    wecom_msg_type: str = field(default_factory=lambda: os.getenv("WECOM_MSG_TYPE", "text").strip().lower())
    wecom_api_base_url: str = field(
        default_factory=lambda: os.getenv("WECOM_API_BASE_URL", "https://qyapi.weixin.qq.com").strip().rstrip("/")
    )
    wecom_webhook_url: str = field(default_factory=lambda: os.getenv("WECOM_WEBHOOK_URL", "").strip())
    pushplus_token: str = field(default_factory=lambda: os.getenv("PUSHPLUS_TOKEN", "").strip())
    serverchan_key: str = field(default_factory=lambda: os.getenv("SERVERCHAN_KEY", "").strip())

    # Fetcher tuning
    lookback_hours: int = field(default_factory=lambda: _env_int("LOOKBACK_HOURS", 24))
    min_earthquake_mag: float = field(default_factory=lambda: _env_float("MIN_EARTHQUAKE_MAG", 4.5))
    request_timeout: int = field(default_factory=lambda: _env_int("REQUEST_TIMEOUT", 15))
    max_workers: int = field(default_factory=lambda: _env_int("FETCH_MAX_WORKERS", 10))


def load_settings() -> Settings:
    """Create a fresh Settings instance from the current environment."""
    return Settings()
