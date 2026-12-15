"""Configuration, data sources, market tickers, and runtime settings."""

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
# 1. RSS & API Data Sources (5 Categories)
# =============================================================================

RSS_SOURCES: Dict[str, List[Dict[str, str]]] = {
    "world": [
        {"name": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
        {"name": "Al Jazeera", "url": "https://www.aljazeera.com/xml/rss/all.xml"},
        {"name": "France 24 World", "url": "https://www.france24.com/en/rss"},
        {"name": "NPR World", "url": "https://feeds.npr.org/1004/rss.xml"},
        {"name": "UN News", "url": "https://news.un.org/feed/subscribe/en/news/all/rss.xml"},
        {"name": "NYT World", "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"},
        {
            "name": "Google News 国际(中文)",
            "url": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
        },
    ],
    "disasters_rss": [
        {"name": "ReliefWeb 全球灾害速报", "url": "https://reliefweb.int/disasters/rss.xml"},
    ],
    "tech_ai": [
        {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/"},
        {"name": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
        {"name": "MIT Tech Review", "url": "https://www.technologyreview.com/feed/"},
        {"name": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/index"},
    ],
    "medicine": [
        {"name": "Nature", "url": "https://www.nature.com/nature.rss"},
        {"name": "ScienceDaily Health", "url": "https://www.sciencedaily.com/rss/health_medicine.xml"},
        {"name": "WHO News", "url": "https://www.who.int/rss-feeds/news-english.xml"},
        {"name": "STAT News", "url": "https://www.statnews.com/feed/"},
        {"name": "The Lancet", "url": "https://www.thelancet.com/rssfeed/lancet_current.xml"},
        {"name": "NEJM", "url": "https://www.nejm.org/action/showFeed?jc=nejm&type=etoc&feed=rss"},
    ],
    "finance": [
        {
            "name": "CNBC Markets",
            "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664",
        },
        {
            "name": "CNBC Top News",
            "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
        },
        {"name": "MarketWatch", "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"},
        {
            "name": "Google News Business",
            "url": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
        },
        {"name": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
    ],
}

# USGS 24h M4.5+ Earthquakes GeoJSON Feed
USGS_EARTHQUAKE_URL = (
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
)

# Hacker News Firebase Official API
HN_TOP_STORIES_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL_TEMPLATE = "https://hacker-news.firebaseio.com/v0/item/{item_id}.json"

# arXiv AI / NLP Latest Papers API
ARXIV_API_URL = (
    "https://export.arxiv.org/api/query?"
    "search_query=cat:cs.AI+OR+cat:cs.CL&sortBy=submittedDate&sortOrder=descending&max_results=12"
)

# =============================================================================
# 2. Global Financial Market Tickers (yfinance)
# =============================================================================

MARKET_TICKERS: List[Dict[str, str]] = [
    {"symbol": "^GSPC", "name": "标普 500", "group": "美股", "unit": ""},
    {"symbol": "^IXIC", "name": "纳斯达克综合", "group": "美股", "unit": ""},
    {"symbol": "^DJI", "name": "道琼斯工业", "group": "美股", "unit": ""},
    {"symbol": "^HSI", "name": "恒生指数", "group": "亚太", "unit": ""},
    {"symbol": "000001.SS", "name": "上证指数", "group": "亚太", "unit": ""},
    {"symbol": "399001.SZ", "name": "深证成指", "group": "亚太", "unit": ""},
    {"symbol": "GC=F", "name": "COMEX 黄金", "group": "大宗商品", "unit": "USD/oz"},
    {"symbol": "CL=F", "name": "WTI 原油", "group": "大宗商品", "unit": "USD/bbl"},
    {"symbol": "CNY=X", "name": "美元/人民币", "group": "外汇", "unit": ""},
    {"symbol": "BTC-USD", "name": "比特币 (BTC)", "group": "加密", "unit": "USD"},
    {"symbol": "^TNX", "name": "10年期美债收益率", "group": "债市", "unit": "%"},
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
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-4-hydrogen").strip())
    gemini_fallback_models: List[str] = field(
        default_factory=lambda: [
            m.strip()
            for m in os.getenv(
                "GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite"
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
    max_workers: int = field(default_factory=lambda: _env_int("FETCH_MAX_WORKERS", 12))


def load_settings() -> Settings:
    """Create a fresh Settings instance from the current environment."""
    return Settings()
