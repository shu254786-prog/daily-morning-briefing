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
        ("sports", "⚽ 体育赛场", data.sports_news),
        ("medicine", "🧬 医学科学", data.medicine_news),
        ("space_energy", "⚡ 航天能源", data.space_energy_news),
        ("entertainment", "🍉 娱乐八卦", data.entertainment_news),
        ("hot_trends", "🔥 全网热搜", data.hot_trends),
        ("bilibili", "🎬 B站热门视频", data.bilibili_videos),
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
        "hot_trends": [
            {
                "source": t.source,
                "title": t.title,
                "summary": t.summary,
                "link": t.link,
                "rank": t.extra.get("rank", 0),
                "tag": t.extra.get("tag", ""),
            }
            for t in data.hot_trends
        ],
        "bilibili_videos": [
            {
                "title": v.title,
                "link": v.link,
                "tname": v.extra.get("tname", "热门"),
                "owner": v.extra.get("owner", ""),
                "views_str": v.extra.get("views_str", ""),
                "reason": v.extra.get("reason", ""),
                "time": v.published_bjt,
            }
            for v in data.bilibili_videos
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
  <title>全球情报晨报 · Global Briefing</title>
  <style>
    :root {
      --bg-base: #eef2f7;
      --orb-1: rgba(96, 165, 250, 0.28);
      --orb-2: rgba(244, 168, 212, 0.22);
      --orb-3: rgba(110, 231, 183, 0.24);
      --orb-4: rgba(167, 139, 250, 0.18);

      /* Apple Liquid Glass Material (Light) */
      --glass-bg: linear-gradient(135deg, rgba(255, 255, 255, 0.72) 0%, rgba(255, 255, 255, 0.46) 55%, rgba(255, 255, 255, 0.62) 100%);
      --glass-card-bg: linear-gradient(145deg, rgba(255, 255, 255, 0.78) 0%, rgba(255, 255, 255, 0.50) 100%);
      --glass-card-hover: linear-gradient(145deg, rgba(255, 255, 255, 0.92) 0%, rgba(255, 255, 255, 0.68) 100%);
      --glass-pill-bg: rgba(255, 255, 255, 0.54);
      --glass-pill-active: rgba(255, 255, 255, 0.94);
      --glass-border: rgba(255, 255, 255, 0.78);
      --glass-border-subtle: rgba(15, 23, 42, 0.07);
      --glass-inner-glow: inset 0 1px 0 0 rgba(255, 255, 255, 0.92), inset 0 -1px 0 0 rgba(255, 255, 255, 0.25);
      --glass-shadow: 0 10px 36px -10px rgba(15, 23, 42, 0.10), 0 2px 8px -2px rgba(15, 23, 42, 0.04);
      --glass-shadow-hover: 0 18px 44px -12px rgba(15, 23, 42, 0.15), 0 4px 12px -2px rgba(15, 23, 42, 0.06);

      /* Apple System Palette */
      --text: #1d1d1f;
      --text-secondary: #48484a;
      --text-muted: #86868b;
      --accent: #0071e3;
      --accent-soft: rgba(0, 113, 227, 0.11);
      --red: #ff3b30;
      --red-soft: rgba(255, 59, 48, 0.11);
      --green: #248a3d;
      --green-soft: rgba(52, 199, 89, 0.14);
      --orange: #c96a00;
      --orange-soft: rgba(255, 149, 0, 0.13);
      --divider: rgba(29, 29, 31, 0.07);

      --radius-xl: 28px;
      --radius-lg: 22px;
      --radius-md: 16px;
      --radius-sm: 12px;
      --spring: cubic-bezier(0.22, 1, 0.36, 1);
      --font-sans: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    }

    [data-theme="dark"] {
      --bg-base: #060910;
      --orb-1: rgba(37, 99, 235, 0.28);
      --orb-2: rgba(139, 92, 246, 0.22);
      --orb-3: rgba(16, 185, 129, 0.18);
      --orb-4: rgba(236, 72, 153, 0.15);

      /* Apple Liquid Glass Material (Dark) */
      --glass-bg: linear-gradient(135deg, rgba(32, 40, 56, 0.64) 0%, rgba(18, 23, 35, 0.50) 60%, rgba(28, 35, 50, 0.58) 100%);
      --glass-card-bg: linear-gradient(145deg, rgba(38, 47, 66, 0.56) 0%, rgba(22, 28, 42, 0.44) 100%);
      --glass-card-hover: linear-gradient(145deg, rgba(48, 59, 82, 0.72) 0%, rgba(28, 35, 52, 0.58) 100%);
      --glass-pill-bg: rgba(255, 255, 255, 0.07);
      --glass-pill-active: rgba(255, 255, 255, 0.18);
      --glass-border: rgba(255, 255, 255, 0.16);
      --glass-border-subtle: rgba(255, 255, 255, 0.09);
      --glass-inner-glow: inset 0 1px 0 0 rgba(255, 255, 255, 0.22), inset 0 -1px 0 0 rgba(255, 255, 255, 0.05);
      --glass-shadow: 0 14px 40px -12px rgba(0, 0, 0, 0.55), 0 2px 10px rgba(0, 0, 0, 0.30);
      --glass-shadow-hover: 0 22px 50px -14px rgba(0, 0, 0, 0.72), 0 4px 16px rgba(0, 0, 0, 0.42);

      --text: #f5f5f7;
      --text-secondary: #d1d1d6;
      --text-muted: #8e8e93;
      --accent: #0a84ff;
      --accent-soft: rgba(10, 132, 255, 0.18);
      --red: #ff453a;
      --red-soft: rgba(255, 69, 58, 0.18);
      --green: #30d158;
      --green-soft: rgba(48, 209, 88, 0.18);
      --orange: #ff9f0a;
      --orange-soft: rgba(255, 159, 10, 0.18);
      --divider: rgba(255, 255, 255, 0.09);
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    html { scroll-behavior: smooth; }

    body {
      font-family: var(--font-sans);
      background-color: var(--bg-base);
      color: var(--text);
      line-height: 1.65;
      letter-spacing: -0.008em;
      -webkit-font-smoothing: antialiased;
      -moz-osx-font-smoothing: grayscale;
      padding-bottom: 90px;
      min-height: 100vh;
      overflow-x: hidden;
    }

    /* Ambient Luminous Mesh Behind Liquid Glass */
    .ambient-bg {
      position: fixed;
      inset: 0;
      z-index: -1;
      overflow: hidden;
      pointer-events: none;
    }
    .ambient-orb {
      position: absolute;
      border-radius: 50%;
      filter: blur(88px);
      will-change: transform;
      animation: floatOrb 22s ease-in-out infinite alternate;
    }
    .orb-1 { width: 52vw; height: 52vw; max-width: 680px; max-height: 680px; top: -16%; left: -10%; background: var(--orb-1); }
    .orb-2 { width: 46vw; height: 46vw; max-width: 620px; max-height: 620px; top: 12%; right: -12%; background: var(--orb-2); animation-delay: -6s; animation-duration: 26s; }
    .orb-3 { width: 48vw; height: 48vw; max-width: 640px; max-height: 640px; bottom: -18%; left: 18%; background: var(--orb-3); animation-delay: -11s; animation-duration: 28s; }
    .orb-4 { width: 38vw; height: 38vw; max-width: 500px; max-height: 500px; bottom: 20%; right: 16%; background: var(--orb-4); animation-delay: -15s; }

    @keyframes floatOrb {
      0% { transform: translate3d(0, 0, 0) scale(1); }
      50% { transform: translate3d(3%, 4%, 0) scale(1.06); }
      100% { transform: translate3d(-3%, -2%, 0) scale(0.97); }
    }

    a { color: var(--accent); text-decoration: none; transition: opacity 0.18s; }
    a:hover { opacity: 0.8; }

    /* Ultra-thin Reading Progress Hairline */
    #progress-bar {
      position: fixed; top: 0; left: 0; height: 2.5px; width: 0%;
      background: linear-gradient(90deg, #0071e3, #64d2ff, #bf5af2);
      z-index: 1000; transition: width 0.08s linear;
    }

    /* Liquid Glass Surface Helper */
    .glass {
      background: var(--glass-bg);
      backdrop-filter: blur(32px) saturate(190%);
      -webkit-backdrop-filter: blur(32px) saturate(190%);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow), var(--glass-shadow);
    }

    /* Detached Floating Apple Capsule Header */
    .topbar-wrap {
      position: sticky; top: 12px; z-index: 100;
      max-width: 1240px; margin: 14px auto 0; padding: 0 20px;
    }
    .topbar {
      border-radius: 999px;
      padding: 9px 14px 9px 20px;
      display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
    }
    .brand {
      display: flex; align-items: center; gap: 10px;
      font-weight: 700; font-size: 0.98rem; letter-spacing: -0.02em;
      color: var(--text); white-space: nowrap;
    }
    .brand-mark {
      width: 26px; height: 26px; border-radius: 9px;
      background: linear-gradient(145deg, #0a84ff, #5e5ce6);
      display: inline-flex; align-items: center; justify-content: center;
      color: #fff; font-size: 0.85rem;
      box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.45), 0 4px 12px rgba(0, 113, 227, 0.30);
    }
    .brand-sub {
      font-size: 0.72rem; font-weight: 500; color: var(--text-muted);
      letter-spacing: 0.02em;
    }

    .topbar-controls {
      margin-left: auto; display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
    }
    .search-box {
      position: relative; display: flex; align-items: center;
    }
    .search-box svg {
      position: absolute; left: 12px; width: 14px; height: 14px;
      color: var(--text-muted); pointer-events: none;
    }
    .search-box input {
      width: 205px; padding: 7px 14px 7px 34px; border-radius: 999px;
      border: 1px solid var(--glass-border);
      background: var(--glass-pill-bg);
      box-shadow: inset 0 1px 2px rgba(15, 23, 42, 0.04);
      color: var(--text); font-size: 0.83rem; outline: none;
      transition: width 0.25s var(--spring), background 0.2s, border-color 0.2s;
    }
    .search-box input::placeholder { color: var(--text-muted); }
    .search-box input:focus {
      width: 260px; background: var(--glass-pill-active); border-color: var(--accent);
    }

    select.date-select, button.ctrl-btn {
      padding: 7px 13px; border-radius: 999px;
      border: 1px solid var(--glass-border);
      background: var(--glass-pill-bg);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.4);
      color: var(--text); font-size: 0.81rem; font-weight: 550;
      cursor: pointer; outline: none;
      transition: all 0.2s var(--spring);
    }
    select.date-select:hover, button.ctrl-btn:hover {
      background: var(--glass-pill-active);
      transform: translateY(-1px);
    }
    button.icon-btn {
      width: 34px; height: 34px; padding: 0;
      display: inline-flex; align-items: center; justify-content: center;
      font-size: 0.92rem;
    }

    /* Main Layout */
    .container {
      max-width: 1240px; margin: 0 auto; padding: 22px 20px 0;
    }

    /* Hero Liquid Glass Card */
    .hero {
      border-radius: var(--radius-xl);
      padding: 34px 36px 30px;
      margin-bottom: 18px;
      position: relative;
      overflow: hidden;
    }
    .hero::after {
      content: "";
      position: absolute; top: -40%; right: -10%; width: 380px; height: 380px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(255, 255, 255, 0.36) 0%, transparent 70%);
      pointer-events: none;
    }
    [data-theme="dark"] .hero::after {
      background: radial-gradient(circle, rgba(96, 165, 250, 0.14) 0%, transparent 70%);
    }
    .hero-eyebrow {
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
      font-size: 0.78rem; font-weight: 600; color: var(--text-muted);
      margin-bottom: 14px;
    }
    .hero-date-pill {
      display: inline-flex; align-items: center; gap: 6px;
      padding: 4px 12px; border-radius: 999px;
      background: var(--accent-soft); color: var(--accent);
      font-weight: 650;
    }
    .live-dot {
      width: 7px; height: 7px; border-radius: 50%; background: var(--accent);
      box-shadow: 0 0 0 3px var(--accent-soft);
    }
    .hero-stat {
      display: inline-flex; align-items: center; gap: 4px;
      padding: 4px 11px; border-radius: 999px;
      background: var(--glass-pill-bg); border: 1px solid var(--glass-border-subtle);
      color: var(--text-secondary); font-weight: 500;
    }
    .hero-headline {
      font-size: clamp(1.42rem, 2.7vw, 2.05rem);
      font-weight: 700; line-height: 1.34; letter-spacing: -0.028em;
      color: var(--text); max-width: 980px; margin-bottom: 20px;
    }
    .keyword-row { display: flex; gap: 8px; flex-wrap: wrap; }
    .keyword-chip {
      font-size: 0.78rem; font-weight: 600; padding: 5px 13px; border-radius: 999px;
      background: var(--glass-pill-bg); border: 1px solid var(--glass-border);
      color: var(--text-secondary); cursor: pointer;
      transition: all 0.2s var(--spring);
    }
    .keyword-chip:hover {
      background: var(--glass-pill-active); color: var(--accent);
      transform: translateY(-1px);
    }

    /* Floating Segmented Glass Navigation Dock */
    .nav-dock-wrap {
      position: sticky; top: 74px; z-index: 90;
      margin-bottom: 22px;
      display: flex; justify-content: flex-start;
    }
    .nav-strip {
      display: inline-flex; gap: 5px; padding: 5px;
      border-radius: 999px; max-width: 100%;
      overflow-x: auto; scrollbar-width: none;
    }
    .nav-strip::-webkit-scrollbar { display: none; }
    .nav-pill {
      white-space: nowrap; padding: 7px 15px; border-radius: 999px;
      border: 1px solid transparent; background: transparent;
      color: var(--text-secondary); font-size: 0.83rem; font-weight: 600;
      cursor: pointer; transition: all 0.22s var(--spring);
    }
    .nav-pill:hover { color: var(--text); background: var(--glass-pill-bg); }
    .nav-pill.active {
      background: var(--glass-pill-active);
      color: var(--text);
      border-color: var(--glass-border);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8), 0 4px 14px -4px rgba(15, 23, 42, 0.14);
    }
    [data-theme="dark"] .nav-pill.active {
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28), 0 4px 16px rgba(0, 0, 0, 0.45);
    }

    /* Liquid Glass Section Panel */
    .panel {
      border-radius: var(--radius-xl);
      padding: 26px 28px;
      margin-bottom: 22px;
    }
    .panel-header {
      display: flex; align-items: baseline; justify-content: space-between;
      gap: 14px; flex-wrap: wrap; margin-bottom: 18px;
    }
    .panel-title {
      font-size: 1.2rem; font-weight: 700; letter-spacing: -0.02em;
      display: flex; align-items: center; gap: 9px;
    }
    .panel-count {
      font-size: 0.8rem; font-weight: 500; color: var(--text-muted);
    }
    .panel-lead {
      font-size: 0.91rem; color: var(--text-secondary);
      padding: 12px 16px; border-radius: var(--radius-md);
      background: var(--glass-pill-bg);
      border: 1px solid var(--glass-border-subtle);
      margin-bottom: 20px; line-height: 1.65;
    }

    /* Top 5 Spotlight Cards */
    .highlights-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(215px, 1fr)); gap: 14px;
    }
    .highlight-card {
      background: var(--glass-card-bg);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow), 0 4px 16px -6px rgba(15, 23, 42, 0.06);
      border-radius: var(--radius-lg);
      padding: 18px 18px 16px;
      display: flex; flex-direction: column;
      transition: transform 0.28s var(--spring), box-shadow 0.28s var(--spring), background 0.2s;
    }
    .highlight-card:hover {
      transform: translateY(-3px) scale(1.006);
      background: var(--glass-card-hover);
      box-shadow: var(--glass-inner-glow), var(--glass-shadow-hover);
    }
    .hl-top {
      display: flex; align-items: center; justify-content: space-between; margin-bottom: 11px;
    }
    .hl-num {
      font-size: 0.72rem; font-weight: 700; color: var(--text-muted);
      font-variant-numeric: tabular-nums; letter-spacing: 0.04em;
    }
    .badge {
      display: inline-flex; align-items: center; gap: 4px;
      font-size: 0.71rem; font-weight: 650;
      padding: 3px 9px; border-radius: 999px;
    }
    .badge-accent { background: var(--accent-soft); color: var(--accent); }
    .badge-high { background: var(--red-soft); color: var(--red); }
    .badge-mid { background: var(--orange-soft); color: var(--orange); }
    .badge-trend { background: var(--green-soft); color: var(--green); }
    .badge-muted { background: var(--glass-pill-bg); color: var(--text-secondary); border: 1px solid var(--glass-border-subtle); }

    .hl-title {
      font-size: 0.96rem; font-weight: 680; line-height: 1.42; letter-spacing: -0.015em;
      margin-bottom: 8px; color: var(--text);
    }
    .hl-brief {
      font-size: 0.83rem; color: var(--text-secondary); line-height: 1.6;
      flex: 1; margin-bottom: 12px;
    }
    .hl-link { font-size: 0.78rem; font-weight: 600; display: inline-flex; align-items: center; gap: 3px; }

    /* Sub-tabs (Segmented Glass) */
    .sub-tabs {
      display: inline-flex; gap: 4px; flex-wrap: wrap; align-items: center;
      padding: 4px; border-radius: 999px;
      background: var(--glass-pill-bg); border: 1px solid var(--glass-border-subtle);
    }
    .sub-tab {
      padding: 5px 12px; border-radius: 999px; border: none;
      background: transparent; color: var(--text-secondary);
      font-size: 0.77rem; font-weight: 600; cursor: pointer;
      transition: all 0.2s var(--spring);
    }
    .sub-tab:hover { color: var(--text); }
    .sub-tab.active {
      background: var(--glass-pill-active); color: var(--text);
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.10);
    }

    /* 20-Ticker Market Glass Grid */
    .market-grid {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(176px, 1fr)); gap: 11px;
    }
    .mkt-card {
      background: var(--glass-card-bg);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow), 0 3px 12px -4px rgba(15, 23, 42, 0.05);
      border-radius: var(--radius-md);
      padding: 13px 14px;
      font-variant-numeric: tabular-nums;
      transition: transform 0.24s var(--spring), background 0.2s;
    }
    .mkt-card:hover {
      transform: translateY(-2px);
      background: var(--glass-card-hover);
    }
    .mkt-top {
      display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px;
    }
    .mkt-name { font-size: 0.81rem; font-weight: 650; color: var(--text); }
    .mkt-group { font-size: 0.67rem; font-weight: 500; color: var(--text-muted); }
    .mkt-price { font-size: 1.15rem; font-weight: 700; letter-spacing: -0.02em; margin-bottom: 6px; }
    .mkt-unit { font-size: 0.69rem; font-weight: 500; color: var(--text-muted); margin-left: 3px; }
    .mkt-bottom { display: flex; justify-content: space-between; align-items: center; font-size: 0.75rem; }
    .mkt-change { font-weight: 680; padding: 2px 8px; border-radius: 999px; }
    .mkt-date { font-size: 0.68rem; color: var(--text-muted); }

    body.color-cn .up { color: var(--red); background: var(--red-soft); }
    body.color-cn .down { color: var(--green); background: var(--green-soft); }
    body.color-intl .up { color: var(--green); background: var(--green-soft); }
    body.color-intl .down { color: var(--red); background: var(--red-soft); }
    .flat { color: var(--text-muted); background: var(--glass-pill-bg); }

    .market-commentary {
      margin-top: 18px; padding: 15px 18px; border-radius: var(--radius-md);
      background: var(--accent-soft);
      border: 1px solid rgba(0, 113, 227, 0.16);
      color: var(--text); font-size: 0.89rem; line-height: 1.72;
    }
    .market-commentary strong { color: var(--accent); font-weight: 680; }

    /* Deep Editorial Article Cards */
    .articles-grid {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(355px, 1fr)); gap: 16px;
    }
    .article-card {
      background: var(--glass-card-bg);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow), 0 4px 18px -6px rgba(15, 23, 42, 0.06);
      border-radius: var(--radius-lg);
      padding: 20px 21px 18px;
      display: flex; flex-direction: column;
      transition: transform 0.28s var(--spring), box-shadow 0.28s var(--spring), background 0.2s;
    }
    .article-card:hover {
      transform: translateY(-3px);
      background: var(--glass-card-hover);
      box-shadow: var(--glass-inner-glow), var(--glass-shadow-hover);
    }
    .article-tags {
      display: flex; gap: 6px; align-items: center; flex-wrap: wrap; margin-bottom: 10px;
    }
    .article-title {
      font-size: 1.02rem; font-weight: 700; line-height: 1.4; letter-spacing: -0.018em;
      margin-bottom: 10px; color: var(--text);
    }
    .article-summary {
      font-size: 0.88rem; color: var(--text-secondary); line-height: 1.74;
      flex: 1; margin-bottom: 14px;
    }
    .source-links {
      display: flex; gap: 7px; flex-wrap: wrap; padding-top: 12px;
      border-top: 1px solid var(--divider);
    }
    .source-pill {
      font-size: 0.74rem; font-weight: 600; padding: 4px 11px; border-radius: 999px;
      background: var(--glass-pill-bg); border: 1px solid var(--glass-border);
      color: var(--accent); transition: all 0.2s var(--spring);
    }
    .source-pill:hover {
      background: var(--accent); color: #fff; border-color: var(--accent); opacity: 1;
    }

    /* AI Domain Insights Cockpit (8 Domains At-a-Glance) */
    .insights-grid {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 14px;
    }
    .insight-card {
      background: var(--glass-card-bg);
      border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow), 0 6px 22px -8px rgba(15, 23, 42, 0.08);
      border-radius: var(--radius-lg);
      padding: 18px 19px 16px;
      display: flex; flex-direction: column;
      cursor: pointer;
      transition: transform 0.28s var(--spring), box-shadow 0.28s var(--spring), background 0.2s;
    }
    .insight-card:hover {
      transform: translateY(-3px) scale(1.008);
      background: var(--glass-card-hover);
      box-shadow: var(--glass-inner-glow), var(--glass-shadow-hover);
    }
    .ins-head {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      margin-bottom: 10px;
    }
    .ins-domain {
      font-size: 0.96rem; font-weight: 720; display: flex; align-items: center; gap: 7px;
      color: var(--text);
    }
    .ins-body {
      font-size: 0.85rem; color: var(--text-secondary); line-height: 1.68;
      flex: 1; margin-bottom: 12px;
    }
    .ins-foot {
      font-size: 0.76rem; font-weight: 620; color: var(--accent);
      display: flex; align-items: center; justify-content: space-between;
      padding-top: 9px; border-top: 1px solid var(--divider);
    }

    /* Hot Search & Bilibili Gossip Video Hub */
    .trend-list { display: flex; flex-direction: column; gap: 7px; }
    .trend-row {
      display: flex; align-items: center; gap: 11px; padding: 10px 13px;
      border-radius: var(--radius-md);
      background: var(--glass-card-bg); border: 1px solid var(--glass-border-subtle);
      transition: background 0.16s, transform 0.2s var(--spring);
    }
    .trend-row:hover { background: var(--glass-card-hover); transform: translateX(3px); }
    .trend-rank {
      min-width: 26px; height: 26px; border-radius: 8px;
      display: inline-flex; align-items: center; justify-content: center;
      font-size: 0.76rem; font-weight: 800; font-variant-numeric: tabular-nums;
      background: var(--glass-pill-bg); color: var(--text-muted);
    }
    .trend-rank.top3 {
      background: linear-gradient(135deg, #ff3b30, #ff9500);
      color: #fff; box-shadow: 0 3px 10px rgba(255, 59, 48, 0.28);
    }
    .trend-main { flex: 1; min-width: 0; }
    .trend-title {
      font-size: 0.88rem; font-weight: 640; color: var(--text); display: block;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .trend-title:hover { color: var(--accent); opacity: 1; }
    .trend-meta { font-size: 0.72rem; color: var(--text-muted); margin-top: 2px; }

    .video-grid {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px;
    }
    .video-card {
      display: flex; flex-direction: column; padding: 13px 14px;
      border-radius: var(--radius-md);
      background: var(--glass-card-bg); border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow);
      transition: transform 0.24s var(--spring), background 0.18s;
      color: var(--text);
    }
    .video-card:hover {
      transform: translateY(-2px); background: var(--glass-card-hover); opacity: 1;
    }
    .video-top {
      display: flex; align-items: center; justify-content: space-between; gap: 6px;
      margin-bottom: 7px; font-size: 0.71rem;
    }
    .video-title {
      font-size: 0.87rem; font-weight: 660; line-height: 1.42; color: var(--text);
      margin-bottom: 8px; flex: 1;
    }
    .video-foot {
      font-size: 0.72rem; color: var(--text-muted);
      display: flex; justify-content: space-between; align-items: center; gap: 6px;
    }

    /* Two-Column Earthquakes + Today Watch */
    .two-col {
      display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 20px; margin-bottom: 22px;
    }
    .quake-list { display: flex; flex-direction: column; gap: 9px; }
    .quake-row {
      display: flex; align-items: center; gap: 12px; padding: 11px 14px;
      border-radius: var(--radius-md);
      background: var(--glass-card-bg); border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow);
    }
    .quake-mag {
      min-width: 56px; text-align: center; font-weight: 750; font-size: 0.9rem;
      padding: 6px 9px; border-radius: 11px; font-variant-numeric: tabular-nums;
    }
    .mag-severe { background: var(--red-soft); color: var(--red); }
    .mag-mod { background: var(--orange-soft); color: var(--orange); }
    .mag-light { background: var(--glass-pill-bg); color: var(--text-secondary); }
    .quake-info { flex: 1; min-width: 0; }
    .quake-place { font-size: 0.88rem; font-weight: 650; color: var(--text); }
    .quake-meta { font-size: 0.75rem; color: var(--text-muted); margin-top: 2px; }

    .watch-list { display: flex; flex-direction: column; gap: 11px; }
    .watch-item {
      padding: 14px 16px; border-radius: var(--radius-md);
      background: var(--glass-card-bg); border: 1px solid var(--glass-border);
      box-shadow: var(--glass-inner-glow);
      position: relative; overflow: hidden;
    }
    .watch-item::before {
      content: ""; position: absolute; left: 0; top: 10px; bottom: 10px; width: 3px;
      border-radius: 3px; background: var(--accent);
    }
    .watch-topic { font-size: 0.92rem; font-weight: 680; margin-bottom: 4px; padding-left: 4px; }
    .watch-detail { font-size: 0.84rem; color: var(--text-secondary); padding-left: 4px; line-height: 1.62; }

    /* Raw Global Intelligence Wire */
    .wire-list { display: flex; flex-direction: column; gap: 8px; }
    .wire-row {
      display: flex; align-items: flex-start; gap: 12px; padding: 12px 15px;
      border-radius: var(--radius-md);
      background: var(--glass-card-bg); border: 1px solid var(--glass-border-subtle);
      transition: background 0.18s, transform 0.2s var(--spring);
    }
    .wire-row:hover {
      background: var(--glass-card-hover);
      transform: translateX(3px);
    }
    .wire-cat {
      white-space: nowrap; font-size: 0.71rem; font-weight: 650;
      padding: 3px 10px; border-radius: 999px;
      background: var(--glass-pill-bg); border: 1px solid var(--glass-border);
      color: var(--text-secondary); margin-top: 2px;
    }
    .wire-main { flex: 1; min-width: 0; }
    .wire-title {
      font-size: 0.9rem; font-weight: 630; color: var(--text); display: block; margin-bottom: 3px;
      line-height: 1.45;
    }
    .wire-title:hover { color: var(--accent); opacity: 1; }
    .wire-summary { font-size: 0.8rem; color: var(--text-muted); margin-bottom: 5px; line-height: 1.55; }
    .wire-meta { font-size: 0.72rem; color: var(--text-muted); display: flex; gap: 12px; flex-wrap: wrap; }

    .load-more-btn {
      display: block; width: 100%; margin-top: 16px; padding: 12px;
      border-radius: 999px; border: 1px solid var(--glass-border);
      background: var(--glass-pill-bg); color: var(--accent);
      font-size: 0.85rem; font-weight: 650; cursor: pointer;
      transition: all 0.2s var(--spring);
    }
    .load-more-btn:hover { background: var(--glass-pill-active); transform: translateY(-1px); }

    .empty-state {
      text-align: center; padding: 36px 16px; color: var(--text-muted); font-size: 0.89rem;
    }
    .footer {
      max-width: 1240px; margin: 30px auto 0; padding: 0 20px;
      text-align: center; font-size: 0.76rem; color: var(--text-muted);
    }

    @media (max-width: 920px) {
      .two-col { grid-template-columns: 1fr; }
      .articles-grid { grid-template-columns: 1fr; }
    }
    @media (max-width: 680px) {
      .topbar-wrap { top: 8px; padding: 0 12px; }
      .topbar { border-radius: 22px; padding: 10px 14px; gap: 10px; }
      .brand-sub { display: none; }
      .container { padding: 16px 12px 0; }
      .hero { padding: 22px 20px; border-radius: 24px; }
      .panel { padding: 18px 16px; border-radius: 22px; }
      .search-box input { width: 145px; }
      .search-box input:focus { width: 185px; }
      .market-grid { grid-template-columns: repeat(2, 1fr); }
      .nav-dock-wrap { top: 108px; }
      .sub-tabs { border-radius: 16px; }
    }
  </style>
</head>
<body class="color-cn">
  <div id="progress-bar"></div>

  <!-- Luminous Ambient Light Orbs for Liquid Glass Refraction -->
  <div class="ambient-bg" aria-hidden="true">
    <div class="ambient-orb orb-1"></div>
    <div class="ambient-orb orb-2"></div>
    <div class="ambient-orb orb-3"></div>
    <div class="ambient-orb orb-4"></div>
  </div>

  <!-- Floating Apple Liquid Glass Header -->
  <div class="topbar-wrap">
    <header class="topbar glass">
      <div class="brand">
        <span class="brand-mark">✦</span>
        <span>全球情报晨报</span>
        <span class="brand-sub">Global Briefing</span>
      </div>

      <div class="topbar-controls">
        <div class="search-box">
          <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="9" cy="9" r="6"></circle>
            <path d="M13.8 13.8L18 18" stroke-linecap="round"></path>
          </svg>
          <input id="global-search" type="search" placeholder="搜索全部报道与情报..." />
        </div>
        <select id="date-select" class="date-select" title="切换历史早报日期"></select>
        <button id="color-toggle" class="ctrl-btn" title="切换涨跌配色">红涨绿跌</button>
        <button id="theme-toggle" class="ctrl-btn icon-btn" title="切换深色/浅色模式">☾</button>
      </div>
    </header>
  </div>

  <main class="container">
    <!-- Hero Card -->
    <section class="hero glass" id="hero-section"></section>

    <!-- Floating Segmented Glass Navigation -->
    <div class="nav-dock-wrap">
      <nav class="nav-strip glass" id="nav-strip"></nav>
    </div>

    <!-- AI 8-Domain Synthesis Cockpit (Dedicated Panel!) -->
    <section class="panel glass" id="sec-ai-insights"></section>

    <!-- Top Highlights -->
    <section class="panel glass" id="sec-highlights"></section>

    <!-- Global 20-Ticker Market Dashboard -->
    <section class="panel glass" id="sec-markets"></section>

    <!-- AI 8 Deep Editorial Sections -->
    <div id="editorial-sections"></div>

    <!-- Domestic Hot Search & Bilibili Gossip Video Hub -->
    <div class="two-col" id="sec-gossip-hub">
      <section class="panel glass" id="sec-hot-trends" style="margin-bottom:0"></section>
      <section class="panel glass" id="sec-bili-videos" style="margin-bottom:0"></section>
    </div>

    <!-- Earthquakes + Today Watch -->
    <div class="two-col" id="sec-quake-watch">
      <section class="panel glass" id="sec-quakes" style="margin-bottom:0"></section>
      <section class="panel glass" id="sec-watch" style="margin-bottom:0"></section>
    </div>

    <!-- Full Searchable Global Raw Intelligence Wire -->
    <section class="panel glass" id="sec-wire"></section>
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
      trendSource: "全部",
      wireCat: "all",
      wireLimit: 36,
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
      document.getElementById("theme-toggle").textContent = state.theme === "dark" ? "☀" : "☾";
      document.body.classList.toggle("color-cn", state.colorMode === "cn");
      document.body.classList.toggle("color-intl", state.colorMode === "intl");
      document.getElementById("color-toggle").textContent = state.colorMode === "cn" ? "红涨绿跌" : "绿涨红跌";
    }

    function renderDateSelector() {
      const sel = document.getElementById("date-select");
      const list = state.archive.length ? state.archive : [{ date: state.data.date, headline: "" }];
      sel.innerHTML = list
        .map(item => `<option value="${esc(item.date)}" ${item.date === state.data.date ? "selected" : ""}>${esc(item.date)}</option>`)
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
        <div class="hero-eyebrow">
          <span class="hero-date-pill"><span class="live-dot"></span>${esc(d.date)} · 晨报特刊</span>
          <span class="hero-stat">${stats.succeeded_sources || 0} 个全球信源</span>
          <span class="hero-stat">${totalArticles} 篇 AI 深度解读 · ${stats.total_items || 0} 条情报</span>
          <span class="hero-stat">${esc(d.generated_at)}</span>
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
        { id: "all", label: "全部总览" },
        { id: "ai_insights", label: "🧠 AI 全域分析" },
        { id: "markets", label: "全球行情" },
        ...sections.map(s => ({ id: s.id, label: `${s.icon || ""} ${s.title.split("（")[0]}`.trim() })),
        { id: "gossip_hub", label: "🎬 热搜与吃瓜视频" },
        { id: "quake_watch", label: "震情与议程" },
        { id: "wire", label: `原始情报库 (${(state.data.raw_wire || []).length})` },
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
          const dock = document.querySelector(".nav-dock-wrap");
          window.scrollTo({ top: Math.max(0, dock.offsetTop - 80), behavior: "smooth" });
        });
      });
    }

    function renderAiInsights() {
      const list = ((state.data.briefing && state.data.briefing.domain_insights) || []).filter(matchesQueryObj);
      const el = document.getElementById("sec-ai-insights");
      if (!list.length) {
        el.style.display = "none";
        return;
      }
      el.innerHTML = `
        <div class="panel-header">
          <div class="panel-title">🧠 AI 全领域深度复盘 <span class="panel-count">一屏看懂各领域到底发生了什么</span></div>
        </div>
        <div class="insights-grid">
          ${list.map(ins => `
            <article class="insight-card" data-jump="${esc(ins.section_id || "all")}">
              <div class="ins-head">
                <div class="ins-domain"><span>${esc(ins.icon || "✦")}</span><span>${esc(ins.domain)}</span></div>
                ${ins.mood ? `<span class="badge badge-accent">${esc(ins.mood)}</span>` : ""}
              </div>
              <p class="ins-body">${esc(ins.what_happened)}</p>
              <div class="ins-foot">
                <span>点击展开本领域全部报道</span>
                <span>→</span>
              </div>
            </article>
          `).join("")}
        </div>
      `;
      el.querySelectorAll(".insight-card").forEach(card => {
        card.addEventListener("click", () => {
          const target = card.getAttribute("data-jump");
          if (target) {
            state.activeSection = target;
            renderNavStrip();
            renderVisibility();
            const dock = document.querySelector(".nav-dock-wrap");
            window.scrollTo({ top: Math.max(0, dock.offsetTop - 80), behavior: "smooth" });
          }
        });
      });
    }

    function renderGossipHub() {
      const trends = (state.data.hot_trends || []).filter(matchesQueryObj);
      const sources = ["全部", ...Array.from(new Set(trends.map(t => t.source)))];
      const filteredTrends = state.trendSource === "全部" ? trends : trends.filter(t => t.source === state.trendSource);
      const videos = (state.data.bilibili_videos || []).filter(matchesQueryObj);

      const trendEl = document.getElementById("sec-hot-trends");
      trendEl.innerHTML = `
        <div class="panel-header">
          <div class="panel-title">🔥 全网实时热搜吃瓜榜 <span class="panel-count">${filteredTrends.length} 条</span></div>
          <div class="sub-tabs" id="trend-tabs">
            ${sources.map(s => `<button class="sub-tab ${state.trendSource === s ? "active" : ""}" data-src="${esc(s)}">${esc(s)}</button>`).join("")}
          </div>
        </div>
        ${filteredTrends.length ? `
          <div class="trend-list">
            ${filteredTrends.slice(0, 18).map((t, idx) => `
              <div class="trend-row">
                <span class="trend-rank ${idx < 3 ? "top3" : ""}">${String(idx + 1).padStart(2, "0")}</span>
                <div class="trend-main">
                  <a class="trend-title" href="${esc(t.link)}" target="_blank" rel="noopener">${esc(t.title)}</a>
                  <div class="trend-meta">${esc(t.source)} · ${esc(t.summary)}</div>
                </div>
              </div>
            `).join("")}
          </div>
        ` : `<div class="empty-state">暂无匹配热搜</div>`}
      `;
      trendEl.querySelectorAll("#trend-tabs .sub-tab").forEach(btn => {
        btn.addEventListener("click", () => {
          state.trendSource = btn.getAttribute("data-src");
          renderGossipHub();
        });
      });

      const vidEl = document.getElementById("sec-bili-videos");
      vidEl.innerHTML = `
        <div class="panel-header">
          <div class="panel-title">🎬 B站当下热门视频 <span class="panel-count">吃瓜 · 娱乐 · 热点直达</span></div>
        </div>
        ${videos.length ? `
          <div class="video-grid">
            ${videos.slice(0, 14).map(v => `
              <a class="video-card" href="${esc(v.link)}" target="_blank" rel="noopener">
                <div class="video-top">
                  <span class="badge badge-muted">${esc(v.tname || "热门")}</span>
                  <span style="color:var(--accent);font-weight:650">▶ ${esc(v.views_str)}</span>
                </div>
                <div class="video-title">${esc(v.title)}</div>
                <div class="video-foot">
                  <span>UP: ${esc(v.owner)}</span>
                  <span>${esc(v.reason || v.time)}</span>
                </div>
              </a>
            `).join("")}
          </div>
        ` : `<div class="empty-state">暂无匹配视频</div>`}
      `;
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
          <div class="panel-title">今日焦点</div>
          <span class="panel-count">30 秒掌握隔夜全球核心主线</span>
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
              ${h.url ? `<a class="hl-link" href="${esc(h.url)}" target="_blank" rel="noopener">阅读原文 ↗</a>` : ""}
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
          <div class="panel-title">全球跨市场行情 <span class="panel-count">${markets.length} 项核心指标</span></div>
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
        ${commentary ? `<div class="market-commentary"><strong>跨市场联动复盘 · </strong>${esc(commentary)}</div>` : ""}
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
      return JSON.stringify(obj).toLowerCase().includes(state.query.toLowerCase());
    }

    function importanceBadge(imp) {
      if (imp === "重大") return `<span class="badge badge-high">重大</span>`;
      if (imp === "趋势") return `<span class="badge badge-trend">趋势</span>`;
      return `<span class="badge badge-mid">${esc(imp || "关注")}</span>`;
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
          <section class="panel glass editorial-sec" data-sec-id="${esc(sec.id)}" style="${displayStyle}">
            <div class="panel-header">
              <div class="panel-title">${esc(sec.icon || "")} ${esc(sec.title)} <span class="panel-count">${items.length} 篇深度报道</span></div>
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
          <div class="panel-title">🌋 全球震情监测</div>
          <span class="panel-count">USGS M4.5+ · ${quakes.length} 次</span>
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
                      ${esc(q.time_bjt)} · 深度 ${q.depth_km !== null ? esc(q.depth_km) + "km" : "未知"}
                      ${q.tsunami_alert ? ' · <strong style="color:var(--red)">海啸预警</strong>' : ""}
                    </div>
                  </div>
                  ${q.link ? `<a class="source-pill" href="${esc(q.link)}" target="_blank" rel="noopener">USGS ↗</a>` : ""}
                </div>
              `;
            }).join("")}
          </div>
        ` : `<div class="empty-state">过去 24 小时无 M4.5+ 显著地震</div>`}
      `;

      document.getElementById("sec-watch").innerHTML = `
        <div class="panel-header">
          <div class="panel-title">今日重点关注</div>
          <span class="panel-count">后续跟踪议程</span>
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
          <div class="panel-title">全球原始情报流 <span class="panel-count">${filtered.length} 条可直达原文</span></div>
        </div>
        <div class="sub-tabs" id="wire-tabs" style="margin-bottom:16px">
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
                    <span>${esc(it.source)}</span>
                    <span>${esc(it.time)}</span>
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
      const hasInsights = ((state.data.briefing && state.data.briefing.domain_insights) || []).length > 0;
      document.getElementById("sec-ai-insights").style.display = (hasInsights && (s === "all" || s === "ai_insights")) ? "" : "none";
      document.getElementById("sec-highlights").style.display = s === "all" ? "" : "none";
      document.getElementById("sec-markets").style.display = (s === "all" || s === "markets") ? "" : "none";
      document.getElementById("sec-gossip-hub").style.display = (s === "all" || s === "gossip_hub" || s === "entertainment") ? "" : "none";
      document.getElementById("sec-quake-watch").style.display = (s === "all" || s === "quake_watch") ? "" : "none";
      document.getElementById("sec-wire").style.display = (s === "all" || s === "wire") ? "" : "none";
      renderEditorialSections();
    }

    function renderFooter() {
      const d = state.data;
      document.getElementById("footer-info").textContent =
        `Global Morning Briefing · 更新于 ${d.generated_at} · 覆盖 ${d.stats?.succeeded_sources || 0} 个全球与国内信源 · Powered by GitHub Actions & Gemini`;
    }

    function renderAllSections() {
      renderHero();
      renderNavStrip();
      renderAiInsights();
      renderHighlights();
      renderMarkets();
      renderEditorialSections();
      renderGossipHub();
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
        alert(`加载 ${dateStr} 历史早报失败：${err}`);
        renderDateSelector();
      }
    }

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
      state.wireLimit = 36;
      renderAiInsights();
      renderHighlights();
      renderEditorialSections();
      renderGossipHub();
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
      const pct = (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)) * 100;
      document.getElementById("progress-bar").style.width = `${Math.min(100, Math.max(0, pct))}%`;
    });

    applyTheme();
    renderDateSelector();
    renderAllSections();

    const params = new URLSearchParams(window.location.search);
    const reqDate = params.get("date");
    if (reqDate && reqDate !== state.data.date && window.location.protocol.startsWith("http")) {
      loadDate(reqDate);
    }
  </script>
</body>
</html>
"""
