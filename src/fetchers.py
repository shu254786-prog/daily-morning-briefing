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

from .config import (
    ARXIV_API_URL,
    BJT,
    HN_ITEM_URL_TEMPLATE,
    HN_TOP_STORIES_URL,
    HTTP_USER_AGENT,
    MARKET_TICKERS,
    RSS_SOURCES,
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
    lookback_hours: int
    world_news: List[NewsItem] = field(default_factory=list)
    earthquakes: List[EarthquakeItem] = field(default_factory=list)
    disaster_alerts: List[NewsItem] = field(default_factory=list)
    tech_news: List[NewsItem] = field(default_factory=list)
    hn_stories: List[NewsItem] = field(default_factory=list)
    arxiv_papers: List[NewsItem] = field(default_factory=list)
    medicine_news: List[NewsItem] = field(default_factory=list)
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

    # Sort newest first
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
    cutoff_utc: datetime,
    timeout: int,
    max_per_source: int = 8,
    allow_undated: bool = False,
) -> Tuple[str, List[NewsItem], Optional[str]]:
    try:
        resp = _http_get(url, timeout=timeout)
        feed = feedparser.parse(resp.content)
        if feed.bozo and not feed.entries:
            raise ValueError(f"RSS parse error: {feed.bozo_exception}")

        items: List[NewsItem] = []
        for entry in feed.entries:
            title = _clean_text(getattr(entry, "title", ""), max_len=180)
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
            summary = _clean_text(raw_summary, max_len=220)

            items.append(
                NewsItem(
                    source=source_name,
                    title=title,
                    link=link,
                    published_bjt=pub_bjt,
                    summary=summary,
                    timestamp_utc=ts_utc,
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
                )
            )

        # Highest magnitude first, then most recent
        quakes.sort(key=lambda q: (q.magnitude, q.timestamp_utc), reverse=True)
        return quakes[:15], None
    except Exception as exc:
        logger.warning("USGS earthquake fetch failed: %s", exc)
        return [], str(exc)


def _fetch_hacker_news(
    cutoff_utc: datetime,
    timeout: int,
    max_items: int = 10,
) -> Tuple[List[NewsItem], Optional[str]]:
    try:
        ids_resp = _http_get(HN_TOP_STORIES_URL, timeout=timeout)
        story_ids = ids_resp.json()[:30]

        def _get_item(sid: int) -> Optional[Dict[str, Any]]:
            try:
                r = _http_get(HN_ITEM_URL_TEMPLATE.format(item_id=sid), timeout=timeout)
                return r.json()
            except Exception:
                return None

        raw_stories: List[Dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=10) as pool:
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
                    summary=f"热度 {score} 分 / {comments} 条讨论",
                    timestamp_utc=dt_utc.timestamp(),
                    extra={"score": score, "comments": comments},
                )
            )

        # Rank by HN score
        items.sort(key=lambda x: x.extra.get("score", 0), reverse=True)
        return items[:max_items], None
    except Exception as exc:
        logger.warning("Hacker News fetch failed: %s", exc)
        return [], str(exc)


def _fetch_arxiv(
    now_utc: datetime,
    timeout: int,
    max_items: int = 6,
) -> Tuple[List[NewsItem], Optional[str]]:
    # arXiv doesn't release new batches on weekends; use 96h window so Mon/Sun still has fresh papers
    cutoff = now_utc - timedelta(hours=96)
    try:
        resp = _http_get(ARXIV_API_URL, timeout=timeout)
        feed = feedparser.parse(resp.content)
        items: List[NewsItem] = []

        for entry in feed.entries:
            title = _clean_text(getattr(entry, "title", ""), max_len=180)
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
                    source="arXiv (cs.AI/cs.CL)",
                    title=title,
                    link=link,
                    published_bjt=pub_bjt,
                    summary=summary,
                    timestamp_utc=ts_utc,
                )
            )
            if len(items) >= max_items:
                break

        return items, None
    except Exception as exc:
        logger.warning("arXiv fetch failed: %s", exc)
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

        return (
            MarketQuote(
                symbol=symbol,
                name=spec["name"],
                group=spec["group"],
                price=round(latest_price, 4 if symbol == "CNY=X" else 2),
                change=round(change, 4 if symbol == "CNY=X" else 2),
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

        return (
            MarketQuote(
                symbol=symbol,
                name=spec["name"],
                group=spec["group"],
                price=round(latest_price, 4 if symbol == "CNY=X" else 2),
                change=round(change, 4 if symbol == "CNY=X" else 2),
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
    """Concurrently fetch all 5 intelligence domains and return structured BriefingData."""
    now_utc = datetime.now(timezone.utc)
    now_bjt = now_utc.astimezone(BJT)
    cutoff_utc = now_utc - timedelta(hours=settings.lookback_hours)

    data = BriefingData(
        generated_at_bjt=now_bjt.strftime("%Y-%m-%d %H:%M (北京时间)"),
        lookback_hours=settings.lookback_hours,
    )

    rss_results: Dict[str, List[NewsItem]] = {cat: [] for cat in RSS_SOURCES}
    failed_sources: List[str] = []
    succeeded_count = 0

    with ThreadPoolExecutor(max_workers=settings.max_workers) as pool:
        futures: Dict[Any, Tuple[str, str]] = {}

        # 1. Submit all RSS feeds
        for category, sources in RSS_SOURCES.items():
            # Medical journals (Nature/NEJM/Lancet) update weekly; allow 72h window for medicine
            cat_cutoff = (
                now_utc - timedelta(hours=max(settings.lookback_hours, 72))
                if category == "medicine"
                else cutoff_utc
            )
            for src in sources:
                fut = pool.submit(
                    _fetch_single_rss,
                    src["name"],
                    src["url"],
                    cat_cutoff,
                    settings.request_timeout,
                    8,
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
        fut_hn = pool.submit(_fetch_hacker_news, cutoff_utc, settings.request_timeout, 10)
        futures[fut_hn] = ("hn", "tech_ai")

        # 4. Submit arXiv
        fut_arxiv = pool.submit(_fetch_arxiv, now_utc, settings.request_timeout, 6)
        futures[fut_arxiv] = ("arxiv", "tech_ai")

        # 5. Submit yfinance tickers
        quote_map: Dict[str, MarketQuote] = {}
        for spec in MARKET_TICKERS:
            fut_mkt = pool.submit(_fetch_single_ticker, spec)
            futures[fut_mkt] = ("market", spec["symbol"])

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
                elif kind == "market":
                    quote, err = fut.result()
                    if err or quote is None:
                        failed_sources.append(f"Market:{tag}")
                    else:
                        succeeded_count += 1
                        quote_map[tag] = quote
            except Exception as exc:
                logger.warning("Unexpected error collecting %s/%s: %s", kind, tag, exc)
                failed_sources.append(f"{kind}:{tag}")

    # Preserve configured market ticker order
    data.market_quotes = [quote_map[s["symbol"]] for s in MARKET_TICKERS if s["symbol"] in quote_map]

    # Deduplicate and cap per category to keep prompt focused and token-efficient
    data.world_news = _deduplicate_items(rss_results["world"], max_items=22)
    data.disaster_alerts = _deduplicate_items(rss_results["disasters_rss"], max_items=6)
    data.tech_news = _deduplicate_items(rss_results["tech_ai"], max_items=14)
    data.medicine_news = _deduplicate_items(rss_results["medicine"], max_items=12)
    data.finance_news = _deduplicate_items(rss_results["finance"], max_items=18)

    data.source_stats = {
        "succeeded_sources": succeeded_count,
        "failed_sources": failed_sources,
        "counts": {
            "world_news": len(data.world_news),
            "earthquakes": len(data.earthquakes),
            "disaster_alerts": len(data.disaster_alerts),
            "tech_news": len(data.tech_news),
            "hn_stories": len(data.hn_stories),
            "arxiv_papers": len(data.arxiv_papers),
            "medicine_news": len(data.medicine_news),
            "finance_news": len(data.finance_news),
            "market_quotes": len(data.market_quotes),
        },
    }
    return data
