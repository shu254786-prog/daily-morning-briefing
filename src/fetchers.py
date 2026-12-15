"""Concurrent multi-source data fetcher and sanitizer for the Global Morning Briefing."""

from __future__ import annotations

import calendar
import html
import logging
import os
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import certifi
import feedparser
import requests


def _ensure_ascii_ca_bundle() -> None:
    """Fix libcurl/curl_cffi error (77) on Windows when the virtualenv path contains non-ASCII characters."""
    try:
        ca_path = certifi.where()
        try:
            ca_path.encode("ascii")
            return
        except UnicodeEncodeError:
            pass

        tmp_dir = tempfile.gettempdir()
        try:
            tmp_dir.encode("ascii")
        except UnicodeEncodeError:
            return

        ascii_ca = Path(tmp_dir) / "morning_briefing_cacert.pem"
        if not ascii_ca.exists() or ascii_ca.stat().st_size != Path(ca_path).stat().st_size:
            shutil.copyfile(ca_path, ascii_ca)
        os.environ.setdefault("CURL_CA_BUNDLE", str(ascii_ca))
        os.environ.setdefault("SSL_CERT_FILE", str(ascii_ca))
    except Exception:
        pass


_ensure_ascii_ca_bundle()
import yfinance as yf  # noqa: E402

from .config import (  # noqa: E402
    ARXIV_API_URL,
    BAIDU_HOT_URL,
    BILIBILI_HOTSEARCH_URL,
    BILIBILI_POPULAR_URL,
    BJT,
    HF_DAILY_PAPERS_URL,
    HN_ITEM_URL_TEMPLATE,
    HN_TOP_STORIES_URL,
    HTTP_USER_AGENT,
    MARKET_TICKERS,
    RSS_SOURCES,
    TOUTIAO_HOT_URL,
    USGS_EARTHQUAKE_URL,
    Settings,
)

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


@dataclass
class NewsItem:
    source: str
    title: str
    link: str
    published_bjt: str
    summary: str = ""
    timestamp_utc: float = 0.0
    category: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EarthquakeItem:
    magnitude: float
    place: str
    depth_km: Optional[float]
    tsunami_alert: bool
    time_bjt: str
    link: str
    timestamp_utc: float
    lat: Optional[float] = None
    lon: Optional[float] = None


@dataclass
class MarketQuote:
    symbol: str
    name: str
    group: str
    price: float
    change: float
    change_pct: float
    trade_date: str
    unit: str = ""


@dataclass
class BriefingData:
    generated_at_bjt: str
    date_bjt: str
    lookback_hours: int
    world_news: List[NewsItem] = field(default_factory=list)
    asia_china_news: List[NewsItem] = field(default_factory=list)
    earthquakes: List[EarthquakeItem] = field(default_factory=list)
    disaster_alerts: List[NewsItem] = field(default_factory=list)
    tech_news: List[NewsItem] = field(default_factory=list)
    hn_stories: List[NewsItem] = field(default_factory=list)
    arxiv_papers: List[NewsItem] = field(default_factory=list)
    hf_papers: List[NewsItem] = field(default_factory=list)
    medicine_news: List[NewsItem] = field(default_factory=list)
    space_energy_news: List[NewsItem] = field(default_factory=list)
    sports_news: List[NewsItem] = field(default_factory=list)
    entertainment_news: List[NewsItem] = field(default_factory=list)
    hot_trends: List[NewsItem] = field(default_factory=list)
    bilibili_videos: List[NewsItem] = field(default_factory=list)
    finance_news: List[NewsItem] = field(default_factory=list)
    market_quotes: List[MarketQuote] = field(default_factory=list)
    source_stats: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _clean_text(raw: Optional[str], max_len: int = 240) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = _HTML_TAG_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def _normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", title.lower())


def _deduplicate_items(items: List[NewsItem], max_items: int) -> List[NewsItem]:
    seen_titles = set()
    seen_links = set()
    result: List[NewsItem] = []

    sorted_items = sorted(items, key=lambda x: x.timestamp_utc, reverse=True)
    for item in sorted_items:
        norm = _normalize_title(item.title)
        if not norm or norm in seen_titles:
            continue
        if item.link and item.link in seen_links:
            continue
        seen_titles.add(norm)
        if item.link:
            seen_links.add(item.link)
        result.append(item)
        if len(result) >= max_items:
            break
    return result


def _parse_entry_time(entry: Any) -> Optional[datetime]:
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        struct_time = getattr(entry, attr, None)
        if struct_time:
            try:
                ts = calendar.timegm(struct_time)
                return datetime.fromtimestamp(ts, tz=timezone.utc)
            except (TypeError, ValueError, OverflowError):
                continue
    return None


def _http_get(url: str, timeout: int) -> requests.Response:
    headers = {
        "User-Agent": HTTP_USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, application/json, text/xml, */*",
    }
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return resp


def _fetch_single_rss(
    source_name: str,
    url: str,
    category: str,
    cutoff_utc: datetime,
    timeout: int,
    max_per_source: int = 10,
    allow_undated: bool = False,
) -> Tuple[str, List[NewsItem], Optional[str]]:
    try:
        resp = _http_get(url, timeout=timeout)
        feed = feedparser.parse(resp.content)
        if feed.bozo and not feed.entries:
            raise ValueError(f"RSS parse error: {feed.bozo_exception}")

        items: List[NewsItem] = []
        for entry in feed.entries:
            title = _clean_text(getattr(entry, "title", ""), max_len=200)
            if not title:
                continue

            pub_dt = _parse_entry_time(entry)
            if pub_dt is not None:
                if pub_dt < cutoff_utc:
                    continue
                pub_bjt = pub_dt.astimezone(BJT).strftime("%m-%d %H:%M")
                ts_utc = pub_dt.timestamp()
            else:
                if not allow_undated:
                    continue
                pub_bjt = "近期"
                ts_utc = 0.0

            link = (getattr(entry, "link", "") or "").strip()
            raw_summary = getattr(entry, "summary", "") or getattr(entry, "description", "")
            summary = _clean_text(raw_summary, max_len=240)

            items.append(
                NewsItem(
                    source=source_name,
                    title=title,
                    link=link,
                    published_bjt=pub_bjt,
                    summary=summary,
                    timestamp_utc=ts_utc,
                    category=category,
                )
            )
            if len(items) >= max_per_source:
                break

        return source_name, items, None
    except Exception as exc:
        logger.warning("RSS fetch failed [%s]: %s", source_name, exc)
        return source_name, [], str(exc)


def _fetch_usgs_earthquakes(
    cutoff_utc: datetime,
    min_mag: float,
    timeout: int,
) -> Tuple[List[EarthquakeItem], Optional[str]]:
    try:
        resp = _http_get(USGS_EARTHQUAKE_URL, timeout=timeout)
        payload = resp.json()
        quakes: List[EarthquakeItem] = []

        for feat in payload.get("features", []):
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []

            mag = props.get("mag")
            time_ms = props.get("time")
            if mag is None or time_ms is None:
                continue
            if float(mag) < min_mag:
                continue

            dt_utc = datetime.fromtimestamp(time_ms / 1000.0, tz=timezone.utc)
            if dt_utc < cutoff_utc:
                continue

            lon = round(float(coords[0]), 2) if len(coords) >= 1 and coords[0] is not None else None
            lat = round(float(coords[1]), 2) if len(coords) >= 2 and coords[1] is not None else None
            depth_km = round(float(coords[2]), 1) if len(coords) >= 3 and coords[2] is not None else None
            quakes.append(
                EarthquakeItem(
                    magnitude=round(float(mag), 1),
                    place=str(props.get("place") or "Unknown location"),
                    depth_km=depth_km,
                    tsunami_alert=bool(props.get("tsunami", 0)),
                    time_bjt=dt_utc.astimezone(BJT).strftime("%m-%d %H:%M"),
                    link=str(props.get("url") or ""),
                    timestamp_utc=dt_utc.timestamp(),
                    lat=lat,
                    lon=lon,
                )
            )

        quakes.sort(key=lambda q: (q.magnitude, q.timestamp_utc), reverse=True)
        return quakes[:20], None
    except Exception as exc:
        logger.warning("USGS earthquake fetch failed: %s", exc)
        return [], str(exc)


def _fetch_hacker_news(
    cutoff_utc: datetime,
    timeout: int,
    max_items: int = 16,
) -> Tuple[List[NewsItem], Optional[str]]:
    try:
        ids_resp = _http_get(HN_TOP_STORIES_URL, timeout=timeout)
        story_ids = ids_resp.json()[:45]

        def _get_item(sid: int) -> Optional[Dict[str, Any]]:
            try:
                r = _http_get(HN_ITEM_URL_TEMPLATE.format(item_id=sid), timeout=timeout)
                return r.json()
            except Exception:
                return None

        raw_stories: List[Dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=12) as pool:
            for item in pool.map(_get_item, story_ids):
                if item and item.get("type") == "story" and not item.get("dead") and not item.get("deleted"):
                    raw_stories.append(item)

        items: List[NewsItem] = []
        for s in raw_stories:
            ts = s.get("time")
            if not ts:
                continue
            dt_utc = datetime.fromtimestamp(ts, tz=timezone.utc)
            if dt_utc < cutoff_utc:
                continue

            score = int(s.get("score") or 0)
            comments = int(s.get("descendants") or 0)
            title = _clean_text(s.get("title", ""), max_len=180)
            if not title:
                continue
            url = s.get("url") or f"https://news.ycombinator.com/item?id={s.get('id')}"

            items.append(
                NewsItem(
                    source="Hacker News",
                    title=title,
                    link=url,
                    published_bjt=dt_utc.astimezone(BJT).strftime("%m-%d %H:%M"),
                    summary=f"热度 {score} 分 · {comments} 条讨论",
                    timestamp_utc=dt_utc.timestamp(),
                    category="tech_ai",
                    extra={"score": score, "comments": comments},
                )
            )

        items.sort(key=lambda x: x.extra.get("score", 0), reverse=True)
        return items[:max_items], None
    except Exception as exc:
        logger.warning("Hacker News fetch failed: %s", exc)
        return [], str(exc)


def _fetch_arxiv(
    now_utc: datetime,
    timeout: int,
    max_items: int = 10,
) -> Tuple[List[NewsItem], Optional[str]]:
    cutoff = now_utc - timedelta(hours=96)
    try:
        resp = _http_get(ARXIV_API_URL, timeout=timeout)
        feed = feedparser.parse(resp.content)
        items: List[NewsItem] = []

        for entry in feed.entries:
            title = _clean_text(getattr(entry, "title", ""), max_len=200)
            if not title:
                continue
            pub_dt = _parse_entry_time(entry)
            if pub_dt and pub_dt < cutoff:
                continue

            pub_bjt = pub_dt.astimezone(BJT).strftime("%m-%d %H:%M") if pub_dt else "近期"
            ts_utc = pub_dt.timestamp() if pub_dt else 0.0
            summary = _clean_text(getattr(entry, "summary", ""), max_len=240)
            link = (getattr(entry, "link", "") or "").strip()

            items.append(
                NewsItem(
                    source="arXiv (AI/NLP/机器人)",
                    title=title,
                    link=link,
                    published_bjt=pub_bjt,
                    summary=summary,
                    timestamp_utc=ts_utc,
                    category="tech_ai",
                )
            )
            if len(items) >= max_items:
                break

        return items, None
    except Exception as exc:
        logger.warning("arXiv fetch failed: %s", exc)
        return [], str(exc)


def _fetch_hf_daily_papers(
    timeout: int,
    max_items: int = 8,
) -> Tuple[List[NewsItem], Optional[str]]:
    try:
        resp = _http_get(HF_DAILY_PAPERS_URL, timeout=timeout)
        rows = resp.json()
        if not isinstance(rows, list):
            return [], "Unexpected HF Daily Papers payload"

        items: List[NewsItem] = []
        for row in rows:
            paper = row.get("paper") or {}
            pid = paper.get("id") or ""
            title = _clean_text(row.get("title") or paper.get("title") or "", max_len=200)
            if not title:
                continue
            upvotes = int(paper.get("upvotes") or 0)
            summary = _clean_text(row.get("summary") or paper.get("summary") or "", max_len=240)
            pub_raw = row.get("publishedAt") or paper.get("publishedAt") or ""
            pub_bjt = pub_raw[5:16].replace("T", " ") if len(pub_raw) >= 16 else "近期"
            link = f"https://huggingface.co/papers/{pid}" if pid else "https://huggingface.co/papers"

            items.append(
                NewsItem(
                    source=f"Hugging Face Papers (▲{upvotes})",
                    title=title,
                    link=link,
                    published_bjt=pub_bjt,
                    summary=summary,
                    timestamp_utc=0.0,
                    category="tech_ai",
                    extra={"upvotes": upvotes},
                )
            )
        items.sort(key=lambda x: x.extra.get("upvotes", 0), reverse=True)
        return items[:max_items], None
    except Exception as exc:
        logger.warning("Hugging Face Daily Papers fetch failed: %s", exc)
        return [], str(exc)


def _format_views(num: int) -> str:
    if num >= 10000:
        return f"{num / 10000:.1f}万"
    return str(num)


def _fetch_toutiao_hot(timeout: int, max_items: int = 28) -> Tuple[List[NewsItem], Optional[str]]:
    try:
        resp = _http_get(TOUTIAO_HOT_URL, timeout=timeout)
        rows = resp.json().get("data") or []
        items: List[NewsItem] = []
        now_str = datetime.now(BJT).strftime("%m-%d %H:%M")
        for idx, row in enumerate(rows[:max_items], 1):
            title = _clean_text(row.get("Title", ""), max_len=160)
            if not title:
                continue
            hot_val = int(row.get("HotValue") or 0)
            cats = row.get("InterestCategory") or []
            label = row.get("LabelDesc") or (cats[0] if cats else "热榜")
            link = (row.get("Url") or "").strip()
            items.append(
                NewsItem(
                    source="今日头条热榜",
                    title=title,
                    link=link,
                    published_bjt=now_str,
                    summary=f"全网热度 {_format_views(hot_val)} · 标签：{label}",
                    timestamp_utc=float(max_items - idx),
                    category="hot_trends",
                    extra={"rank": idx, "hot": hot_val, "tag": label, "cats": cats},
                )
            )
        return items, None
    except Exception as exc:
        logger.warning("Toutiao hot board fetch failed: %s", exc)
        return [], str(exc)


def _fetch_baidu_hot(timeout: int, max_items: int = 20) -> Tuple[List[NewsItem], Optional[str]]:
    try:
        resp = _http_get(BAIDU_HOT_URL, timeout=timeout)
        cards = (resp.json().get("data") or {}).get("cards") or []
        content = (cards[0].get("content") or []) if cards else []
        if content and isinstance(content[0], dict) and "content" in content[0]:
            rows = content[0].get("content") or []
        else:
            rows = content

        items: List[NewsItem] = []
        now_str = datetime.now(BJT).strftime("%m-%d %H:%M")
        for idx, row in enumerate(rows[:max_items], 1):
            word = _clean_text(row.get("word") or row.get("query") or "", max_len=140)
            if not word:
                continue
            desc = _clean_text(row.get("desc", ""), max_len=180)
            link = (row.get("url") or row.get("appUrl") or f"https://www.baidu.com/s?wd={quote(word)}").strip()
            hot_score = int(row.get("hotScore") or 0)
            items.append(
                NewsItem(
                    source="百度热搜",
                    title=word,
                    link=link,
                    published_bjt=now_str,
                    summary=desc or (f"热度 {_format_views(hot_score)}" if hot_score else "实时热搜"),
                    timestamp_utc=float(max_items - idx),
                    category="hot_trends",
                    extra={"rank": idx, "hot": hot_score},
                )
            )
        return items, None
    except Exception as exc:
        logger.warning("Baidu hot search fetch failed: %s", exc)
        return [], str(exc)


def _fetch_bilibili_popular(timeout: int, max_items: int = 24) -> Tuple[List[NewsItem], Optional[str]]:
    try:
        resp = _http_get(BILIBILI_POPULAR_URL, timeout=timeout)
        rows = (resp.json().get("data") or {}).get("list") or []
        items: List[NewsItem] = []
        for row in rows[:max_items]:
            title = _clean_text(row.get("title", ""), max_len=160)
            bvid = row.get("bvid") or ""
            if not title or not bvid:
                continue
            tname = row.get("tname") or "热门"
            owner = (row.get("owner") or {}).get("name") or "UP主"
            stat = row.get("stat") or {}
            views = int(stat.get("view") or 0)
            danmaku = int(stat.get("danmaku") or 0)
            pubdate = row.get("pubdate")
            pub_bjt = (
                datetime.fromtimestamp(pubdate, tz=timezone.utc).astimezone(BJT).strftime("%m-%d %H:%M")
                if pubdate
                else "热门"
            )
            desc = _clean_text(row.get("desc") or (row.get("rcmd_reason") or {}).get("content") or "", max_len=160)
            items.append(
                NewsItem(
                    source=f"B站 · {tname}",
                    title=title,
                    link=f"https://www.bilibili.com/video/{bvid}",
                    published_bjt=pub_bjt,
                    summary=f"UP主: {owner} · 播放 {_format_views(views)} · 弹幕 {_format_views(danmaku)}" + (f" | {desc}" if desc else ""),
                    timestamp_utc=float(pubdate or 0),
                    category="bilibili_videos",
                    extra={
                        "bvid": bvid,
                        "tname": tname,
                        "owner": owner,
                        "views": views,
                        "views_str": _format_views(views),
                        "reason": (row.get("rcmd_reason") or {}).get("content") or "",
                    },
                )
            )
        return items, None
    except Exception as exc:
        logger.warning("Bilibili popular videos fetch failed: %s", exc)
        return [], str(exc)


def _fetch_bilibili_hotsearch(timeout: int, max_items: int = 16) -> Tuple[List[NewsItem], Optional[str]]:
    try:
        resp = _http_get(BILIBILI_HOTSEARCH_URL, timeout=timeout)
        rows = ((resp.json().get("data") or {}).get("trending") or {}).get("list") or []
        items: List[NewsItem] = []
        now_str = datetime.now(BJT).strftime("%m-%d %H:%M")
        for idx, row in enumerate(rows[:max_items], 1):
            kw = _clean_text(row.get("show_name") or row.get("keyword") or "", max_len=120)
            if not kw:
                continue
            score = int(row.get("heat_score") or 0)
            items.append(
                NewsItem(
                    source="B站热搜视频",
                    title=kw,
                    link=f"https://search.bilibili.com/all?keyword={quote(kw)}",
                    published_bjt=now_str,
                    summary=f"B站视频热搜榜 #{idx} · 热度 {_format_views(score)}（点击直达相关吃瓜/热点视频）",
                    timestamp_utc=float(max_items - idx),
                    category="hot_trends",
                    extra={"rank": idx, "hot": score},
                )
            )
        return items, None
    except Exception as exc:
        logger.warning("Bilibili hot search fetch failed: %s", exc)
        return [], str(exc)


def _fetch_single_ticker_yahoo_api(
    spec: Dict[str, str], timeout: int = 12
) -> Tuple[Optional[MarketQuote], Optional[str]]:
    """Lightweight fallback using Yahoo Finance v8 Chart endpoint directly via requests."""
    symbol = spec["symbol"]
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}"
    try:
        resp = requests.get(
            url,
            params={"range": "7d", "interval": "1d"},
            headers={"User-Agent": HTTP_USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        chart = resp.json().get("chart") or {}
        results = chart.get("result") or []
        if not results:
            return None, f"{symbol}: empty chart result"

        r0 = results[0]
        timestamps = r0.get("timestamp") or []
        quotes = (r0.get("indicators") or {}).get("quote") or []
        closes_raw = (quotes[0].get("close") if quotes else []) or []

        valid_pairs = [
            (ts, float(c))
            for ts, c in zip(timestamps, closes_raw)
            if ts is not None and c is not None
        ]
        if not valid_pairs:
            return None, f"{symbol}: no valid closes"

        latest_ts, latest_price = valid_pairs[-1]
        prev_price = valid_pairs[-2][1] if len(valid_pairs) >= 2 else latest_price
        change = latest_price - prev_price
        change_pct = (change / prev_price * 100.0) if prev_price else 0.0
        trade_date = datetime.fromtimestamp(latest_ts, tz=timezone.utc).strftime("%Y-%m-%d")

        decimals = 4 if symbol in {"CNY=X"} else 2
        return (
            MarketQuote(
                symbol=symbol,
                name=spec["name"],
                group=spec["group"],
                price=round(latest_price, decimals),
                change=round(change, decimals),
                change_pct=round(change_pct, 2),
                trade_date=trade_date,
                unit=spec.get("unit", ""),
            ),
            None,
        )
    except Exception as exc:
        return None, f"{symbol}: {exc}"


def _fetch_single_ticker(spec: Dict[str, str]) -> Tuple[Optional[MarketQuote], Optional[str]]:
    symbol = spec["symbol"]
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period="7d", interval="1d", auto_adjust=False)
        if hist is None or hist.empty:
            raise ValueError("empty history")

        closes = hist["Close"].dropna()
        if len(closes) == 0:
            raise ValueError("no close prices")

        latest_price = float(closes.iloc[-1])
        prev_price = float(closes.iloc[-2]) if len(closes) >= 2 else latest_price
        change = latest_price - prev_price
        change_pct = (change / prev_price * 100.0) if prev_price else 0.0
        trade_date = str(closes.index[-1])[:10]

        decimals = 4 if symbol in {"CNY=X"} else 2
        return (
            MarketQuote(
                symbol=symbol,
                name=spec["name"],
                group=spec["group"],
                price=round(latest_price, decimals),
                change=round(change, decimals),
                change_pct=round(change_pct, 2),
                trade_date=trade_date,
                unit=spec.get("unit", ""),
            ),
            None,
        )
    except Exception as exc:
        logger.debug("yfinance failed [%s], trying Yahoo chart fallback: %s", symbol, exc)
        quote_obj, fb_err = _fetch_single_ticker_yahoo_api(spec)
        if quote_obj is not None:
            return quote_obj, None
        logger.warning("Market ticker fetch failed [%s]: %s", symbol, fb_err or exc)
        return None, fb_err or f"{symbol}: {exc}"


def fetch_all_data(settings: Settings) -> BriefingData:
    """Concurrently fetch all 7 global intelligence domains + 20 market indicators."""
    now_utc = datetime.now(timezone.utc)
    now_bjt = now_utc.astimezone(BJT)
    cutoff_utc = now_utc - timedelta(hours=settings.lookback_hours)

    data = BriefingData(
        generated_at_bjt=now_bjt.strftime("%Y-%m-%d %H:%M (北京时间)"),
        date_bjt=now_bjt.strftime("%Y-%m-%d"),
        lookback_hours=settings.lookback_hours,
    )

    rss_results: Dict[str, List[NewsItem]] = {cat: [] for cat in RSS_SOURCES}
    failed_sources: List[str] = []
    succeeded_count = 0

    with ThreadPoolExecutor(max_workers=settings.max_workers) as pool:
        futures: Dict[Any, Tuple[str, str]] = {}

        # 1. Submit all RSS feeds
        for category, sources in RSS_SOURCES.items():
            # Scientific/medical & space feeds publish on slower cadences; allow 72h
            cat_cutoff = (
                now_utc - timedelta(hours=max(settings.lookback_hours, 72))
                if category in {"medicine", "space_energy", "disasters_rss"}
                else cutoff_utc
            )
            for src in sources:
                fut = pool.submit(
                    _fetch_single_rss,
                    src["name"],
                    src["url"],
                    category,
                    cat_cutoff,
                    settings.request_timeout,
                    10,
                    category == "disasters_rss",
                )
                futures[fut] = ("rss", category)

        # 2. Submit USGS Earthquakes
        fut_usgs = pool.submit(
            _fetch_usgs_earthquakes,
            cutoff_utc,
            settings.min_earthquake_mag,
            settings.request_timeout,
        )
        futures[fut_usgs] = ("usgs", "disasters")

        # 3. Submit Hacker News
        fut_hn = pool.submit(_fetch_hacker_news, cutoff_utc, settings.request_timeout, 16)
        futures[fut_hn] = ("hn", "tech_ai")

        # 4. Submit arXiv
        fut_arxiv = pool.submit(_fetch_arxiv, now_utc, settings.request_timeout, 10)
        futures[fut_arxiv] = ("arxiv", "tech_ai")

        # 5. Submit Hugging Face Daily Papers
        fut_hf = pool.submit(_fetch_hf_daily_papers, settings.request_timeout, 8)
        futures[fut_hf] = ("hf", "tech_ai")

        # 6. Submit Chinese Hot Trends & Bilibili Popular Videos
        fut_tt = pool.submit(_fetch_toutiao_hot, settings.request_timeout, 28)
        futures[fut_tt] = ("hot_trends", "toutiao")

        fut_bd = pool.submit(_fetch_baidu_hot, settings.request_timeout, 20)
        futures[fut_bd] = ("hot_trends", "baidu")

        fut_bili_hot = pool.submit(_fetch_bilibili_hotsearch, settings.request_timeout, 16)
        futures[fut_bili_hot] = ("hot_trends", "bili_hot")

        fut_bili_vid = pool.submit(_fetch_bilibili_popular, settings.request_timeout, 24)
        futures[fut_bili_vid] = ("bilibili_videos", "bili_pop")

        # 7. Submit yfinance 20 global market tickers
        quote_map: Dict[str, MarketQuote] = {}
        for spec in MARKET_TICKERS:
            fut_mkt = pool.submit(_fetch_single_ticker, spec)
            futures[fut_mkt] = ("market", spec["symbol"])

        hot_trends_buf: List[NewsItem] = []

        # Collect results
        for fut in as_completed(futures):
            kind, tag = futures[fut]
            try:
                if kind == "rss":
                    name, items, err = fut.result()
                    if err:
                        failed_sources.append(f"RSS:{name}")
                    else:
                        succeeded_count += 1
                        rss_results[tag].extend(items)
                elif kind == "usgs":
                    quakes, err = fut.result()
                    if err:
                        failed_sources.append("API:USGS")
                    else:
                        succeeded_count += 1
                        data.earthquakes = quakes
                elif kind == "hn":
                    hn_items, err = fut.result()
                    if err:
                        failed_sources.append("API:HackerNews")
                    else:
                        succeeded_count += 1
                        data.hn_stories = hn_items
                elif kind == "arxiv":
                    papers, err = fut.result()
                    if err:
                        failed_sources.append("API:arXiv")
                    else:
                        succeeded_count += 1
                        data.arxiv_papers = papers
                elif kind == "hf":
                    hf_items, err = fut.result()
                    if err:
                        failed_sources.append("API:HuggingFace")
                    else:
                        succeeded_count += 1
                        data.hf_papers = hf_items
                elif kind == "hot_trends":
                    trend_items, err = fut.result()
                    if err:
                        failed_sources.append(f"API:{tag}")
                    else:
                        succeeded_count += 1
                        hot_trends_buf.extend(trend_items)
                elif kind == "bilibili_videos":
                    vid_items, err = fut.result()
                    if err:
                        failed_sources.append("API:BilibiliPopular")
                    else:
                        succeeded_count += 1
                        data.bilibili_videos = vid_items
                elif kind == "market":
                    quote_obj, err = fut.result()
                    if err or quote_obj is None:
                        failed_sources.append(f"Market:{tag}")
                    else:
                        succeeded_count += 1
                        quote_map[tag] = quote_obj
            except Exception as exc:
                logger.warning("Unexpected error collecting %s/%s: %s", kind, tag, exc)
                failed_sources.append(f"{kind}:{tag}")

    # Preserve configured market ticker order
    data.market_quotes = [quote_map[s["symbol"]] for s in MARKET_TICKERS if s["symbol"] in quote_map]

    # Deduplicate with generous caps for a comprehensive daily newspaper
    data.world_news = _deduplicate_items(rss_results["world"], max_items=40)
    data.asia_china_news = _deduplicate_items(rss_results["asia_china"], max_items=28)
    data.disaster_alerts = _deduplicate_items(rss_results["disasters_rss"], max_items=10)
    data.finance_news = _deduplicate_items(rss_results["finance"], max_items=35)
    data.tech_news = _deduplicate_items(rss_results["tech_ai"], max_items=36)
    data.medicine_news = _deduplicate_items(rss_results["medicine"], max_items=24)
    data.space_energy_news = _deduplicate_items(rss_results["space_energy"], max_items=18)
    data.sports_news = _deduplicate_items(rss_results["sports"], max_items=36)
    data.entertainment_news = _deduplicate_items(rss_results["entertainment"], max_items=40)
    data.hot_trends = _deduplicate_items(hot_trends_buf, max_items=55)

    total_news = (
        len(data.world_news)
        + len(data.asia_china_news)
        + len(data.disaster_alerts)
        + len(data.finance_news)
        + len(data.tech_news)
        + len(data.hn_stories)
        + len(data.arxiv_papers)
        + len(data.hf_papers)
        + len(data.medicine_news)
        + len(data.space_energy_news)
        + len(data.sports_news)
        + len(data.entertainment_news)
        + len(data.hot_trends)
        + len(data.bilibili_videos)
    )

    data.source_stats = {
        "succeeded_sources": succeeded_count,
        "failed_sources": failed_sources,
        "total_items": total_news,
        "counts": {
            "world_news": len(data.world_news),
            "asia_china_news": len(data.asia_china_news),
            "earthquakes": len(data.earthquakes),
            "disaster_alerts": len(data.disaster_alerts),
            "finance_news": len(data.finance_news),
            "market_quotes": len(data.market_quotes),
            "tech_news": len(data.tech_news),
            "hn_stories": len(data.hn_stories),
            "arxiv_papers": len(data.arxiv_papers),
            "hf_papers": len(data.hf_papers),
            "medicine_news": len(data.medicine_news),
            "space_energy_news": len(data.space_energy_news),
            "sports_news": len(data.sports_news),
            "entertainment_news": len(data.entertainment_news),
            "hot_trends": len(data.hot_trends),
            "bilibili_videos": len(data.bilibili_videos),
        },
    }
    return data
