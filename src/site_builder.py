"""Static editorial Web UI generator with daily JSON archiving for GitHub Pages & local preview."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

from .fetchers import BriefingData

logger = logging.getLogger(__name__)

MAX_ARCHIVE_DAYS = 30


def _build_raw_wire(data: BriefingData) -> List[Dict[str, Any]]:
    """Flatten all fetched items into a unified searchable wire list."""
    groups = [
        ("world", "🔴 国际", data.world_news),
        ("asia_china", "🇨🇳 中国亚太", data.asia_china_news),
        ("finance", "📈 财经商业", data.finance_news),
        ("tech_media", "🤖 科技媒体", data.tech_news),
        ("hacker_news", "🔥 Hacker News", data.hn_stories),
        ("hf_papers", "🤗 HF 热门论文", data.hf_papers),
        ("arxiv", "📄 arXiv 论文", data.arxiv_papers),
        ("medicine", "🧬 医学科学", data.medicine_news),
        ("space_energy", "⚡ 航天能源", data.space_energy_news),
        ("disasters", "🌪️ 灾害速报", data.disaster_alerts),
    ]
    wire: List[Dict[str, Any]] = []
    for cat_key, cat_label, items in groups:
        for it in items:
            wire.append(
                {
                    "cat": cat_key,
                    "cat_label": cat_label,
                    "source": it.source,
                    "title": it.title,
                    "summary": it.summary,
                    "link": it.link,
                    "time": it.published_bjt,
                    "ts": it.timestamp_utc,
                }
            )
    return wire


def _safe_json_for_html(obj: Any) -> str:
    """Serialize JSON safely for embedding inside a <script> tag."""
    return (
        json.dumps(obj, ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def build_site(
    data: BriefingData,
    structured: Dict[str, Any],
    engine: str,
    output_dir: Path,
) -> Path:
    """Generate/update the static Web UI + daily JSON archive in `output_dir` (default: `docs/`)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir = output_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # Disable Jekyll processing on GitHub Pages
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")

    payload: Dict[str, Any] = {
        "date": data.date_bjt,
        "generated_at": data.generated_at_bjt,
        "lookback_hours": data.lookback_hours,
        "engine": engine,
        "stats": data.source_stats,
        "briefing": structured,
        "markets": [
            {
                "symbol": q.symbol,
                "name": q.name,
                "group": q.group,
                "price": q.price,
                "change": q.change,
                "change_pct": q.change_pct,
                "trade_date": q.trade_date,
                "unit": q.unit,
            }
            for q in data.market_quotes
        ],
        "earthquakes": [
            {
                "magnitude": q.magnitude,
                "place": q.place,
                "depth_km": q.depth_km,
                "tsunami_alert": q.tsunami_alert,
                "time_bjt": q.time_bjt,
                "link": q.link,
            }
            for q in data.earthquakes
        ],
        "raw_wire": _build_raw_wire(data),
    }

    # 1. Write today's archive JSON
    daily_json_path = data_dir / f"{data.date_bjt}.json"
    daily_json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 2. Update archive index.json (preserve up to 30 recent dates)
    index_path = data_dir / "index.json"
    existing_index: List[Dict[str, str]] = []
    if index_path.exists():
        try:
            loaded = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing_index = loaded
        except Exception:
            existing_index = []

    by_date: Dict[str, Dict[str, str]] = {
        entry["date"]: entry
        for entry in existing_index
        if isinstance(entry, dict) and entry.get("date")
    }
    by_date[data.date_bjt] = {
        "date": data.date_bjt,
        "headline": str(structured.get("headline", ""))[:90],
        "generated_at": data.generated_at_bjt,
    }
    sorted_index = sorted(by_date.values(), key=lambda x: x["date"], reverse=True)[:MAX_ARCHIVE_DAYS]
    index_path.write_text(
        json.dumps(sorted_index, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Prune old JSON files beyond MAX_ARCHIVE_DAYS
    keep_dates = {entry["date"] for entry in sorted_index}
    for old_file in data_dir.glob("????-??-??.json"):
        if old_file.stem not in keep_dates:
            try:
                old_file.unlink()
            except Exception:
                pass

    # 3. Render self-contained responsive HTML app with inline initial payload (works on file:// & Pages!)
    html_content = _HTML_TEMPLATE.replace(
        "__INITIAL_BRIEFING_JSON__", _safe_json_for_html(payload)
    ).replace(
        "__ARCHIVE_INDEX_JSON__", _safe_json_for_html(sorted_index)
    )
    index_html_path = output_dir / "index.html"
    index_html_path.write_text(html_content, encoding="utf-8")
    logger.info("Static briefing site generated at: %s", index_html_path)
    return index_html_path


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>全球情报晨报 · Global Morning Briefing</title>
  <style>
    :root {
      --bg: #f6f5f1;
      --surface: #ffffff;
      --surface-soft: #faf9f6;
      --surface-hover: #f0eee8;
      --border: #e5e2d9;
      --border-strong: #d4d0c5;
      --text: #14171a;
      --text-secondary: #4b5563;
      --text-muted: #6b7280;
      --accent: #1d4ed8;
      --accent-soft: #eff6ff;
      --crimson: #dc2626;
      --crimson-soft: #fef2f2;
      --emerald: #059669;
      --emerald-soft: #ecfdf5;
      --amber: #d97706;
      --amber-soft: #fffbeb;
      --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04);
      --shadow-md: 0 6px 20px rgba(15, 23, 42, 0.06);
      --radius: 14px;
      --radius-sm: 9px;
      --font-sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", "Segoe UI", sans-serif;
      --font-serif: "Songti SC", "Noto Serif SC", Georgia, serif;
    }

    [data-theme="dark"] {
      --bg: #0b0f17;
      --surface: #121826;
      --surface-soft: #171f30;
      --surface-hover: #1e293b;
      --border: #233046;
      --border-strong: #334155;
      --text: #f1f5f9;
      --text-secondary: #cbd5e1;
      --text-muted: #94a3b8;
      --accent: #60a5fa;
      --accent-soft: rgba(59, 130, 246, 0.14);
      --crimson: #f87171;
      --crimson-soft: rgba(239, 68, 68, 0.15);
      --emerald: #34d399;
      --emerald-soft: rgba(16, 185, 129, 0.15);
      --amber: #fbbf24;
      --amber-soft: rgba(245, 158, 11, 0.15);
      --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.25);
      --shadow-md: 0 8px 24px rgba(0, 0, 0, 0.35);
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    html { scroll-behavior: smooth; }
    body {
      font-family: var(--font-sans);
      background: var(--bg);
      color: var(--text);
      line-height: 1.65;
      -webkit-font-smoothing: antialiased;
      padding-bottom: 72px;
    }

    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }

    /* Reading progress bar */
    #progress-bar {
      position: fixed; top: 0; left: 0; height: 3px; width: 0%;
      background: linear-gradient(90deg, #2563eb, #7c3aed, #ec4899);
      z-index: 1000; transition: width 0.08s linear;
    }

    /* Sticky Top Navbar */
    .topbar {
      position: sticky; top: 0; z-index: 100;
      background: color-mix(in srgb, var(--surface) 88%, transparent);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
    }
    .topbar-inner {
      max-width: 1280px; margin: 0 auto; padding: 12px 20px;
      display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
    }
    .brand {
      display: flex; align-items: center; gap: 10px; font-weight: 800;
      font-size: 1.08rem; letter-spacing: -0.01em; color: var(--text);
      white-space: nowrap;
    }
    .brand-dot {
      width: 10px; height: 10px; border-radius: 50%;
      background: #10b981; box-shadow: 0 0 0 4px rgba(16, 185, 129, 0.2);
    }
    .brand-sub {
      font-size: 0.72rem; font-weight: 600; color: var(--text-muted);
      letter-spacing: 0.08em; text-transform: uppercase;
    }

    .topbar-controls {
      margin-left: auto; display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
    }
    .search-box {
      position: relative; display: flex; align-items: center;
    }
    .search-box input {
      width: 220px; padding: 7px 12px 7px 32px; border-radius: 999px;
      border: 1px solid var(--border); background: var(--surface-soft);
      color: var(--text); font-size: 0.85rem; outline: none;
      transition: all 0.2s;
    }
    .search-box input:focus {
      width: 270px; border-color: var(--accent); background: var(--surface);
    }
    .search-box .search-icon {
      position: absolute; left: 11px; font-size: 0.85rem; color: var(--text-muted); pointer-events: none;
    }

    select.date-select, button.ctrl-btn {
      padding: 7px 12px; border-radius: 999px; border: 1px solid var(--border);
      background: var(--surface-soft); color: var(--text); font-size: 0.83rem;
      font-weight: 500; cursor: pointer; transition: all 0.15s;
    }
    select.date-select:hover, button.ctrl-btn:hover {
      background: var(--surface-hover); border-color: var(--border-strong);
    }

    /* Main Container */
    .container {
      max-width: 1280px; margin: 0 auto; padding: 22px 20px 0;
    }

    /* Hero Masthead */
    .hero {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 28px 30px;
      box-shadow: var(--shadow-md);
      position: relative;
      overflow: hidden;
      margin-bottom: 20px;
    }
    .hero::before {
      content: "";
      position: absolute; top: 0; left: 0; right: 0; height: 4px;
      background: linear-gradient(90deg, #1d4ed8, #7c3aed, #db2777);
    }
    .hero-meta {
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
      font-size: 0.8rem; color: var(--text-muted); margin-bottom: 12px;
    }
    .meta-pill {
      display: inline-flex; align-items: center; gap: 5px;
      padding: 3px 10px; border-radius: 999px;
      background: var(--surface-soft); border: 1px solid var(--border);
      font-weight: 500;
    }
    .meta-pill.accent {
      background: var(--accent-soft); color: var(--accent); border-color: transparent;
    }
    .hero-headline {
      font-size: clamp(1.32rem, 2.5vw, 1.85rem);
      font-weight: 800; line-height: 1.38; letter-spacing: -0.02em;
      color: var(--text); margin-bottom: 16px;
    }
    .keyword-row {
      display: flex; gap: 8px; flex-wrap: wrap;
    }
    .keyword-chip {
      font-size: 0.78rem; font-weight: 600; padding: 4px 11px; border-radius: 999px;
      background: var(--surface-soft); border: 1px solid var(--border);
      color: var(--text-secondary); cursor: pointer; transition: all 0.15s;
    }
    .keyword-chip:hover {
      border-color: var(--accent); color: var(--accent); background: var(--accent-soft);
    }

    /* Section Nav Bar */
    .nav-strip {
      position: sticky; top: 57px; z-index: 90;
      background: color-mix(in srgb, var(--bg) 92%, transparent);
      backdrop-filter: blur(10px);
      padding: 10px 0; margin-bottom: 18px;
      display: flex; gap: 8px; overflow-x: auto; scrollbar-width: none;
    }
    .nav-strip::-webkit-scrollbar { display: none; }
    .nav-pill {
      white-space: nowrap; padding: 7px 14px; border-radius: 999px;
      border: 1px solid var(--border); background: var(--surface);
      color: var(--text-secondary); font-size: 0.84rem; font-weight: 600;
      cursor: pointer; transition: all 0.15s; box-shadow: var(--shadow-sm);
    }
    .nav-pill:hover { border-color: var(--accent); color: var(--accent); }
    .nav-pill.active {
      background: var(--text); color: var(--bg); border-color: var(--text);
    }

    /* Panel Card */
    .panel {
      background: var(--surface); border: 1px solid var(--border);
      border-radius: var(--radius); padding: 22px 24px;
      box-shadow: var(--shadow-sm); margin-bottom: 22px;
    }
    .panel-header {
      display: flex; align-items: center; justify-content: space-between;
      gap: 12px; flex-wrap: wrap; margin-bottom: 16px;
    }
    .panel-title {
      font-size: 1.15rem; font-weight: 800; display: flex; align-items: center; gap: 8px;
    }
    .panel-lead {
      font-size: 0.9rem; color: var(--text-secondary);
      padding: 10px 14px; border-radius: var(--radius-sm);
      background: var(--surface-soft); border-left: 3px solid var(--accent);
      margin-bottom: 18px;
    }

    /* Top 5 Highlights Grid */
    .highlights-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(225px, 1fr)); gap: 14px;
    }
    .highlight-card {
      background: var(--surface-soft); border: 1px solid var(--border);
      border-radius: 12px; padding: 15px 16px; display: flex; flex-direction: column;
      transition: transform 0.15s, border-color 0.15s, box-shadow 0.15s;
    }
    .highlight-card:hover {
      transform: translateY(-2px); border-color: var(--accent); box-shadow: var(--shadow-md);
    }
    .hl-top {
      display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;
    }
    .hl-num {
      font-size: 0.75rem; font-weight: 800; color: var(--text-muted);
      font-variant-numeric: tabular-nums;
    }
    .badge {
      display: inline-block; font-size: 0.72rem; font-weight: 700;
      padding: 2px 8px; border-radius: 999px;
    }
    .badge-accent { background: var(--accent-soft); color: var(--accent); }
    .badge-high { background: var(--crimson-soft); color: var(--crimson); }
    .badge-mid { background: var(--amber-soft); color: var(--amber); }
    .badge-trend { background: var(--emerald-soft); color: var(--emerald); }
    .badge-muted { background: var(--surface-hover); color: var(--text-secondary); }

    .hl-title {
      font-size: 0.95rem; font-weight: 700; line-height: 1.4; margin-bottom: 7px; color: var(--text);
    }
    .hl-brief {
      font-size: 0.83rem; color: var(--text-secondary); flex: 1; margin-bottom: 10px;
    }
    .hl-link { font-size: 0.78rem; font-weight: 600; }

    /* Market Ticker Board */
    .sub-tabs { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
    .sub-tab {
      padding: 4px 11px; border-radius: 999px; border: 1px solid var(--border);
      background: var(--surface-soft); color: var(--text-secondary);
      font-size: 0.78rem; font-weight: 600; cursor: pointer;
    }
    .sub-tab.active { background: var(--accent); color: #fff; border-color: var(--accent); }

    .market-grid {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr)); gap: 10px;
    }
    .mkt-card {
      background: var(--surface-soft); border: 1px solid var(--border);
      border-radius: 11px; padding: 12px 13px;
      font-variant-numeric: tabular-nums;
      transition: border-color 0.15s;
    }
    .mkt-card:hover { border-color: var(--border-strong); }
    .mkt-top {
      display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;
    }
    .mkt-name { font-size: 0.82rem; font-weight: 700; color: var(--text); }
    .mkt-group { font-size: 0.68rem; color: var(--text-muted); }
    .mkt-price { font-size: 1.12rem; font-weight: 800; letter-spacing: -0.01em; margin-bottom: 4px; }
    .mkt-unit { font-size: 0.7rem; font-weight: 500; color: var(--text-muted); margin-left: 3px; }
    .mkt-bottom { display: flex; justify-content: space-between; align-items: center; font-size: 0.76rem; }
    .mkt-change {
      font-weight: 700; padding: 1px 7px; border-radius: 6px;
    }
    .mkt-date { font-size: 0.69rem; color: var(--text-muted); }

    /* Color Convention: CN (红涨绿跌) vs INTL (绿涨红跌) */
    body.color-cn .up { color: var(--crimson); background: var(--crimson-soft); }
    body.color-cn .down { color: var(--emerald); background: var(--emerald-soft); }
    body.color-intl .up { color: var(--emerald); background: var(--emerald-soft); }
    body.color-intl .down { color: var(--crimson); background: var(--crimson-soft); }
    .flat { color: var(--text-muted); background: var(--surface-hover); }

    .market-commentary {
      margin-top: 16px; padding: 14px 16px; border-radius: 11px;
      background: var(--accent-soft); color: var(--text);
      font-size: 0.9rem; line-height: 1.7;
    }
    .market-commentary strong { color: var(--accent); }

    /* Deep Editorial News Cards */
    .articles-grid {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 16px;
    }
    .article-card {
      background: var(--surface-soft); border: 1px solid var(--border);
      border-radius: 12px; padding: 17px 18px; display: flex; flex-direction: column;
      transition: border-color 0.15s, box-shadow 0.15s;
    }
    .article-card:hover {
      border-color: var(--accent); box-shadow: var(--shadow-md);
    }
    .article-tags {
      display: flex; gap: 6px; align-items: center; flex-wrap: wrap; margin-bottom: 9px;
    }
    .article-title {
      font-size: 1.02rem; font-weight: 750; line-height: 1.42; margin-bottom: 9px; color: var(--text);
    }
    .article-summary {
      font-size: 0.89rem; color: var(--text-secondary); line-height: 1.72;
      flex: 1; margin-bottom: 12px;
    }
    .source-links {
      display: flex; gap: 7px; flex-wrap: wrap; padding-top: 10px;
      border-top: 1px dashed var(--border);
    }
    .source-pill {
      font-size: 0.75rem; font-weight: 600; padding: 3px 9px; border-radius: 6px;
      background: var(--surface); border: 1px solid var(--border); color: var(--accent);
      transition: all 0.15s;
    }
    .source-pill:hover {
      background: var(--accent); color: #fff; border-color: var(--accent); text-decoration: none;
    }

    /* Earthquakes & Watchlist Two-Column Row */
    .two-col {
      display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 20px; margin-bottom: 22px;
    }
    .quake-list { display: flex; flex-direction: column; gap: 9px; }
    .quake-row {
      display: flex; align-items: center; gap: 12px; padding: 10px 12px;
      border-radius: 10px; background: var(--surface-soft); border: 1px solid var(--border);
    }
    .quake-mag {
      min-width: 54px; text-align: center; font-weight: 800; font-size: 0.92rem;
      padding: 5px 8px; border-radius: 8px; font-variant-numeric: tabular-nums;
    }
    .mag-severe { background: var(--crimson-soft); color: var(--crimson); }
    .mag-mod { background: var(--amber-soft); color: var(--amber); }
    .mag-light { background: var(--surface-hover); color: var(--text-secondary); }
    .quake-info { flex: 1; min-width: 0; }
    .quake-place { font-size: 0.88rem; font-weight: 650; color: var(--text); }
    .quake-meta { font-size: 0.76rem; color: var(--text-muted); margin-top: 2px; }

    .watch-list { display: flex; flex-direction: column; gap: 11px; }
    .watch-item {
      padding: 12px 14px; border-radius: 10px;
      background: var(--surface-soft); border: 1px solid var(--border);
      border-left: 3px solid var(--amber);
    }
    .watch-topic { font-size: 0.92rem; font-weight: 700; margin-bottom: 4px; }
    .watch-detail { font-size: 0.84rem; color: var(--text-secondary); }

    /* Raw Global Intelligence Wire */
    .wire-list { display: flex; flex-direction: column; gap: 8px; }
    .wire-row {
      display: flex; align-items: flex-start; gap: 10px; padding: 11px 13px;
      border-radius: 10px; background: var(--surface-soft); border: 1px solid var(--border);
      transition: background 0.12s;
    }
    .wire-row:hover { background: var(--surface-hover); }
    .wire-cat {
      white-space: nowrap; font-size: 0.72rem; font-weight: 700;
      padding: 2px 8px; border-radius: 6px; background: var(--surface);
      border: 1px solid var(--border); color: var(--text-secondary); margin-top: 2px;
    }
    .wire-main { flex: 1; min-width: 0; }
    .wire-title {
      font-size: 0.9rem; font-weight: 650; color: var(--text); display: block; margin-bottom: 3px;
    }
    .wire-title:hover { color: var(--accent); }
    .wire-summary { font-size: 0.8rem; color: var(--text-muted); margin-bottom: 4px; }
    .wire-meta { font-size: 0.73rem; color: var(--text-muted); display: flex; gap: 10px; flex-wrap: wrap; }

    .load-more-btn {
      display: block; width: 100%; margin-top: 14px; padding: 10px;
      border-radius: 10px; border: 1px dashed var(--border-strong);
      background: var(--surface-soft); color: var(--text-secondary);
      font-size: 0.86rem; font-weight: 600; cursor: pointer;
    }
    .load-more-btn:hover { background: var(--surface-hover); color: var(--accent); }

    .empty-state {
      text-align: center; padding: 32px 16px; color: var(--text-muted); font-size: 0.9rem;
    }
    .footer {
      max-width: 1280px; margin: 28px auto 0; padding: 0 20px;
      text-align: center; font-size: 0.78rem; color: var(--text-muted);
    }

    @media (max-width: 900px) {
      .two-col { grid-template-columns: 1fr; }
      .articles-grid { grid-template-columns: 1fr; }
    }
    @media (max-width: 640px) {
      .topbar-inner { padding: 10px 14px; }
      .container { padding: 14px 12px 0; }
      .hero { padding: 20px 18px; }
      .panel { padding: 16px 15px; }
      .search-box input { width: 155px; }
      .search-box input:focus { width: 195px; }
      .market-grid { grid-template-columns: repeat(2, 1fr); }
      .nav-strip { top: 96px; }
    }
  </style>
</head>
<body class="color-cn">
  <div id="progress-bar"></div>

  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <span class="brand-dot"></span>
        <span>🌍 全球情报晨报</span>
        <span class="brand-sub">Global Briefing</span>
      </div>

      <div class="topbar-controls">
        <div class="search-box">
          <span class="search-icon">🔍</span>
          <input id="global-search" type="search" placeholder="搜索全部报道与情报..." />
        </div>
        <select id="date-select" class="date-select" title="切换历史早报日期"></select>
        <button id="color-toggle" class="ctrl-btn" title="切换涨跌配色">红涨绿跌</button>
        <button id="theme-toggle" class="ctrl-btn" title="切换深色/浅色模式">🌙</button>
      </div>
    </div>
  </header>

  <main class="container">
    <!-- Hero Section -->
    <section class="hero" id="hero-section"></section>

    <!-- Sticky Section Filter Strip -->
    <nav class="nav-strip" id="nav-strip"></nav>

    <!-- Top 5 Highlights -->
    <section class="panel" id="sec-highlights"></section>

    <!-- Global 20-Ticker Market Dashboard -->
    <section class="panel" id="sec-markets"></section>

    <!-- AI 6 Deep Editorial Sections -->
    <div id="editorial-sections"></div>

    <!-- Earthquakes + Today Watch -->
    <div class="two-col" id="sec-quake-watch">
      <section class="panel" id="sec-quakes" style="margin-bottom:0"></section>
      <section class="panel" id="sec-watch" style="margin-bottom:0"></section>
    </div>

    <!-- Full Searchable Global Raw Intelligence Wire (150-200+ items) -->
    <section class="panel" id="sec-wire"></section>
  </main>

  <footer class="footer" id="footer-info"></footer>

  <script>
    window.__INITIAL_BRIEFING__ = __INITIAL_BRIEFING_JSON__;
    window.__ARCHIVE_INDEX__ = __ARCHIVE_INDEX_JSON__;

    const state = {
      data: window.__INITIAL_BRIEFING__,
      archive: window.__ARCHIVE_INDEX__ || [],
      activeSection: "all",
      marketGroup: "全部",
      wireCat: "all",
      wireLimit: 30,
      query: "",
      colorMode: localStorage.getItem("gb_color") || "cn",
      theme: localStorage.getItem("gb_theme") || "light",
    };

    function esc(str) {
      if (str === null || str === undefined) return "";
      return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }

    function applyTheme() {
      document.documentElement.setAttribute("data-theme", state.theme);
      document.getElementById("theme-toggle").textContent = state.theme === "dark" ? "☀️" : "🌙";
      document.body.classList.toggle("color-cn", state.colorMode === "cn");
      document.body.classList.toggle("color-intl", state.colorMode === "intl");
      document.getElementById("color-toggle").textContent = state.colorMode === "cn" ? "红涨绿跌" : "绿涨红跌";
    }

    function renderDateSelector() {
      const sel = document.getElementById("date-select");
      const list = state.archive.length ? state.archive : [{ date: state.data.date, headline: "" }];
      sel.innerHTML = list
        .map(item => `<option value="${esc(item.date)}" ${item.date === state.data.date ? "selected" : ""}>📅 ${esc(item.date)}</option>`)
        .join("");
    }

    function renderHero() {
      const d = state.data;
      const b = d.briefing || {};
      const stats = d.stats || {};
      const totalArticles = (b.sections || []).reduce((acc, s) => acc + (s.items || []).length, 0);
      const keywords = (b.keywords || []).map(k =>
        `<span class="keyword-chip" data-kw="${esc(k)}"># ${esc(k)}</span>`
      ).join("");

      document.getElementById("hero-section").innerHTML = `
        <div class="hero-meta">
          <span class="meta-pill accent">📅 ${esc(d.date)}</span>
          <span class="meta-pill">🕒 ${esc(d.generated_at)}</span>
          <span class="meta-pill">📡 ${stats.succeeded_sources || 0} 个全球信源</span>
          <span class="meta-pill">📰 ${totalArticles} 篇 AI 深度报道 · ${stats.total_items || 0} 条原始情报</span>
          <span class="meta-pill">🤖 ${esc(d.engine || "AI")}</span>
        </div>
        <h1 class="hero-headline">${esc(b.headline || "全球每日情报晨报")}</h1>
        <div class="keyword-row">${keywords}</div>
      `;

      document.querySelectorAll(".keyword-chip").forEach(el => {
        el.addEventListener("click", () => {
          const kw = el.getAttribute("data-kw");
          const input = document.getElementById("global-search");
          input.value = state.query === kw ? "" : kw;
          state.query = input.value.trim();
          state.activeSection = "all";
          renderAllSections();
        });
      });
    }

    function renderNavStrip() {
      const sections = (state.data.briefing && state.data.briefing.sections) || [];
      const pills = [
        { id: "all", label: "🏠 全部总览" },
        { id: "markets", label: "📈 20项全球行情" },
        ...sections.map(s => ({ id: s.id, label: `${s.icon || "📌"} ${s.title}` })),
        { id: "quake_watch", label: "🌋 震情与今日关注" },
        { id: "wire", label: `📚 原始情报库 (${(state.data.raw_wire || []).length})` },
      ];
      const nav = document.getElementById("nav-strip");
      nav.innerHTML = pills
        .map(p => `<button class="nav-pill ${state.activeSection === p.id ? "active" : ""}" data-sec="${esc(p.id)}">${esc(p.label)}</button>`)
        .join("");
      nav.querySelectorAll(".nav-pill").forEach(btn => {
        btn.addEventListener("click", () => {
          state.activeSection = btn.getAttribute("data-sec");
          renderNavStrip();
          renderVisibility();
          window.scrollTo({ top: document.getElementById("nav-strip").offsetTop - 64, behavior: "smooth" });
        });
      });
    }

    function renderHighlights() {
      const list = ((state.data.briefing && state.data.briefing.top_highlights) || []).filter(matchesQueryObj);
      const el = document.getElementById("sec-highlights");
      if (!list.length) {
        el.style.display = "none";
        return;
      }
      el.style.display = "";
      el.innerHTML = `
        <div class="panel-header">
          <div class="panel-title">✨ 今日必读焦点</div>
          <span style="font-size:0.8rem;color:var(--text-muted)">30 秒掌握隔夜全球主线</span>
        </div>
        <div class="highlights-grid">
          ${list.map((h, i) => `
            <article class="highlight-card">
              <div class="hl-top">
                <span class="badge badge-accent">${esc(h.tag || "焦点")}</span>
                <span class="hl-num">0${i + 1}</span>
              </div>
              <div class="hl-title">${esc(h.title)}</div>
              <div class="hl-brief">${esc(h.brief)}</div>
              ${h.url ? `<a class="hl-link" href="${esc(h.url)}" target="_blank" rel="noopener">查看原始报道 ↗</a>` : ""}
            </article>
          `).join("")}
        </div>
      `;
    }

    function renderMarkets() {
      const markets = state.data.markets || [];
      const groups = ["全部", ...Array.from(new Set(markets.map(m => m.group)))];
      const filtered = state.marketGroup === "全部" ? markets : markets.filter(m => m.group === state.marketGroup);
      const commentary = (state.data.briefing && state.data.briefing.market_commentary) || "";

      const el = document.getElementById("sec-markets");
      el.innerHTML = `
        <div class="panel-header">
          <div class="panel-title">📈 全球跨市场行情看板 <span style="font-size:0.82rem;font-weight:500;color:var(--text-muted)">(${markets.length} 项指标)</span></div>
          <div class="sub-tabs" id="mkt-tabs">
            ${groups.map(g => `<button class="sub-tab ${state.marketGroup === g ? "active" : ""}" data-grp="${esc(g)}">${esc(g)}</button>`).join("")}
          </div>
        </div>
        <div class="market-grid">
          ${filtered.map(q => {
            const cls = q.change_pct > 0 ? "up" : (q.change_pct < 0 ? "down" : "flat");
            const arrow = q.change_pct > 0 ? "▲" : (q.change_pct < 0 ? "▼" : "•");
            const sign = q.change_pct > 0 ? "+" : "";
            return `
              <div class="mkt-card">
                <div class="mkt-top">
                  <span class="mkt-name">${esc(q.name)}</span>
                  <span class="mkt-group">${esc(q.group)}</span>
                </div>
                <div class="mkt-price">${esc(q.price)}<span class="mkt-unit">${esc(q.unit)}</span></div>
                <div class="mkt-bottom">
                  <span class="mkt-change ${cls}">${arrow} ${sign}${esc(q.change_pct)}%</span>
                  <span class="mkt-date">${esc(q.trade_date)}</span>
                </div>
              </div>
            `;
          }).join("")}
        </div>
        ${commentary ? `<div class="market-commentary"><strong>💡 AI 跨市场联动复盘：</strong>${esc(commentary)}</div>` : ""}
      `;

      el.querySelectorAll("#mkt-tabs .sub-tab").forEach(btn => {
        btn.addEventListener("click", () => {
          state.marketGroup = btn.getAttribute("data-grp");
          renderMarkets();
        });
      });
    }

    function matchesQueryObj(obj) {
      if (!state.query) return true;
      const q = state.query.toLowerCase();
      return JSON.stringify(obj).toLowerCase().includes(q);
    }

    function importanceBadge(imp) {
      if (imp === "重大") return `<span class="badge badge-high">🔥 重大</span>`;
      if (imp === "趋势") return `<span class="badge badge-trend">🧭 趋势</span>`;
      return `<span class="badge badge-mid">📌 ${esc(imp || "关注")}</span>`;
    }

    function renderEditorialSections() {
      const sections = (state.data.briefing && state.data.briefing.sections) || [];
      const container = document.getElementById("editorial-sections");
      container.innerHTML = sections.map(sec => {
        const items = (sec.items || []).filter(matchesQueryObj);
        const hiddenByTab = state.activeSection !== "all" && state.activeSection !== sec.id;
        const hiddenBySearch = state.query && items.length === 0;
        const displayStyle = (hiddenByTab || hiddenBySearch) ? "display:none" : "";

        return `
          <section class="panel editorial-sec" data-sec-id="${esc(sec.id)}" style="${displayStyle}">
            <div class="panel-header">
              <div class="panel-title">${esc(sec.icon || "📌")} ${esc(sec.title)} <span style="font-size:0.82rem;font-weight:500;color:var(--text-muted)">(${items.length} 篇深度报道)</span></div>
            </div>
            ${sec.lead ? `<div class="panel-lead">${esc(sec.lead)}</div>` : ""}
            ${items.length ? `
              <div class="articles-grid">
                ${items.map(it => `
                  <article class="article-card">
                    <div class="article-tags">
                      ${importanceBadge(it.importance)}
                      ${it.region ? `<span class="badge badge-muted">${esc(it.region)}</span>` : ""}
                    </div>
                    <h3 class="article-title">${esc(it.title)}</h3>
                    <p class="article-summary">${esc(it.summary)}</p>
                    <div class="source-links">
                      ${(it.sources || []).map(s =>
                        s.url
                          ? `<a class="source-pill" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name || "原文")} ↗</a>`
                          : `<span class="badge badge-muted">${esc(s.name || "")}</span>`
                      ).join("")}
                    </div>
                  </article>
                `).join("")}
              </div>
            ` : `<div class="empty-state">本板块暂无匹配内容</div>`}
          </section>
        `;
      }).join("");
    }

    function renderQuakesAndWatch() {
      const quakes = (state.data.earthquakes || []).filter(matchesQueryObj);
      const watch = ((state.data.briefing && state.data.briefing.today_watch) || []).filter(matchesQueryObj);

      document.getElementById("sec-quakes").innerHTML = `
        <div class="panel-header">
          <div class="panel-title">🌋 全球地震实时监测 (USGS M4.5+)</div>
          <span style="font-size:0.78rem;color:var(--text-muted)">过去 ${state.data.lookback_hours || 24}h · 共 ${quakes.length} 次</span>
        </div>
        ${quakes.length ? `
          <div class="quake-list">
            ${quakes.slice(0, 10).map(q => {
              const cls = q.magnitude >= 6.0 ? "mag-severe" : (q.magnitude >= 5.0 ? "mag-mod" : "mag-light");
              return `
                <div class="quake-row">
                  <div class="quake-mag ${cls}">M${esc(q.magnitude)}</div>
                  <div class="quake-info">
                    <div class="quake-place">${esc(q.place)}</div>
                    <div class="quake-meta">
                      北京时间 ${esc(q.time_bjt)} · 深度 ${q.depth_km !== null ? esc(q.depth_km) + "km" : "未知"}
                      ${q.tsunami_alert ? ' · <strong style="color:var(--crimson)">⚠️ 海啸预警</strong>' : ""}
                    </div>
                  </div>
                  ${q.link ? `<a class="source-pill" href="${esc(q.link)}" target="_blank" rel="noopener">详情 ↗</a>` : ""}
                </div>
              `;
            }).join("")}
          </div>
        ` : `<div class="empty-state">过去 24 小时无 M4.5+ 显著地震记录</div>`}
      `;

      document.getElementById("sec-watch").innerHTML = `
        <div class="panel-header">
          <div class="panel-title">📅 今日重点关注与议程</div>
        </div>
        ${watch.length ? `
          <div class="watch-list">
            ${watch.map(w => `
              <div class="watch-item">
                <div class="watch-topic">${esc(w.topic)}</div>
                <div class="watch-detail">${esc(w.detail)}</div>
              </div>
            `).join("")}
          </div>
        ` : `<div class="empty-state">暂无特别议程</div>`}
      `;
    }

    function renderWire() {
      const wire = state.data.raw_wire || [];
      const catCounts = {};
      const catLabels = { all: `全部 (${wire.length})` };
      wire.forEach(item => {
        catCounts[item.cat] = (catCounts[item.cat] || 0) + 1;
        catLabels[item.cat] = item.cat_label;
      });
      const cats = ["all", ...Object.keys(catCounts)];

      const filtered = wire.filter(item => {
        if (state.wireCat !== "all" && item.cat !== state.wireCat) return false;
        if (state.query) {
          const q = state.query.toLowerCase();
          return (
            (item.title || "").toLowerCase().includes(q) ||
            (item.summary || "").toLowerCase().includes(q) ||
            (item.source || "").toLowerCase().includes(q)
          );
        }
        return true;
      });

      const shown = filtered.slice(0, state.wireLimit);
      const el = document.getElementById("sec-wire");
      el.innerHTML = `
        <div class="panel-header">
          <div class="panel-title">📚 全球原始情报流 <span style="font-size:0.82rem;font-weight:500;color:var(--text-muted)">(共 ${filtered.length} 条可直达原文)</span></div>
        </div>
        <div class="sub-tabs" id="wire-tabs" style="margin-bottom:14px">
          ${cats.map(c => {
            const label = c === "all" ? catLabels.all : `${catLabels[c]} (${catCounts[c]})`;
            return `<button class="sub-tab ${state.wireCat === c ? "active" : ""}" data-cat="${esc(c)}">${esc(label)}</button>`;
          }).join("")}
        </div>
        ${shown.length ? `
          <div class="wire-list">
            ${shown.map(it => `
              <div class="wire-row">
                <span class="wire-cat">${esc(it.cat_label)}</span>
                <div class="wire-main">
                  <a class="wire-title" href="${esc(it.link)}" target="_blank" rel="noopener">${esc(it.title)} ↗</a>
                  ${it.summary ? `<div class="wire-summary">${esc(it.summary)}</div>` : ""}
                  <div class="wire-meta">
                    <span>📡 ${esc(it.source)}</span>
                    <span>🕒 ${esc(it.time)}</span>
                  </div>
                </div>
              </div>
            `).join("")}
          </div>
          ${filtered.length > shown.length ? `<button class="load-more-btn" id="wire-more">展开更多原始情报（剩余 ${filtered.length - shown.length} 条）</button>` : ""}
        ` : `<div class="empty-state">没有找到匹配的原始情报</div>`}
      `;

      el.querySelectorAll("#wire-tabs .sub-tab").forEach(btn => {
        btn.addEventListener("click", () => {
          state.wireCat = btn.getAttribute("data-cat");
          state.wireLimit = 30;
          renderWire();
        });
      });
      const moreBtn = document.getElementById("wire-more");
      if (moreBtn) {
        moreBtn.addEventListener("click", () => {
          state.wireLimit += 40;
          renderWire();
        });
      }
    }

    function renderVisibility() {
      const s = state.activeSection;
      document.getElementById("sec-highlights").style.display = s === "all" ? "" : "none";
      document.getElementById("sec-markets").style.display = (s === "all" || s === "markets") ? "" : "none";
      document.getElementById("sec-quake-watch").style.display = (s === "all" || s === "quake_watch") ? "" : "none";
      document.getElementById("sec-wire").style.display = (s === "all" || s === "wire") ? "" : "none";
      renderEditorialSections();
    }

    function renderFooter() {
      const d = state.data;
      document.getElementById("footer-info").textContent =
        `🌍 全球情报晨报 · 自动生成于 ${d.generated_at} · 覆盖 ${d.stats?.succeeded_sources || 0} 个全球权威信源 · 由 GitHub Actions + Gemini 全自动驱动`;
    }

    function renderAllSections() {
      renderHero();
      renderNavStrip();
      renderHighlights();
      renderMarkets();
      renderEditorialSections();
      renderQuakesAndWatch();
      renderWire();
      renderVisibility();
      renderFooter();
    }

    async function loadDate(dateStr) {
      if (dateStr === window.__INITIAL_BRIEFING__.date) {
        state.data = window.__INITIAL_BRIEFING__;
        state.wireLimit = 30;
        renderDateSelector();
        renderAllSections();
        return;
      }
      try {
        const resp = await fetch(`data/${encodeURIComponent(dateStr)}.json`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        state.data = await resp.json();
        state.wireLimit = 30;
        renderDateSelector();
        renderAllSections();
      } catch (err) {
        alert(`加载 ${dateStr} 历史早报失败（本地 file:// 模式下仅支持查看当日内嵌版，部署到 GitHub Pages 后可自由翻阅过去 30 天归档）：${err}`);
        renderDateSelector();
      }
    }

    // Event wiring
    document.getElementById("theme-toggle").addEventListener("click", () => {
      state.theme = state.theme === "dark" ? "light" : "dark";
      localStorage.setItem("gb_theme", state.theme);
      applyTheme();
    });

    document.getElementById("color-toggle").addEventListener("click", () => {
      state.colorMode = state.colorMode === "cn" ? "intl" : "cn";
      localStorage.setItem("gb_color", state.colorMode);
      applyTheme();
    });

    document.getElementById("global-search").addEventListener("input", (e) => {
      state.query = e.target.value.trim();
      state.wireLimit = 30;
      renderHighlights();
      renderEditorialSections();
      renderQuakesAndWatch();
      renderWire();
    });

    document.getElementById("date-select").addEventListener("change", (e) => {
      const target = e.target.value;
      const url = new URL(window.location.href);
      if (url.protocol.startsWith("http")) {
        url.searchParams.set("date", target);
        window.history.replaceState({}, "", url);
      }
      loadDate(target);
    });

    window.addEventListener("scroll", () => {
      const h = document.documentElement;
      const pct = (h.scrollTop / (h.scrollHeight - h.clientHeight || 1)) * 100;
      document.getElementById("progress-bar").style.width = `${Math.min(100, Math.max(0, pct))}%`;
    });

    // Init
    applyTheme();
    renderDateSelector();
    renderAllSections();

    // Support ?date=YYYY-MM-DD deep link from WeCom push
    const params = new URLSearchParams(window.location.search);
    const reqDate = params.get("date");
    if (reqDate && reqDate !== state.data.date && window.location.protocol.startsWith("http")) {
      loadDate(reqDate);
    }
  </script>
</body>
</html>
"""
