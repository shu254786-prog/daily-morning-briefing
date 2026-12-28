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
    html_content = render_html(payload, sorted_index)
    index_html_path = output_dir / "index.html"
    index_html_path.write_text(html_content, encoding="utf-8")
    _copy_cover_media(output_dir)
    logger.info("Static briefing site generated at: %s", index_html_path)
    return index_html_path


def _read_xiaxia_asset(name: str) -> str:
    path = Path(__file__).resolve().parent / "xiaxia" / name
    return path.read_text(encoding="utf-8")


def _copy_cover_media(output_dir: Path) -> None:
    src_dir = Path(__file__).resolve().parent / "media"
    dest_dir = output_dir / "media"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for name in ("cover-ocean.mp4", "cover-ocean.jpg", "cover-ocean-desktop.mp4", "cover-ocean-desktop.jpg"):
        src = src_dir / name
        if src.exists():
            dest = dest_dir / name
            if not dest.exists() or dest.stat().st_size != src.stat().st_size:
                dest.write_bytes(src.read_bytes())


def render_html(payload: Dict[str, Any], archive_index: List[Dict[str, Any]]) -> str:
    """Render the self-contained HTML document from a briefing payload."""
    return (
        _HTML_TEMPLATE.replace("__INITIAL_BRIEFING_JSON__", _safe_json_for_html(payload))
        .replace("__ARCHIVE_INDEX_JSON__", _safe_json_for_html(archive_index))
        .replace("__XIAXIA_LENS_JS__", _read_xiaxia_asset("37-nav-lens.js"))
        .replace("__XIAXIA_SOUND_JS__", _read_xiaxia_asset("nav-sound.js"))
        .replace("__COVER_OCEAN_JS__", (Path(__file__).resolve().parent / "cover_ocean.js").read_text(encoding="utf-8"))
    )


def rebuild_html_from_archive(output_dir: Path) -> Path:
    """Re-render `index.html` from the latest archived JSON without refetching sources."""
    data_dir = output_dir / "data"
    index_path = data_dir / "index.json"
    archive_index: List[Dict[str, Any]] = []
    if index_path.exists():
        loaded = json.loads(index_path.read_text(encoding="utf-8"))
        if isinstance(loaded, list):
            archive_index = loaded
    if not archive_index:
        raise FileNotFoundError(f"No archive index found in {data_dir}")
    latest_date = str(archive_index[0]["date"])
    payload = json.loads((data_dir / f"{latest_date}.json").read_text(encoding="utf-8"))
    html_content = render_html(payload, archive_index)
    index_html_path = output_dir / "index.html"
    index_html_path.write_text(html_content, encoding="utf-8")
    _copy_cover_media(output_dir)
    logger.info("Static briefing site rebuilt from archive %s at: %s", latest_date, index_html_path)
    return index_html_path


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>全球情报晨报 · Global Morning Briefing</title>
  <link rel="icon" href="data:," />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Inter:wght@400;500;600;700&family=Noto+Serif+SC:wght@500;600;700&display=swap" rel="stylesheet" />
  <script>
    (function () {
      try {
        var theme = localStorage.getItem("gb_theme") || "light";
        var color = localStorage.getItem("gb_color") || "cn";
        document.documentElement.setAttribute("data-theme", theme);
        document.documentElement.setAttribute("data-color", color);
        document.documentElement.classList.add("js");
        if (sessionStorage.getItem("gb_cover_entered") !== "1") {
          document.documentElement.classList.add("cover-locked");
        }
      } catch (e) {}
    })();
  </script>
  <style>
    :root {
      --paper: #f3efe6;
      --paper-2: #ebe6db;
      --ink: #171614;
      --ink-2: #3d3a34;
      --muted: #6f6a62;
      --rule: #d4cfc3;
      --rule-strong: #171614;
      --accent: #8f2d24;
      --accent-soft: rgba(143, 45, 36, 0.10);
      --capsule: #171614;
      --capsule-ink: #f3efe6;
      --capsule-muted: rgba(243, 239, 230, 0.62);
      --capsule-line: rgba(243, 239, 230, 0.16);
      --up: #8f2d24;
      --down: #2f6b45;
      --flat: #6f6a62;
      --nav-h: 78px;
      --serif: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
      --sans: Inter, "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", system-ui, sans-serif;
      --mono: "IBM Plex Mono", "WenQuanYi Micro Hei Mono", ui-monospace, monospace;
      --ease: cubic-bezier(0.22, 1, 0.36, 1);
      --spring: cubic-bezier(0.22, 1.14, 0.36, 1);
    }

    [data-theme="dark"] {
      --paper: #111110;
      --paper-2: #1a1917;
      --ink: #edeae3;
      --ink-2: #c9c4b8;
      --muted: #9a9488;
      --rule: #2c2b28;
      --rule-strong: #edeae3;
      --accent: #d4786a;
      --accent-soft: rgba(212, 120, 106, 0.14);
      --capsule: #1c1b19;
      --capsule-ink: #edeae3;
      --capsule-muted: rgba(237, 234, 227, 0.58);
      --capsule-line: rgba(237, 234, 227, 0.14);
      --up: #d4786a;
      --down: #7dba90;
      --flat: #9a9488;
    }

    html[data-color="intl"] { --up: #2f6b45; --down: #8f2d24; }
    html[data-theme="dark"][data-color="intl"] { --up: #7dba90; --down: #d4786a; }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    html { scroll-behavior: smooth; }
    @media (prefers-reduced-motion: reduce) {
      html { scroll-behavior: auto; }
      *, *::before, *::after {
        animation: none !important;
        transition: none !important;
      }
    }

    body {
      font-family: var(--sans);
      background: var(--paper);
      color: var(--ink);
      line-height: 1.65;
      min-height: 100vh;
      overflow-x: hidden;
      -webkit-font-smoothing: antialiased;
    }
    body::before {
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      z-index: 0;
      opacity: 0.035;
      background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='140' height='140' filter='url(%23n)' opacity='.55'/%3E%3C/svg%3E");
    }
    .page, .footer { position: relative; z-index: 1; }

    a { color: inherit; text-decoration: none; }
    button, select, input { font: inherit; color: inherit; }
    img { max-width: 100%; }

    #progress-bar {
      position: fixed; top: 0; left: 0; height: 2px; width: 0;
      background: var(--accent); z-index: 1200;
    }

    .site-nav {
      position: sticky; top: 0; z-index: 100;
      padding: 12px 18px 10px;
      background: color-mix(in srgb, var(--paper) 88%, transparent);
      transition: transform 0.32s cubic-bezier(0.22, 1, 0.36, 1);
    }
    .capsule {
      max-width: 1180px; margin: 0 auto;
      background: var(--capsule); color: var(--capsule-ink);
      border: 1px solid var(--capsule-line);
      border-radius: 999px;
      min-height: 52px;
      padding: 8px 10px 8px 16px;
      display: flex; align-items: center; gap: 10px;
      box-shadow: 0 10px 28px rgba(23, 22, 20, 0.14);
    }
    .brand {
      display: flex; flex-direction: column; justify-content: center;
      min-width: 0; flex: 0 0 auto;
    }
    .brand-kicker {
      font-size: 9px; letter-spacing: 0.18em; text-transform: uppercase;
      color: var(--capsule-muted); font-weight: 600;
    }
    .brand-name {
      font-family: var(--serif); font-size: 15px; font-weight: 600;
      letter-spacing: 0.02em; line-height: 1.2; white-space: nowrap;
    }
    .capsule-chapters {
      position: relative;
      display: flex; align-items: center; gap: 2px;
      overflow-x: auto; scrollbar-width: none; min-width: 0; flex: 1 1 auto;
    }
    .capsule-chapters::-webkit-scrollbar { display: none; }
    .chap-ink {
      position: absolute; top: 0; left: 0; height: 28px;
      border-radius: 999px; pointer-events: none; z-index: 0;
      opacity: 0; transform: translate3d(0, 0, 0);
      will-change: transform, width;
    }
    .chap-ink.is-ready { opacity: 1; }
    .capsule-chapters .chap-ink { background: rgba(243, 239, 230, 0.12); }
    .chap-link {
      position: relative; z-index: 1;
      border: 0; background: transparent; color: var(--capsule-muted);
      font-size: 12px; font-weight: 550; letter-spacing: 0.04em;
      padding: 6px 7px; border-radius: 999px; cursor: pointer; white-space: nowrap;
      transition: color 0.22s var(--ease), transform 0.28s var(--spring);
    }
    .chap-link:active { transform: scale(0.96); }
    .chap-link:hover, .chap-link.active { color: var(--capsule-ink); }
    .chap-link.active { background: transparent; }
    .capsule-tools {
      display: flex; align-items: center; gap: 6px; flex: 0 0 auto; margin-left: auto;
    }
    .search-box { position: relative; display: flex; align-items: center; }
    .search-box svg {
      position: absolute; left: 10px; width: 13px; height: 13px;
      color: var(--capsule-muted); pointer-events: none;
    }
    .search-box input {
      width: 128px; padding: 7px 10px 7px 30px;
      border-radius: 999px; border: 1px solid var(--capsule-line);
      background: rgba(243, 239, 230, 0.06); color: var(--capsule-ink);
      font-size: 12px; outline: none;
    }
    .search-box input::placeholder { color: var(--capsule-muted); }
    .search-box input:focus { width: 168px; border-color: rgba(243, 239, 230, 0.38); }
    select.date-select, button.ctrl-btn {
      border: 1px solid var(--capsule-line);
      background: transparent; color: var(--capsule-ink);
      border-radius: 999px; padding: 6px 10px;
      font-size: 12px; cursor: pointer; outline: none;
      transition: transform 0.3s var(--spring), border-color 0.2s var(--ease);
    }
    select.date-select:active, button.ctrl-btn:active { transform: scale(0.96); }
    select.date-select.is-switching { animation: date-spring 0.44s var(--spring); }
    @keyframes date-spring {
      0% { transform: scale(1); }
      40% { transform: scale(0.955); }
      100% { transform: scale(1); }
    }
    select.date-select { max-width: 118px; }
    select.date-select option { color: #171614; background: #f3efe6; }
    button.ctrl-btn:hover, select.date-select:hover { border-color: rgba(243, 239, 230, 0.4); }
    button.icon-btn { width: 32px; height: 32px; padding: 0; }

    .mobile-chapters {
      position: relative;
      display: none; max-width: 1180px; margin: 8px auto 0;
      gap: 4px; overflow-x: auto; scrollbar-width: none;
      padding-bottom: 2px;
    }
    .mobile-chapters::-webkit-scrollbar { display: none; }
    .mobile-chapters .chap-ink { background: var(--ink); }
    .mobile-chapters .chap-link {
      color: var(--muted); border: 1px solid var(--rule); background: var(--paper);
    }
    .mobile-chapters .chap-link.active {
      color: var(--paper); background: transparent; border-color: transparent;
    }

    .chapter-rail {
      position: fixed; right: 16px; top: 50%; transform: translateY(-50%);
      z-index: 80; display: flex; flex-direction: column; gap: 11px;
    }
    .rail-dot {
      width: 8px; height: 8px; border-radius: 50%;
      border: 1px solid var(--ink); background: transparent;
      cursor: pointer; position: relative; padding: 0;
    }
    .rail-dot.active { background: var(--accent); border-color: var(--accent); }
    .rail-dot span {
      position: absolute; right: 16px; top: 50%; transform: translateY(-50%);
      white-space: nowrap; font-size: 11px; letter-spacing: 0.08em;
      color: var(--ink); background: var(--paper); padding: 2px 0;
      opacity: 0; pointer-events: none; transition: opacity 0.18s var(--ease);
    }
    .rail-dot:hover span, .rail-dot:focus-visible span { opacity: 1; }

    .page {
      max-width: 1180px; margin: 0 auto; padding: 8px 28px 80px;
    }

    .archive-banner {
      margin: 8px 0 18px; padding: 10px 0;
      border-top: 1px solid var(--rule); border-bottom: 1px solid var(--rule);
      color: var(--accent); font-size: 13px;
    }

    .masthead { padding: 0 0 8px; }
    html.cover-locked:not(.cover-dive),
    html.cover-locked:not(.cover-dive) body {
      overflow: hidden;
      height: 100%;
      overscroll-behavior: none;
    }
    html.cover-locked.cover-dive,
    html.cover-locked.cover-dive body {
      overflow-x: hidden;
      overflow-y: auto;
      height: auto;
      overscroll-behavior: none;
    }
    .cover-dive-spacer {
      display: none;
      pointer-events: none;
      height: 0;
    }
    html.cover-dive .cover-dive-spacer {
      display: block;
      height: 240vh;
    }
    .cover {
      position: relative;
      width: 100vw;
      margin-left: calc(50% - 50vw);
      min-height: calc(100svh - var(--nav-h) - 8px);
      display: flex;
      flex-direction: column;
      justify-content: center;
      padding: 56px max(28px, calc(50vw - 590px)) 64px;
      overflow: hidden;
      border-bottom: 1px solid var(--rule);
      cursor: default;
    }
    html.cover-locked .site-nav,
    html.cover-locked .chapter-rail { display: none; }
    html.cover-locked #hero-section.reveal {
      opacity: 1 !important;
      transform: none !important;
    }
    html.cover-locked .footer { visibility: hidden; }
    html.cover-locked .cover {
      position: fixed;
      inset: 0;
      z-index: 180;
      width: 100%;
      margin: 0;
      min-height: 100svh;
      justify-content: flex-start;
      padding: 18vh max(28px, calc(50vw - 590px)) 64px;
      border: 0;
      background: #1a2430;
      color: #f7f1e6;
      cursor: pointer;
    }
    html:not(.cover-locked) .cover { display: none; }
    html.cover-locked .cover-title,
    html.cover-locked .cover-date,
    html.cover-locked .cover-lead,
    html.cover-locked .cover-kicker,
    html.cover-locked .cover-enter { cursor: default; }
    .cover-ocean {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      display: block;
      object-fit: cover;
      object-position: center 62%;
      z-index: 0;
      pointer-events: none;
      background: #1a2430 url("media/cover-ocean.jpg") center 62% / cover no-repeat;
    }
    .cover-ocean-gl {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      display: none;
      z-index: 0;
      pointer-events: none;
    }
    .cover-enter-scroll { display: none; }
    @media (min-width: 861px) {
      .cover-ocean {
        object-position: center 54%;
        background-image: url("media/cover-ocean-desktop.jpg");
        background-position: center 54%;
      }
      html.cover-gl .cover-ocean {
        opacity: 1;
        object-position: center calc(54% + var(--cover-dive, 0) * 42%);
        transform: scale(calc(1 + var(--cover-dive, 0) * 0.18));
        transform-origin: center 70%;
      }
      html.cover-gl .cover-ocean-gl { display: block; }
      html.cover-gl .cover-glow {
        background: linear-gradient(180deg, rgba(8, 16, 28, 0.10), transparent 28%, transparent 72%, rgba(8, 16, 28, 0.12));
      }
      html.cover-locked .cover-kicker { color: rgba(22, 50, 74, 0.72); }
      html.cover-locked .cover-title {
        color: #16324a;
        text-shadow: none;
      }
      html.cover-locked .cover-date,
      html.cover-locked .cover-lead { color: rgba(22, 50, 74, 0.82); }
      html.cover-locked .cover-enter {
        color: rgba(22, 50, 74, 0.72);
        border-bottom-color: rgba(22, 50, 74, 0.35);
      }
      .cover-enter-tap { display: none; }
      html.cover-locked .cover-enter-scroll {
        display: block;
        position: absolute;
        right: 40px;
        bottom: 36px;
        margin: 0;
        align-self: auto;
        letter-spacing: 0.22em;
        color: rgba(247, 241, 230, 0.86);
        border-bottom-color: rgba(247, 241, 230, 0.42);
        text-shadow: 0 6px 18px rgba(8, 24, 42, 0.4);
      }
      html.cover-diving .cover-kicker,
      html.cover-diving .cover-title,
      html.cover-diving .cover-date,
      html.cover-diving .cover-lead,
      html.cover-diving .cover-enter {
        color: #f4f1ea;
        text-shadow: 0 10px 32px rgba(8, 24, 42, 0.28);
        border-bottom-color: rgba(247, 241, 230, 0.42);
      }
      html.cover-submerged .cover-kicker,
      html.cover-submerged .cover-title,
      html.cover-submerged .cover-date,
      html.cover-submerged .cover-lead,
      html.cover-submerged .cover-enter {
        opacity: 0;
        pointer-events: none;
      }
    }
    .cover-glow {
      position: absolute;
      inset: 0;
      pointer-events: none;
      z-index: 1;
      background: linear-gradient(180deg, rgba(8, 16, 28, 0.34), transparent 36%, transparent 72%, rgba(8, 16, 28, 0.16));
    }
    .cover-kicker,
    .cover-title,
    .cover-date,
    .cover-lead,
    .cover-enter { position: relative; z-index: 2; }
    .cover-kicker {
      font-size: 11px;
      letter-spacing: 0.22em;
      text-transform: uppercase;
      color: rgba(247, 241, 230, 0.78);
      font-weight: 600;
      margin-bottom: 22px;
    }
    .cover-title {
      font-family: var(--serif);
      font-weight: 600;
      font-size: clamp(2.7rem, 9vw, 5.4rem);
      line-height: 1.08;
      letter-spacing: -0.03em;
      max-width: 8em;
      color: #f8f4ec;
      text-shadow: 0 10px 32px rgba(8, 24, 42, 0.28);
    }
    .cover-date {
      margin-top: 22px;
      font-family: var(--serif);
      font-size: clamp(1.05rem, 2.2vw, 1.35rem);
      color: rgba(247, 241, 230, 0.88);
      letter-spacing: 0.04em;
    }
    .cover-lead {
      margin-top: 18px;
      max-width: 28em;
      font-family: var(--serif);
      font-style: italic;
      color: rgba(247, 241, 230, 0.82);
      font-size: clamp(1rem, 1.8vw, 1.18rem);
      line-height: 1.7;
    }
    .cover-enter {
      align-self: flex-start;
      margin-top: 36px;
      border: 0;
      background: transparent;
      color: rgba(247, 241, 230, 0.78);
      font-size: 12px;
      letter-spacing: 0.16em;
      text-transform: uppercase;
      padding: 0 0 4px;
      border-bottom: 1px solid rgba(247, 241, 230, 0.42);
      pointer-events: none;
    }
    .issue-open { padding: 36px 0 10px; scroll-margin-top: calc(var(--nav-h) + 10px); }
    .mast-top {
      display: flex; justify-content: space-between; align-items: baseline;
      gap: 16px; padding-bottom: 10px;
      border-bottom: 2px solid var(--rule-strong);
      font-size: 11px; letter-spacing: 0.16em; text-transform: uppercase;
      color: var(--muted); font-weight: 600;
    }
    .mast-rule { height: 1px; background: var(--rule-strong); margin-top: 3px; }
    .hero-grid {
      display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(220px, 0.7fr);
      gap: 36px; padding: 28px 0 22px;
      border-bottom: 1px solid var(--rule);
    }
    .hero-kicker {
      display: inline-block; background: var(--ink); color: var(--paper);
      font-size: 10px; letter-spacing: 0.16em; text-transform: uppercase;
      font-weight: 650; padding: 4px 9px; border-radius: 999px; margin-bottom: 16px;
    }
    .hero-headline {
      font-family: var(--serif); font-weight: 600;
      font-size: clamp(1.55rem, 3.1vw, 2.45rem);
      line-height: 1.32; letter-spacing: -0.01em;
      max-width: 18em;
    }
    .hero-deck {
      margin-top: 16px; font-family: var(--serif); font-style: italic;
      color: var(--ink-2); font-size: 1.02rem; max-width: 38em;
    }
    .stat-stack { border-left: 1px solid var(--rule); padding-left: 22px; }
    .stat-row {
      display: flex; justify-content: space-between; gap: 12px;
      padding: 10px 0; border-bottom: 1px solid var(--rule);
      font-variant-numeric: tabular-nums;
    }
    .stat-row:first-child { padding-top: 0; }
    .stat-label { font-size: 11px; letter-spacing: 0.12em; text-transform: uppercase; color: var(--muted); }
    .stat-value { font-family: var(--mono); font-size: 15px; font-weight: 500; }
    .keyword-row { display: flex; flex-wrap: wrap; gap: 8px 14px; padding: 16px 0 8px; }
    .keyword-chip {
      border: 0; background: transparent; color: var(--ink-2);
      font-size: 13px; cursor: pointer; padding: 0;
      border-bottom: 1px solid transparent;
    }
    .keyword-chip:hover, .keyword-chip.active {
      color: var(--accent); border-bottom-color: var(--accent);
    }

    .chapter {
      padding: 42px 0 10px;
      scroll-margin-top: calc(var(--nav-h) + 10px);
    }
    .chapter-head {
      display: flex; justify-content: space-between; align-items: flex-end;
      gap: 16px; flex-wrap: wrap;
      padding-bottom: 12px; margin-bottom: 0;
      border-bottom: 1px solid var(--rule-strong);
    }
    .chapter-kicker {
      display: inline-block; background: var(--ink); color: var(--paper);
      font-size: 10px; letter-spacing: 0.16em; text-transform: uppercase;
      font-weight: 650; padding: 3px 8px; border-radius: 999px; margin-bottom: 8px;
    }
    .chapter-title {
      font-family: var(--serif); font-size: clamp(1.35rem, 2.2vw, 1.85rem);
      font-weight: 600; line-height: 1.25;
    }
    .chapter-meta {
      font-family: var(--mono); font-size: 12px; color: var(--muted);
      font-variant-numeric: tabular-nums;
    }
    .chapter-lead {
      font-family: var(--serif); font-style: italic; color: var(--ink-2);
      font-size: 0.98rem; padding: 14px 0 6px; max-width: 52em;
    }

    .hairline-grid {
      display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
      border-top: 1px solid var(--rule);
      border-left: 1px solid var(--rule);
    }
    .hairline-cell {
      border-right: 1px solid var(--rule);
      border-bottom: 1px solid var(--rule);
      padding: 18px 18px 16px;
      min-width: 0;
    }

    .tag {
      display: inline-block; background: var(--ink); color: var(--paper);
      font-size: 10px; letter-spacing: 0.14em; text-transform: uppercase;
      font-weight: 650; padding: 3px 8px; border-radius: 999px;
    }
    .tag-quiet {
      background: transparent; color: var(--muted);
      border: 1px solid var(--rule); letter-spacing: 0.08em;
    }
    .tag-alert { background: var(--accent); color: #fff; }

    .insight-cell { cursor: pointer; transition: background-color 0.22s var(--ease); }
    .insight-cell:hover .insight-domain { color: var(--accent); }
    @media (hover: hover) and (pointer: fine) {
      .insight-cell:hover { background: color-mix(in srgb, var(--paper-2) 70%, transparent); }
      .mkt-cell:hover { background: color-mix(in srgb, var(--paper-2) 78%, transparent); }
    }
    .mkt-cell { transition: background-color 0.22s var(--ease), transform 0.34s var(--spring); }
    .mkt-cell:active { transform: scale(0.988); }
    .insight-top {
      display: flex; justify-content: space-between; gap: 8px; align-items: center;
      margin-bottom: 10px;
    }
    .insight-domain {
      font-family: var(--serif); font-size: 1.12rem; font-weight: 600; margin: 8px 0 8px;
    }
    .insight-body { font-size: 0.9rem; color: var(--ink-2); line-height: 1.7; }
    .insight-foot {
      margin-top: 14px; font-size: 12px; letter-spacing: 0.08em;
      text-transform: uppercase; color: var(--muted);
    }

    .hl-num {
      font-family: var(--mono); font-size: 12px; color: var(--muted);
      font-variant-numeric: tabular-nums; margin-bottom: 10px;
    }
    .hl-title {
      font-family: var(--serif); font-size: 1.05rem; font-weight: 600;
      line-height: 1.4; margin: 8px 0;
    }
    .hl-brief { font-size: 0.88rem; color: var(--ink-2); line-height: 1.65; }
    .text-link {
      display: inline-block; margin-top: 12px; font-size: 12px;
      letter-spacing: 0.08em; text-transform: uppercase; color: var(--accent);
      border-bottom: 1px solid transparent;
    }
    .text-link:hover { border-bottom-color: var(--accent); }

    .sub-tabs { display: flex; flex-wrap: wrap; gap: 6px; }
    .sub-tab {
      border: 1px solid var(--rule); background: transparent; color: var(--muted);
      border-radius: 999px; padding: 4px 10px; font-size: 12px; cursor: pointer;
    }
    .sub-tab.active { background: var(--ink); color: var(--paper); border-color: var(--ink); }

    .mkt-name { font-size: 13px; font-weight: 600; }
    .mkt-group { font-size: 11px; color: var(--muted); letter-spacing: 0.08em; text-transform: uppercase; }
    .mkt-price {
      font-family: var(--mono); font-size: 1.35rem; font-weight: 500;
      font-variant-numeric: tabular-nums; margin: 10px 0 8px; letter-spacing: -0.02em;
    }
    .mkt-unit { font-size: 11px; color: var(--muted); margin-left: 4px; font-family: var(--sans); }
    .mkt-bottom {
      display: flex; justify-content: space-between; gap: 8px;
      font-family: var(--mono); font-size: 12px; font-variant-numeric: tabular-nums;
    }
    .up { color: var(--up); }
    .down { color: var(--down); }
    .flat { color: var(--flat); }
    .market-commentary {
      margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--rule);
      font-size: 0.95rem; color: var(--ink-2); line-height: 1.75;
    }
    .market-commentary strong {
      font-family: var(--serif); font-style: italic; font-weight: 600; color: var(--ink);
    }

    .article-title {
      font-family: var(--serif); font-size: 1.08rem; font-weight: 600;
      line-height: 1.4; margin: 10px 0 8px;
    }
    .article-summary { font-size: 0.88rem; color: var(--ink-2); line-height: 1.7; }
    .source-links { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
    .source-links a, .source-links span {
      font-size: 12px; color: var(--muted); border-bottom: 1px solid var(--rule);
    }
    .source-links a:hover { color: var(--accent); border-bottom-color: var(--accent); }
    .article-tags { display: flex; gap: 6px; flex-wrap: wrap; }

    .split-2 {
      display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 36px;
    }
    .plain-list { list-style: none; }
    .plain-row {
      display: grid; grid-template-columns: 42px minmax(0, 1fr);
      gap: 12px; padding: 12px 0; border-bottom: 1px solid var(--rule);
    }
    .rank {
      font-family: var(--mono); font-size: 13px; color: var(--muted);
      font-variant-numeric: tabular-nums; padding-top: 2px;
    }
    .rank.top { color: var(--accent); }
    .row-title { font-size: 0.94rem; font-weight: 600; line-height: 1.4; }
    .row-title:hover { color: var(--accent); }
    .row-meta { font-size: 12px; color: var(--muted); margin-top: 3px; }

    .video-grid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
      border-top: 1px solid var(--rule); border-left: 1px solid var(--rule);
    }
    .video-cell {
      border-right: 1px solid var(--rule); border-bottom: 1px solid var(--rule);
      padding: 14px 14px 12px; min-width: 0;
    }
    .video-cell:hover .video-title { color: var(--accent); }
    .video-title { font-size: 0.92rem; font-weight: 600; line-height: 1.4; margin: 8px 0; }
    .video-foot {
      display: flex; justify-content: space-between; gap: 8px;
      font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums;
    }

    .quake-row {
      display: grid; grid-template-columns: 72px minmax(0, 1fr) auto;
      gap: 12px; align-items: center;
      padding: 12px 0; border-bottom: 1px solid var(--rule);
    }
    .quake-mag {
      font-family: var(--mono); font-variant-numeric: tabular-nums;
      font-size: 1.05rem; font-weight: 600;
    }
    .quake-mag.severe { color: var(--accent); }
    .watch-item { padding: 14px 0; border-bottom: 1px solid var(--rule); }
    .watch-topic { font-family: var(--serif); font-size: 1.02rem; font-weight: 600; margin-bottom: 4px; }
    .watch-detail { font-size: 0.88rem; color: var(--ink-2); }

    .faq {
      border-top: 1px solid var(--rule-strong);
    }
    .faq-item { border-bottom: 1px solid var(--rule); }
    .faq > summary,
    .faq-item summary {
      list-style: none; cursor: pointer;
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
      padding: 16px 0; font-family: var(--serif); font-size: 1.05rem; font-weight: 600;
    }
    .faq > summary::-webkit-details-marker,
    .faq-item summary::-webkit-details-marker { display: none; }
    .faq-plus {
      font-family: var(--mono); color: var(--muted); font-size: 18px; line-height: 1;
      display: inline-block; transition: transform 0.38s var(--spring);
    }
    .faq.is-expanding > :not(summary),
    .faq-item.is-expanding > :not(summary) {
      animation: expand-spring 0.38s var(--spring);
    }
    .expand-in { animation: expand-spring 0.4s var(--spring) both; }
    @keyframes expand-spring {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: none; }
    }
    .more-btn { transition: transform 0.28s var(--spring), opacity 0.2s var(--ease); }
    .more-btn:active { transform: scale(0.97); }
    .page.is-date-swap { animation: page-settle 0.4s var(--spring); }
    @keyframes page-settle {
      from { opacity: 0.8; transform: translateY(4px); }
      to { opacity: 1; transform: none; }
    }
    .faq[open] > summary .faq-plus,
    .faq-item[open] > summary .faq-plus { transform: rotate(45deg); }
    .faq-count {
      font-family: var(--mono); font-size: 12px; color: var(--muted); font-weight: 400;
      margin-left: 8px;
    }

    .wire-row {
      display: grid; grid-template-columns: 92px minmax(0, 1fr);
      gap: 14px; padding: 12px 0; border-top: 1px solid var(--rule);
    }
    .wire-title { font-size: 0.94rem; font-weight: 600; line-height: 1.45; }
    .wire-title:hover { color: var(--accent); }
    .wire-summary { font-size: 0.82rem; color: var(--muted); margin-top: 4px; }
    .wire-meta {
      display: flex; gap: 12px; flex-wrap: wrap;
      font-family: var(--mono); font-size: 11px; color: var(--muted); margin-top: 5px;
    }

    .more-btn {
      display: inline-block; margin: 14px 0 6px;
      border: 0; background: transparent; color: var(--accent);
      font-size: 12px; letter-spacing: 0.1em; text-transform: uppercase;
      cursor: pointer; border-bottom: 1px solid var(--accent); padding: 0 0 2px;
    }
    .empty-state { padding: 22px 0; color: var(--muted); font-size: 0.92rem; }
    .footer {
      max-width: 1180px; margin: 0 auto; padding: 28px 28px 40px;
      border-top: 1px solid var(--rule);
      font-size: 12px; color: var(--muted); letter-spacing: 0.04em;
    }

    .reveal { opacity: 1; transform: none; }
    @media (prefers-reduced-motion: no-preference) {
      html.js .reveal {
        opacity: 0; transform: translateY(12px);
        transition: opacity 0.55s var(--ease), transform 0.55s var(--ease);
      }
      html.js .reveal.in { opacity: 1; transform: none; }
    }

    @media (max-width: 1080px) {
      .chapter-rail { display: none; }
      .capsule-chapters { display: none; }
      .mobile-chapters { display: flex; }
    }
    @media (max-width: 860px) {
      .hero-grid, .split-2 { grid-template-columns: 1fr; gap: 18px; }
      .stat-stack { border-left: 0; border-top: 1px solid var(--rule); padding: 14px 0 0; }
      .hairline-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .page { padding: 4px 16px 64px; }
      .cover { padding: 36px 16px 44px; min-height: calc(100svh - var(--nav-h) - 4px); }
      html.cover-locked .cover {
        padding: 16vh 20px max(28px, env(safe-area-inset-bottom));
      }
      .cover-title { max-width: none; }
      html.nav-hidden:not(.cover-locked) .site-nav {
        transform: translateY(-108%);
        pointer-events: none;
      }
      .issue-open { padding-top: 28px; }
    }
    @media (max-width: 680px) {
      .site-nav { padding: 8px 10px 6px; }
      .capsule {
        border-radius: 18px;
        display: grid;
        grid-template-columns: minmax(0, 1fr) auto;
        grid-template-areas:
          "brand theme"
          "tools tools";
        padding: 10px 12px;
        gap: 8px 10px;
        align-items: center;
      }
      .brand { grid-area: brand; }
      .capsule-tools {
        grid-area: tools;
        width: 100%;
        margin-left: 0;
        display: grid;
        grid-template-columns: minmax(0, 1fr) auto auto;
        gap: 6px;
      }
      #theme-toggle {
        grid-area: theme;
        justify-self: end;
      }
      .search-box { min-width: 0; }
      .search-box input, .search-box input:focus { width: 100%; }
      select.date-select { max-width: 112px; width: 112px; }
      .mobile-chapters { margin-top: 6px; }
      .hairline-grid, .video-grid { grid-template-columns: 1fr; }
      .quake-row { grid-template-columns: 64px minmax(0, 1fr); }
      .quake-row .text-link { grid-column: 2; }
      .wire-row { grid-template-columns: 1fr; gap: 6px; }
      .mast-top { flex-direction: column; gap: 4px; }
    }

    .save-btn {
      border: 0; background: transparent; color: var(--muted);
      font-size: 11px; letter-spacing: 0.08em; cursor: pointer;
      padding: 0; margin-top: 8px;
    }
    .save-btn.is-saved { color: var(--accent); }
    .hl-actions, .wire-actions { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; margin-top: 8px; }
    #page-saved, #page-me { display: none; }
    .me-card {
      padding: 18px 0; border-bottom: 1px solid var(--rule);
    }
    .me-card h3 { font-family: var(--serif); font-size: 1.15rem; margin-bottom: 8px; }
    .me-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
    .me-row button, .me-row select {
      border: 1px solid var(--rule); background: var(--paper); color: var(--ink);
      border-radius: 999px; padding: 7px 12px; cursor: pointer;
    }
    .saved-row { padding: 14px 0; border-bottom: 1px solid var(--rule); }
    .lens-dock { display: none; }
    .lens-live { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }

    @media (max-width: 860px) {
      html.app-pages [data-app-page] { display: none !important; }
      html.app-pages[data-app-page="home"] [data-app-page="home"],
      html.app-pages[data-app-page="discover"] [data-app-page="discover"],
      html.app-pages[data-app-page="messages"] [data-app-page="messages"],
      html.app-pages[data-app-page="saved"] [data-app-page="saved"],
      html.app-pages[data-app-page="me"] [data-app-page="me"] { display: block !important; }
      html.app-pages[data-app-page="saved"] #page-saved,
      html.app-pages[data-app-page="me"] #page-me { display: block !important; }
      html.app-pages[data-app-page="saved"] .mobile-chapters,
      html.app-pages[data-app-page="me"] .mobile-chapters,
      html.cover-locked .mobile-chapters { display: none; }
      .lens-dock {
        display: none;
        position: fixed; left: 0; right: 0; bottom: 0; z-index: 240;
        height: calc(72px + env(safe-area-inset-bottom));
        padding: 0;
        pointer-events: none;
        background: transparent;
        overflow: hidden;
      }
      html.lens-ready:not(.cover-locked) .lens-dock { display: block; }
      .lens-dock canvas {
        display: block;
        position: absolute;
        left: 50%;
        bottom: calc(env(safe-area-inset-bottom) - 34px);
        width: 92%;
        height: auto;
        aspect-ratio: 1440 / 600;
        transform: translateX(-50%);
        pointer-events: auto; touch-action: pan-y;
        background: transparent; outline: none;
      }
      .lens-dock canvas:focus-visible {
        outline: 2px solid color-mix(in srgb, var(--ink) 28%, transparent);
        outline-offset: -2px;
      }
      html.lens-ready:not(.cover-locked) .page,
      html.lens-ready:not(.cover-locked) .footer {
        padding-bottom: calc(80px + env(safe-area-inset-bottom));
      }
    }
  </style>
</head>
<body>
  <div id="progress-bar"></div>

  <div class="site-nav" id="site-nav">
    <header class="capsule">
      <div class="brand">
        <span class="brand-kicker">Global Morning Briefing</span>
        <span class="brand-name">全球情报晨报</span>
      </div>
      <nav class="capsule-chapters" id="capsule-chapters" aria-label="章节导航"></nav>
      <div class="capsule-tools">
        <div class="search-box">
          <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="9" cy="9" r="6"></circle>
            <path d="M13.8 13.8L18 18" stroke-linecap="round"></path>
          </svg>
          <input id="global-search" type="search" placeholder="检索" autocomplete="off" />
        </div>
        <select id="date-select" class="date-select" title="切换历史刊期"></select>
        <button id="color-toggle" class="ctrl-btn" title="切换涨跌配色">红涨绿跌</button>
      </div>
      <button id="theme-toggle" class="ctrl-btn icon-btn" title="切换深色/浅色模式" aria-label="切换深色或浅色模式">◐</button>
    </header>
    <nav class="mobile-chapters" id="mobile-chapters" aria-label="移动端章节导航"></nav>
  </div>

  <aside class="chapter-rail" id="chapter-rail" aria-label="章节定位"></aside>
  <div class="cover-dive-spacer" id="cover-dive-spacer" aria-hidden="true"></div>

  <main class="page">
    <div class="archive-banner" id="archive-banner" hidden></div>
    <section class="masthead reveal" id="hero-section" data-app-page="home"></section>
    <section class="chapter reveal" id="sec-ai-insights" data-app-page="discover"></section>
    <section class="chapter reveal" id="sec-highlights" data-app-page="discover"></section>
    <section class="chapter reveal" id="sec-markets" data-app-page="discover"></section>
    <div id="editorial-sections" data-app-page="discover"></div>
    <section class="chapter reveal" id="sec-gossip-hub" data-app-page="messages"></section>
    <section class="chapter reveal" id="sec-quake-watch" data-app-page="messages"></section>
    <section class="chapter reveal" id="sec-wire" data-app-page="messages"></section>
    <section class="chapter" id="page-saved" data-app-page="saved"></section>
    <section class="chapter" id="page-me" data-app-page="me"></section>
  </main>

  <footer class="footer" id="footer-info"></footer>

  <div class="lens-dock" id="lens-dock">
    <canvas id="lens-nav" width="1440" height="600" aria-label="磨砂透镜，底部导航">横拖磨砂透镜，放大镜下的图标。</canvas>
    <div class="lens-live" id="lens-live" aria-live="polite"></div>
  </div>

  <script>
    window.__INITIAL_BRIEFING__ = __INITIAL_BRIEFING_JSON__;
    window.__ARCHIVE_INDEX__ = __ARCHIVE_INDEX_JSON__;
    /* 夏夏的AI灵感 · 第 37 期 · 04 磨砂透镜 · MIT
       Copyright (c) 2026 夏夏的AI灵感 */
    __XIAXIA_LENS_JS__
    __XIAXIA_SOUND_JS__
    __COVER_OCEAN_JS__

    const state = {
      data: window.__INITIAL_BRIEFING__,
      archive: window.__ARCHIVE_INDEX__ || [],
      marketGroup: "全部",
      trendSource: "全部",
      wireCat: "all",
      wireLimit: 18,
      trendLimit: 8,
      videoLimit: 6,
      quakeLimit: 8,
      query: "",
      colorMode: localStorage.getItem("gb_color") || "cn",
      theme: localStorage.getItem("gb_theme") || "light",
      wireOpen: false,
      activeChapter: "hero-section",
      revealObserver: null,
      chapterObserver: null,
      chapterScrollBound: false,
      coverLocked: true,
      coverGateBound: false,
      oceanGl: null,
      appPage: "home",
      saved: [],
      lensPlayer: null,
      soundOn: false,
    };

    const reduceMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function esc(str) {
      if (str === null || str === undefined) return "";
      return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }

    function stripLabel(str) {
      return String(str || "")
        .replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, "")
        .replace(/[\u2600-\u27BF\uFE0F]/g, "")
        .replace(/\s+/g, " ")
        .trim();
    }

    function shortTitle(title) {
      return String(title || "").split("（")[0].split("(")[0].trim();
    }

    function fmtNum(value) {
      if (value === null || value === undefined || value === "") return "—";
      const num = Number(value);
      if (!Number.isFinite(num)) return String(value);
      return num.toLocaleString("en-US", { maximumFractionDigits: 4 });
    }

    function fmtPct(value) {
      const num = Number(value);
      if (!Number.isFinite(num)) return "—";
      const sign = num > 0 ? "+" : "";
      return sign + num.toFixed(2) + "%";
    }

    function matchesQueryObj(obj) {
      if (!state.query) return true;
      return JSON.stringify(obj).toLowerCase().includes(state.query.toLowerCase());
    }

    function applyTheme() {
      document.documentElement.setAttribute("data-theme", state.theme);
      document.documentElement.setAttribute("data-color", state.colorMode);
      document.body.classList.toggle("color-cn", state.colorMode === "cn");
      document.body.classList.toggle("color-intl", state.colorMode === "intl");
      document.getElementById("color-toggle").textContent = state.colorMode === "cn" ? "红涨绿跌" : "绿涨红跌";
      document.getElementById("theme-toggle").textContent = state.theme === "dark" ? "○" : "◐";
    }

    function measureNav() {
      const nav = document.getElementById("site-nav");
      if (!nav) return;
      const hidden = document.documentElement.classList.contains("cover-locked")
        || document.documentElement.classList.contains("nav-hidden");
      document.documentElement.style.setProperty("--nav-h", (hidden ? 0 : nav.offsetHeight) + "px");
    }

    function isDesktopCover() {
      return window.matchMedia("(min-width: 861px)").matches;
    }

    function stopCoverOceanGl() {
      document.documentElement.classList.remove("cover-gl", "cover-dive", "cover-diving", "cover-submerged");
      document.documentElement.style.removeProperty("--cover-dive");
      if (state.oceanGl && state.oceanGl.destroy) {
        try { state.oceanGl.destroy(); } catch (err) {}
      }
      state.oceanGl = null;
    }

    function coverDiveProgress() {
      const spacer = document.getElementById("cover-dive-spacer");
      if (!spacer || spacer.offsetHeight < 8) return 0;
      const max = Math.max(1, spacer.offsetHeight - window.innerHeight);
      return Math.min(1, Math.max(0, (window.scrollY || 0) / max));
    }

    function syncCoverDive() {
      if (!state.coverLocked || !isDesktopCover()) return 0;
      const dive = coverDiveProgress();
      document.documentElement.style.setProperty("--cover-dive", String(dive));
      document.documentElement.classList.toggle("cover-diving", dive > 0.08);
      document.documentElement.classList.toggle("cover-submerged", dive > 0.38);
      if (state.oceanGl && state.oceanGl.setDive) state.oceanGl.setDive(dive);
      if (dive >= 0.97) enterFromCover();
      return dive;
    }

    function startCoverOceanGl() {
      const canvas = document.getElementById("cover-ocean-gl");
      if (!canvas || !window.CoverOcean || !isDesktopCover()) return false;
      document.documentElement.classList.add("cover-gl", "cover-dive");
      if (state.oceanGl) {
        syncCoverDive();
        return true;
      }
      try {
        state.oceanGl = window.CoverOcean.mount(canvas, {
          getDive: coverDiveProgress,
          reducedMotion: reduceMotion()
        });
      } catch (err) {
        state.oceanGl = null;
      }
      if (!state.oceanGl) {
        document.documentElement.classList.remove("cover-gl");
        return false;
      }
      syncCoverDive();
      return true;
    }

    function stopCoverOcean() {
      const video = document.getElementById("cover-ocean");
      if (video && video.pause) video.pause();
      stopCoverOceanGl();
    }

    function coverOceanAsset(kind) {
      const desktop = window.matchMedia("(min-width: 861px)").matches;
      if (kind === "poster") return desktop ? "media/cover-ocean-desktop.jpg" : "media/cover-ocean.jpg";
      return desktop ? "media/cover-ocean-desktop.mp4" : "media/cover-ocean.mp4";
    }

    function syncCoverOceanSource() {
      const video = document.getElementById("cover-ocean");
      if (!video) return;
      const next = coverOceanAsset("video");
      if (video.getAttribute("data-src") === next) return;
      video.setAttribute("data-src", next);
      video.poster = coverOceanAsset("poster");
      video.src = next;
      video.load();
    }

    function startCoverOcean() {
      if (!state.coverLocked) return;
      startCoverOceanGl();
      const video = document.getElementById("cover-ocean");
      if (!video) return;
      syncCoverOceanSource();
      if (reduceMotion()) {
        video.pause();
        return;
      }
      const play = video.play();
      if (play && play.catch) play.catch(() => {});
    }

    function bindNavAutoHide() {
      let lastY = window.scrollY || 0;
      const reveal = () => {
        document.documentElement.classList.remove("nav-hidden");
        measureNav();
      };
      window.addEventListener("scroll", () => {
        if (!isMobileApp() || state.coverLocked) {
          reveal();
          lastY = window.scrollY || 0;
          return;
        }
        const y = window.scrollY || 0;
        if (y < 28) reveal();
        else if (y > lastY + 8) {
          document.documentElement.classList.add("nav-hidden");
          measureNav();
        } else if (y < lastY - 8) reveal();
        lastY = y;
      }, { passive: true });
      document.addEventListener("focusin", (ev) => {
        if (ev.target && ev.target.closest && ev.target.closest(".site-nav")) reveal();
      });
    }

    const inkBank = {};

    function inkState(navId) {
      if (!inkBank[navId]) {
        inkBank[navId] = { l: 0, r: 0, vl: 0, vr: 0, tl: 0, tr: 0, y: 0, h: 28, raf: 0, last: 0, ready: false };
      }
      return inkBank[navId];
    }

    function paintNavInk(navId) {
      const nav = document.getElementById(navId);
      const ink = nav && nav.querySelector(".chap-ink");
      const motion = inkState(navId);
      if (!ink) return;
      ink.style.top = motion.y + "px";
      ink.style.height = motion.h + "px";
      ink.style.width = Math.max(8, motion.r - motion.l) + "px";
      ink.style.transform = "translate3d(" + motion.l + "px, 0, 0)";
      ink.classList.add("is-ready");
    }

    function stopNavInk(navId) {
      const motion = inkState(navId);
      if (motion.raf) cancelAnimationFrame(motion.raf);
      motion.raf = 0;
      motion.last = 0;
    }

    function stepNavInk(navId, now) {
      const motion = inkState(navId);
      const dt = Math.min(0.032, ((now - (motion.last || now)) / 1000) || 0.016);
      motion.last = now;
      const movingRight = ((motion.tl + motion.tr) / 2) >= ((motion.l + motion.r) / 2);
      const leftLead = !movingRight;
      const stepEdge = (pos, vel, target, stiff, damp) => {
        const nextVel = vel + ((target - pos) * stiff - vel * damp) * dt;
        return [pos + nextVel * dt, nextVel];
      };
      [motion.l, motion.vl] = stepEdge(motion.l, motion.vl, motion.tl, leftLead ? 210 : 128, leftLead ? 22 : 18);
      [motion.r, motion.vr] = stepEdge(motion.r, motion.vr, motion.tr, leftLead ? 128 : 210, leftLead ? 18 : 22);
      const targetW = Math.max(8, motion.tr - motion.tl);
      const maxW = targetW + 16;
      if (motion.r - motion.l > maxW) {
        if (movingRight) motion.l = motion.r - maxW;
        else motion.r = motion.l + maxW;
      }
      if (motion.r < motion.l + 8) motion.r = motion.l + 8;
      paintNavInk(navId);
      const settled = Math.abs(motion.tl - motion.l) < 0.35
        && Math.abs(motion.tr - motion.r) < 0.35
        && Math.abs(motion.vl) < 0.4
        && Math.abs(motion.vr) < 0.4;
      if (settled) {
        motion.l = motion.tl;
        motion.r = motion.tr;
        motion.vl = 0;
        motion.vr = 0;
        paintNavInk(navId);
        stopNavInk(navId);
        return;
      }
      motion.raf = requestAnimationFrame((t) => stepNavInk(navId, t));
    }

    function syncNavInk(navId, animate) {
      const nav = document.getElementById(navId);
      const ink = nav && nav.querySelector(".chap-ink");
      const active = nav && nav.querySelector(".chap-link.active");
      const motion = inkState(navId);
      if (!nav || !ink || !active || getComputedStyle(nav).display === "none") {
        if (ink) ink.classList.remove("is-ready");
        stopNavInk(navId);
        return;
      }
      motion.tl = active.offsetLeft;
      motion.tr = active.offsetLeft + active.offsetWidth;
      motion.y = active.offsetTop;
      motion.h = active.offsetHeight;
      if (!motion.ready || !animate || reduceMotion()) {
        motion.l = motion.tl;
        motion.r = motion.tr;
        motion.vl = 0;
        motion.vr = 0;
        motion.ready = true;
        stopNavInk(navId);
        paintNavInk(navId);
        return;
      }
      paintNavInk(navId);
      if (!motion.raf) motion.raf = requestAnimationFrame((t) => stepNavInk(navId, t));
    }

    function syncChapterInk(animate) {
      syncNavInk("capsule-chapters", animate);
      syncNavInk("mobile-chapters", animate);
    }

    function pulseDateSwitch() {
      const sel = document.getElementById("date-select");
      const page = document.querySelector(".page");
      if (sel) {
        sel.classList.remove("is-switching");
        void sel.offsetWidth;
        sel.classList.add("is-switching");
      }
      if (page && !reduceMotion()) {
        page.classList.remove("is-date-swap");
        void page.offsetWidth;
        page.classList.add("is-date-swap");
      }
    }

    function markExpanded(root, selector, fromIndex) {
      if (!root || reduceMotion()) return;
      root.querySelectorAll(selector).forEach((node, idx) => {
        if (idx >= fromIndex) node.classList.add("expand-in");
      });
    }

    function chapterList() {
      const sections = (state.data.briefing && state.data.briefing.sections) || [];
      const shortMap = {
        world: "国际",
        asia_china: "亚太",
        finance: "财经",
        tech_ai: "科技",
        sports: "体育",
        medicine: "医学",
        space_energy: "航天",
        entertainment: "娱乐",
      };
      return [
        { id: "hero-section", label: "封面" },
        { id: "sec-ai-insights", label: "洞察" },
        { id: "sec-highlights", label: "焦点" },
        { id: "sec-markets", label: "行情" },
        ...sections.map(s => ({ id: "sec-" + s.id, label: shortMap[s.id] || shortTitle(s.title) })),
        { id: "sec-gossip-hub", label: "热搜" },
        { id: "sec-quake-watch", label: "震情" },
        { id: "sec-wire", label: "情报" },
      ];
    }

    function isMobileApp() {
      return window.matchMedia("(max-width: 860px)").matches;
    }

    function appIndexForChapter(id) {
      if (!id || id === "hero-section" || id === "issue-open") return 0;
      if (id === "page-saved") return 3;
      if (id === "page-me") return 4;
      if (id === "sec-gossip-hub" || id === "sec-quake-watch" || id === "sec-wire") return 2;
      return 1;
    }

    function scrollToChapter(id) {
      if (state.coverLocked && id !== "hero-section") return;
      if (isMobileApp()) setAppPage(appIndexForChapter(id), { scroll: false, syncNav: true });
      const el = document.getElementById(id);
      if (!el) return;
      const top = el.getBoundingClientRect().top + window.scrollY - (parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--nav-h")) || 78) - 8;
      window.scrollTo({ top: Math.max(0, top), behavior: reduceMotion() ? "auto" : "smooth" });
    }

    function coverAlreadyEntered() {
      try { return sessionStorage.getItem("gb_cover_entered") === "1"; } catch (err) { return false; }
    }

    function markCoverEntered() {
      try { sessionStorage.setItem("gb_cover_entered", "1"); } catch (err) {}
    }

    function setCoverLocked(locked) {
      if (locked && coverAlreadyEntered()) locked = false;
      state.coverLocked = Boolean(locked);
      document.documentElement.classList.toggle("cover-locked", state.coverLocked);
      document.documentElement.classList.remove("nav-hidden");
      if (state.coverLocked) {
        window.scrollTo(0, 0);
        setAppPage(0, { scroll: false, syncNav: true });
        startCoverOcean();
      } else {
        stopCoverOcean();
        window.scrollTo(0, 0);
      }
      syncAppChrome();
    }

    function isCoverBlankTarget(target) {
      if (!target || !target.closest) return false;
      if (target.closest(".cover-ocean, .cover-glow")) return Boolean(target.closest(".cover"));
      if (target.closest(".site-nav, .chapter-rail, .lens-dock, .cover-title, .cover-date, .cover-lead, .cover-kicker, .cover-enter, a, button, input, select, textarea, canvas")) return false;
      return Boolean(target.closest(".cover, .page, body"));
    }

    function enterFromCover() {
      if (!state.coverLocked) return;
      markCoverEntered();
      setCoverLocked(false);
      setAppPage(0, { scroll: false, syncNav: true });
      window.scrollTo(0, 0);
      requestAnimationFrame(() => window.scrollTo(0, 0));
    }

    function bindCoverGate() {
      if (state.coverGateBound) return;
      state.coverGateBound = true;
      document.addEventListener("click", (ev) => {
        if (!state.coverLocked) return;
        if (isDesktopCover()) return;
        if (isCoverBlankTarget(ev.target)) enterFromCover();
      });
      const blockScroll = (ev) => {
        if (!state.coverLocked) return;
        if (isDesktopCover()) return;
        ev.preventDefault();
      };
      window.addEventListener("wheel", blockScroll, { passive: false });
      window.addEventListener("touchmove", blockScroll, { passive: false });
      window.addEventListener("keydown", (ev) => {
        if (!state.coverLocked) return;
        if (isDesktopCover()) return;
        if (["ArrowDown", "ArrowUp", "PageDown", "PageUp", "Home", "End", " "].includes(ev.key)) {
          ev.preventDefault();
        }
      });
      window.addEventListener("scroll", () => {
        if (!state.coverLocked) return;
        if (isDesktopCover()) {
          syncCoverDive();
          return;
        }
        if (window.scrollY > 0) window.scrollTo(0, 0);
      }, { passive: true });
    }

    function renderNav() {
      const chapters = chapterList();
      const html = chapters.map(ch =>
        `<button class="chap-link ${state.activeChapter === ch.id ? "active" : ""}" data-jump="${esc(ch.id)}">${esc(ch.label)}</button>`
      ).join("");
      document.getElementById("capsule-chapters").innerHTML = `<span class="chap-ink" aria-hidden="true"></span>` + html;
      document.getElementById("mobile-chapters").innerHTML = `<span class="chap-ink" aria-hidden="true"></span>` + html;
      document.getElementById("chapter-rail").innerHTML = chapters.map(ch =>
        `<button class="rail-dot ${state.activeChapter === ch.id ? "active" : ""}" data-jump="${esc(ch.id)}" aria-label="${esc(ch.label)}"><span>${esc(ch.label)}</span></button>`
      ).join("");
      document.querySelectorAll("[data-jump]").forEach(btn => {
        btn.addEventListener("click", () => {
          const id = btn.getAttribute("data-jump");
          if (btn.classList.contains("chap-link") || btn.classList.contains("rail-dot")) {
            state.activeChapter = id;
            document.querySelectorAll("[data-jump]").forEach(node => {
              node.classList.toggle("active", node.getAttribute("data-jump") === id);
            });
            syncChapterInk(true);
          }
          scrollToChapter(id);
        });
      });
      syncChapterInk(inkState("capsule-chapters").ready || inkState("mobile-chapters").ready);
    }

    function renderDateSelector() {
      const sel = document.getElementById("date-select");
      const list = state.archive.length ? state.archive : [{ date: state.data.date, headline: "" }];
      sel.innerHTML = list
        .map(item => `<option value="${esc(item.date)}" ${item.date === state.data.date ? "selected" : ""}>${esc(item.date)}</option>`)
        .join("");
    }

    function formatCoverDate(iso) {
      const parts = String(iso || "").split("-").map(Number);
      if (parts.length < 3 || !parts[0] || !parts[1] || !parts[2]) return iso || "";
      const dt = new Date(parts[0], parts[1] - 1, parts[2]);
      const weeks = ["日", "一", "二", "三", "四", "五", "六"];
      return parts[0] + "年" + parts[1] + "月" + parts[2] + "日 · 星期" + weeks[dt.getDay()];
    }

    function renderHero() {
      const d = state.data || {};
      const b = d.briefing || {};
      const stats = d.stats || {};
      const totalArticles = (b.sections || []).reduce((acc, s) => acc + (s.items || []).length, 0);
      const issueNo = String((state.archive || []).length || 1).padStart(3, "0");
      const keywords = (b.keywords || []).map(k =>
        `<button class="keyword-chip ${state.query === k ? "active" : ""}" data-kw="${esc(k)}">${esc(k)}</button>`
      ).join("");
      const engine = d.engine ? String(d.engine) : "";
      const modeLabel = engine.indexOf("fallback") >= 0 || engine.indexOf("raw") >= 0 ? "直出汇编" : "编辑部成稿";

      const coverDate = formatCoverDate(d.date || "");
      document.getElementById("hero-section").innerHTML = `
        <div class="cover">
          <video class="cover-ocean" id="cover-ocean" muted loop playsinline autoplay preload="auto" aria-hidden="true"></video>
          <canvas class="cover-ocean-gl" id="cover-ocean-gl" aria-hidden="true"></canvas>
          <div class="cover-glow" aria-hidden="true"></div>
          <p class="cover-kicker">Global Morning Briefing · 第 ${esc(issueNo)} 期</p>
          <h1 class="cover-title">全球情报晨报</h1>
          <p class="cover-date">${esc(coverDate)}</p>
          <p class="cover-lead">一份按编辑部节奏编排的隔夜全球情报。</p>
          <p class="cover-enter cover-enter-tap">点击空白处开始阅读</p>
          <p class="cover-enter cover-enter-scroll">向下滚动，进入海洋</p>
        </div>
        <div class="issue-open" id="issue-open">
          <div class="mast-top">
            <span>${esc(modeLabel)}</span>
            <span>${esc(d.date || "")}</span>
          </div>
          <div class="mast-rule"></div>
          <div class="hero-grid">
            <div>
              <div class="hero-kicker">今日主线</div>
              <h2 class="hero-headline">${esc(b.headline || "全球每日情报晨报")}</h2>
              <p class="hero-deck">先看主线，再读行情与分章深稿，最后检索原始电讯。</p>
            </div>
            <aside class="stat-stack">
              <div class="stat-row"><span class="stat-label">Sources</span><span class="stat-value">${esc(stats.succeeded_sources || 0)}</span></div>
              <div class="stat-row"><span class="stat-label">Dispatches</span><span class="stat-value">${esc(stats.total_items || 0)}</span></div>
              <div class="stat-row"><span class="stat-label">Deep reads</span><span class="stat-value">${esc(totalArticles)}</span></div>
              <div class="stat-row"><span class="stat-label">Filed</span><span class="stat-value">${esc((d.generated_at || "").replace(" (北京时间)", ""))}</span></div>
            </aside>
          </div>
          <div class="keyword-row">${keywords}</div>
        </div>
      `;

      document.querySelectorAll(".keyword-chip").forEach(el => {
        el.addEventListener("click", () => {
          const kw = el.getAttribute("data-kw") || "";
          const input = document.getElementById("global-search");
          input.value = state.query === kw ? "" : kw;
          state.query = input.value.trim();
          state.wireOpen = Boolean(state.query);
          renderAllSections();
        });
      });
      bindCoverGate();
    }

    function renderAiInsights() {
      const list = ((state.data.briefing && state.data.briefing.domain_insights) || []).filter(matchesQueryObj);
      const el = document.getElementById("sec-ai-insights");
      if (!list.length) {
        el.innerHTML = state.query ? `<div class="chapter-head"><h2 class="chapter-title">全领域洞察</h2></div><div class="empty-state">没有匹配的领域洞察</div>` : "";
        el.style.display = state.query ? "" : "none";
        return;
      }
      el.style.display = "";
      el.innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Analysis</div>
            <h2 class="chapter-title">全领域洞察</h2>
          </div>
          <div class="chapter-meta">${list.length} domains</div>
        </div>
        <div class="hairline-grid">
          ${list.map(ins => `
            <article class="hairline-cell insight-cell" data-jump="sec-${esc(ins.section_id || "")}">
              <div class="insight-top">
                <span class="tag">${esc(stripLabel(ins.domain) || "领域")}</span>
                ${ins.mood ? `<span class="tag tag-quiet">${esc(ins.mood)}</span>` : ""}
              </div>
              <h3 class="insight-domain">${esc(ins.domain || "")}</h3>
              <p class="insight-body">${esc(ins.what_happened || "")}</p>
              <div class="insight-foot">阅读本章</div>
            </article>
          `).join("")}
        </div>
      `;
      el.querySelectorAll(".insight-cell").forEach(card => {
        card.addEventListener("click", () => scrollToChapter(card.getAttribute("data-jump")));
      });
    }

    function renderHighlights() {
      const list = ((state.data.briefing && state.data.briefing.top_highlights) || []).filter(matchesQueryObj);
      const el = document.getElementById("sec-highlights");
      if (!list.length) {
        el.innerHTML = state.query ? `<div class="chapter-head"><h2 class="chapter-title">今日焦点</h2></div><div class="empty-state">没有匹配的焦点条目</div>` : "";
        el.style.display = state.query ? "" : "none";
        return;
      }
      el.style.display = "";
      el.innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Front Page</div>
            <h2 class="chapter-title">今日焦点</h2>
          </div>
          <div class="chapter-meta">${String(list.length).padStart(2, "0")} stories</div>
        </div>
        <div class="hairline-grid">
          ${list.map((h, i) => `
            <article class="hairline-cell">
              <div class="hl-num">${String(i + 1).padStart(2, "0")}</div>
              <span class="tag">${esc(h.tag || "焦点")}</span>
              <h3 class="hl-title">${esc(h.title)}</h3>
              <p class="hl-brief">${esc(h.brief)}</p>
              <div class="hl-actions">
                ${h.url ? `<a class="text-link" href="${esc(h.url)}" target="_blank" rel="noopener">阅读原文</a>` : ""}
                <button type="button" class="save-btn ${isSavedItem(h.title, h.url) ? "is-saved" : ""}" data-save-title="${esc(h.title)}" data-save-link="${esc(h.url || "")}" data-save-summary="${esc(h.brief || "")}" data-save-source="${esc(h.tag || "焦点")}">${isSavedItem(h.title, h.url) ? "已收藏" : "收藏"}</button>
              </div>
            </article>
          `).join("")}
        </div>
      `;
    }

    function renderMarkets() {
      const markets = (state.data.markets || []).filter(matchesQueryObj);
      const groups = ["全部", ...Array.from(new Set((state.data.markets || []).map(m => m.group).filter(Boolean)))];
      const filtered = state.marketGroup === "全部" ? markets : markets.filter(m => m.group === state.marketGroup);
      const commentary = (state.data.briefing && state.data.briefing.market_commentary) || "";
      const el = document.getElementById("sec-markets");
      el.innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Markets</div>
            <h2 class="chapter-title">全球跨市场行情</h2>
          </div>
          <div class="sub-tabs" id="mkt-tabs">
            ${groups.map(g => `<button class="sub-tab ${state.marketGroup === g ? "active" : ""}" data-grp="${esc(g)}">${esc(g)}</button>`).join("")}
          </div>
        </div>
        ${filtered.length ? `
          <div class="hairline-grid">
            ${filtered.map(q => {
              const cls = q.change_pct > 0 ? "up" : (q.change_pct < 0 ? "down" : "flat");
              return `
                <article class="hairline-cell mkt-cell">
                  <div class="mkt-group">${esc(q.group || "")}</div>
                  <div class="mkt-name">${esc(q.name || q.symbol || "")}</div>
                  <div class="mkt-price">${esc(fmtNum(q.price))}<span class="mkt-unit">${esc(q.unit || "")}</span></div>
                  <div class="mkt-bottom">
                    <span class="${cls}">${esc(fmtPct(q.change_pct))}</span>
                    <span>${esc(q.trade_date || "")}</span>
                  </div>
                </article>
              `;
            }).join("")}
          </div>
        ` : `<div class="empty-state">没有匹配的行情指标</div>`}
        ${commentary && !state.query ? `<div class="market-commentary"><strong>跨市场复盘 · </strong>${esc(commentary)}</div>` : ""}
      `;
      el.querySelectorAll("#mkt-tabs .sub-tab").forEach(btn => {
        btn.addEventListener("click", () => {
          state.marketGroup = btn.getAttribute("data-grp");
          renderMarkets();
        });
      });
    }

    function importanceTag(imp) {
      if (imp === "重大") return `<span class="tag tag-alert">重大</span>`;
      if (imp === "趋势") return `<span class="tag">趋势</span>`;
      return `<span class="tag tag-quiet">${esc(imp || "关注")}</span>`;
    }

    function renderEditorialSections() {
      const sections = (state.data.briefing && state.data.briefing.sections) || [];
      const container = document.getElementById("editorial-sections");
      container.innerHTML = sections.map(sec => {
        const items = (sec.items || []).filter(matchesQueryObj);
        if (state.query && !items.length) return "";
        return `
          <section class="chapter reveal" id="sec-${esc(sec.id)}">
            <div class="chapter-head">
              <div>
                <div class="chapter-kicker">${esc(stripLabel(sec.id).replace(/_/g, " ") || "Section")}</div>
                <h2 class="chapter-title">${esc(shortTitle(sec.title))}</h2>
              </div>
              <div class="chapter-meta">${String(items.length).padStart(2, "0")} reports</div>
            </div>
            ${sec.lead ? `<p class="chapter-lead">${esc(sec.lead)}</p>` : ""}
            ${items.length ? `
              <div class="hairline-grid">
                ${items.map(it => `
                  <article class="hairline-cell">
                    <div class="article-tags">
                      ${importanceTag(it.importance)}
                      ${it.region ? `<span class="tag tag-quiet">${esc(it.region)}</span>` : ""}
                    </div>
                    <h3 class="article-title">${esc(it.title)}</h3>
                    <p class="article-summary">${esc(it.summary)}</p>
                    <div class="source-links">
                      ${(it.sources || []).map(s =>
                        s.url
                          ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name || "原文")}</a>`
                          : `<span>${esc(s.name || "")}</span>`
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

    function renderGossipHub() {
      const trends = (state.data.hot_trends || []).filter(matchesQueryObj);
      const sources = ["全部", ...Array.from(new Set(trends.map(t => t.source).filter(Boolean)))];
      const filteredTrends = state.trendSource === "全部" ? trends : trends.filter(t => t.source === state.trendSource);
      const videos = (state.data.bilibili_videos || []).filter(matchesQueryObj);
      const shownTrends = filteredTrends.slice(0, state.query ? filteredTrends.length : state.trendLimit);
      const shownVideos = videos.slice(0, state.query ? videos.length : state.videoLimit);
      const el = document.getElementById("sec-gossip-hub");
      el.innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Public Square</div>
            <h2 class="chapter-title">热搜与影像</h2>
          </div>
          <div class="chapter-meta">${filteredTrends.length} trends · ${videos.length} videos</div>
        </div>
        <div class="split-2" style="margin-top:18px">
          <div>
            <div class="sub-tabs" id="trend-tabs" style="margin-bottom:8px">
              ${sources.map(s => `<button class="sub-tab ${state.trendSource === s ? "active" : ""}" data-src="${esc(s)}">${esc(s)}</button>`).join("")}
            </div>
            ${shownTrends.length ? `
              <ol class="plain-list">
                ${shownTrends.map((t, idx) => `
                  <li class="plain-row">
                    <span class="rank ${idx < 3 ? "top" : ""}">${String(idx + 1).padStart(2, "0")}</span>
                    <div>
                      <a class="row-title" href="${esc(t.link)}" target="_blank" rel="noopener">${esc(t.title)}</a>
                      <div class="row-meta">${esc(t.source)}${t.summary ? " · " + esc(t.summary) : ""}</div>
                    </div>
                  </li>
                `).join("")}
              </ol>
              ${!state.query && filteredTrends.length > shownTrends.length ? `<button class="more-btn" id="trend-more">展开其余 ${filteredTrends.length - shownTrends.length} 条热搜</button>` : ""}
            ` : `<div class="empty-state">暂无匹配热搜</div>`}
          </div>
          <div>
            ${shownVideos.length ? `
              <div class="video-grid">
                ${shownVideos.map(v => `
                  <a class="video-cell" href="${esc(v.link)}" target="_blank" rel="noopener">
                    <span class="tag tag-quiet">${esc(v.tname || "热门")}</span>
                    <div class="video-title">${esc(v.title)}</div>
                    <div class="video-foot"><span>${esc(v.owner || "")}</span><span>${esc(v.views_str || v.time || "")}</span></div>
                  </a>
                `).join("")}
              </div>
              ${!state.query && videos.length > shownVideos.length ? `<button class="more-btn" id="video-more">展开其余 ${videos.length - shownVideos.length} 条视频</button>` : ""}
            ` : `<div class="empty-state">暂无匹配视频</div>`}
          </div>
        </div>
      `;
      el.querySelectorAll("#trend-tabs .sub-tab").forEach(btn => {
        btn.addEventListener("click", () => {
          state.trendSource = btn.getAttribute("data-src");
          state.trendLimit = 8;
          renderGossipHub();
        });
      });
      const trendMore = document.getElementById("trend-more");
      if (trendMore) trendMore.addEventListener("click", () => {
        const from = state.trendLimit;
        state.trendLimit += 12;
        renderGossipHub();
        markExpanded(document.getElementById("sec-gossip-hub"), ".plain-row", from);
      });
      const videoMore = document.getElementById("video-more");
      if (videoMore) videoMore.addEventListener("click", () => {
        const from = state.videoLimit;
        state.videoLimit += 8;
        renderGossipHub();
        markExpanded(document.getElementById("sec-gossip-hub"), ".video-cell", from);
      });
    }

    function renderQuakesAndWatch() {
      const quakes = (state.data.earthquakes || []).filter(matchesQueryObj);
      const watch = ((state.data.briefing && state.data.briefing.today_watch) || []).filter(matchesQueryObj);
      const shown = quakes.slice(0, state.query ? quakes.length : state.quakeLimit);
      document.getElementById("sec-quake-watch").innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Watch Desk</div>
            <h2 class="chapter-title">震情与议程</h2>
          </div>
          <div class="chapter-meta">USGS M4.5+ · ${quakes.length}</div>
        </div>
        <div class="split-2" style="margin-top:8px">
          <div>
            ${shown.length ? shown.map(q => {
              const mag = Number(q.magnitude);
              const cls = mag >= 6 ? "severe" : "";
              return `
                <div class="quake-row">
                  <div class="quake-mag ${cls}">M${esc(fmtNum(q.magnitude))}</div>
                  <div>
                    <div class="row-title">${esc(q.place)}</div>
                    <div class="row-meta">${esc(q.time_bjt)} · 深度 ${q.depth_km !== null && q.depth_km !== undefined ? esc(q.depth_km) + " km" : "未知"}${q.tsunami_alert ? " · 海啸预警" : ""}</div>
                  </div>
                  ${q.link ? `<a class="text-link" href="${esc(q.link)}" target="_blank" rel="noopener">USGS</a>` : ""}
                </div>
              `;
            }).join("") : `<div class="empty-state">过去 24 小时无匹配的显著地震</div>`}
            ${!state.query && quakes.length > shown.length ? `<button class="more-btn" id="quake-more">展开其余 ${quakes.length - shown.length} 次地震</button>` : ""}
          </div>
          <div>
            ${watch.length ? watch.map(w => `
              <div class="watch-item">
                <div class="watch-topic">${esc(w.topic)}</div>
                <div class="watch-detail">${esc(w.detail)}</div>
              </div>
            `).join("") : `<div class="empty-state">暂无特别议程</div>`}
          </div>
        </div>
      `;
      const more = document.getElementById("quake-more");
      if (more) more.addEventListener("click", () => {
        const from = state.quakeLimit;
        state.quakeLimit += 10;
        renderQuakesAndWatch();
        markExpanded(document.getElementById("sec-quake-watch"), ".quake-row", from);
      });
    }

    function renderWire() {
      const wire = state.data.raw_wire || [];
      const catCounts = {};
      const catLabels = { all: "全部" };
      wire.forEach(item => {
        catCounts[item.cat] = (catCounts[item.cat] || 0) + 1;
        catLabels[item.cat] = stripLabel(item.cat_label) || item.cat;
      });
      const cats = ["all", ...Object.keys(catCounts)];
      const filtered = wire.filter(item => {
        if (state.wireCat !== "all" && item.cat !== state.wireCat) return false;
        if (!state.query) return true;
        const q = state.query.toLowerCase();
        return (
          (item.title || "").toLowerCase().includes(q) ||
          (item.summary || "").toLowerCase().includes(q) ||
          (item.source || "").toLowerCase().includes(q) ||
          stripLabel(item.cat_label).toLowerCase().includes(q)
        );
      });
      const open = state.wireOpen || Boolean(state.query);
      const shown = filtered.slice(0, state.wireLimit);
      const grouped = {};
      shown.forEach(item => {
        const key = item.cat || "other";
        if (!grouped[key]) grouped[key] = [];
        grouped[key].push(item);
      });

      const el = document.getElementById("sec-wire");
      el.innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Raw Wire</div>
            <h2 class="chapter-title">原始情报流</h2>
          </div>
          <div class="chapter-meta">${filtered.length} / ${wire.length}</div>
        </div>
        <details class="faq" id="wire-accordion" ${open ? "open" : ""}>
          <summary>
            <span>展开本期电讯汇编<span class="faq-count">${filtered.length} 条</span></span>
            <span class="faq-plus">+</span>
          </summary>
          <div class="sub-tabs" id="wire-tabs" style="margin: 4px 0 8px">
            ${cats.map(c => {
              const label = c === "all" ? `全部 ${wire.length}` : `${catLabels[c]} ${catCounts[c]}`;
              return `<button class="sub-tab ${state.wireCat === c ? "active" : ""}" data-cat="${esc(c)}">${esc(label)}</button>`;
            }).join("")}
          </div>
          ${shown.length ? Object.keys(grouped).map(cat => `
            <details class="faq-item" ${state.query || state.wireCat !== "all" ? "open" : ""}>
              <summary>
                <span>${esc(catLabels[cat] || cat)}<span class="faq-count">${grouped[cat].length}</span></span>
                <span class="faq-plus">+</span>
              </summary>
              ${grouped[cat].map(it => `
                <div class="wire-row">
                  <span class="tag tag-quiet">${esc(stripLabel(it.cat_label) || it.cat)}</span>
                  <div>
                    <a class="wire-title" href="${esc(it.link)}" target="_blank" rel="noopener">${esc(it.title)}</a>
                    ${it.summary ? `<div class="wire-summary">${esc(it.summary)}</div>` : ""}
                    <div class="wire-meta"><span>${esc(it.source)}</span><span>${esc(it.time)}</span></div>
                    <div class="wire-actions">
                      <button type="button" class="save-btn ${isSavedItem(it.title, it.link) ? "is-saved" : ""}" data-save-title="${esc(it.title)}" data-save-link="${esc(it.link || "")}" data-save-summary="${esc(it.summary || "")}" data-save-source="${esc(it.source || "")}">${isSavedItem(it.title, it.link) ? "已收藏" : "收藏"}</button>
                    </div>
                  </div>
                </div>
              `).join("")}
            </details>
          `).join("") : `<div class="empty-state">没有找到匹配的原始情报</div>`}
          ${filtered.length > shown.length ? `<button class="more-btn" id="wire-more">继续展开剩余 ${filtered.length - shown.length} 条</button>` : ""}
        </details>
      `;

      const accordion = document.getElementById("wire-accordion");
      if (accordion) {
        accordion.addEventListener("toggle", () => {
          state.wireOpen = accordion.open;
          if (accordion.open && !reduceMotion()) {
            accordion.classList.remove("is-expanding");
            void accordion.offsetWidth;
            accordion.classList.add("is-expanding");
          }
        });
      }
      el.querySelectorAll(".faq-item").forEach(item => {
        item.addEventListener("toggle", () => {
          if (item.open && !reduceMotion()) {
            item.classList.remove("is-expanding");
            void item.offsetWidth;
            item.classList.add("is-expanding");
          }
        });
      });
      el.querySelectorAll("#wire-tabs .sub-tab").forEach(btn => {
        btn.addEventListener("click", (ev) => {
          ev.preventDefault();
          state.wireCat = btn.getAttribute("data-cat");
          state.wireLimit = 18;
          state.wireOpen = true;
          renderWire();
        });
      });
      const moreBtn = document.getElementById("wire-more");
      if (moreBtn) {
        moreBtn.addEventListener("click", () => {
          state.wireLimit += 24;
          state.wireOpen = true;
          renderWire();
        });
      }
    }

    function renderFooter() {
      const d = state.data || {};
      document.getElementById("footer-info").textContent =
        `全球情报晨报 · ${d.date || ""} · 更新于 ${d.generated_at || ""} · 覆盖 ${(d.stats && d.stats.succeeded_sources) || 0} 个信源 · 封面海面影像 Asad Ansari、James Cheney / Pexels`;
    }

    function savedStoreKey() {
      return "gb_saved";
    }

    function loadSaved() {
      try {
        const raw = JSON.parse(localStorage.getItem(savedStoreKey()) || "[]");
        state.saved = Array.isArray(raw) ? raw : [];
      } catch (err) {
        state.saved = [];
      }
    }

    function persistSaved() {
      localStorage.setItem(savedStoreKey(), JSON.stringify(state.saved.slice(0, 80)));
    }

    function savedId(title, link) {
      return String(link || "") + "|" + String(title || "");
    }

    function isSavedItem(title, link) {
      const id = savedId(title, link);
      return state.saved.some(item => savedId(item.title, item.link) === id);
    }

    function toggleSaved(payload) {
      const id = savedId(payload.title, payload.link);
      if (isSavedItem(payload.title, payload.link)) {
        state.saved = state.saved.filter(item => savedId(item.title, item.link) !== id);
      } else {
        state.saved.unshift({
          title: payload.title || "",
          link: payload.link || "",
          summary: payload.summary || "",
          source: payload.source || "",
          date: (state.data && state.data.date) || "",
        });
      }
      persistSaved();
      renderHighlights();
      renderWire();
      renderSavedPage();
    }

    function renderSavedPage() {
      const el = document.getElementById("page-saved");
      if (!el) return;
      const list = state.saved || [];
      el.innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Saved</div>
            <h2 class="chapter-title">收藏</h2>
          </div>
          <div class="chapter-meta">${list.length} 条</div>
        </div>
        ${list.length ? list.map(item => `
          <article class="saved-row">
            ${item.link ? `<a class="wire-title" href="${esc(item.link)}" target="_blank" rel="noopener">${esc(item.title)}</a>` : `<div class="wire-title">${esc(item.title)}</div>`}
            ${item.summary ? `<div class="wire-summary">${esc(item.summary)}</div>` : ""}
            <div class="wire-meta"><span>${esc(item.source || "")}</span><span>${esc(item.date || "")}</span></div>
            <button type="button" class="save-btn is-saved" data-save-title="${esc(item.title)}" data-save-link="${esc(item.link || "")}" data-save-summary="${esc(item.summary || "")}" data-save-source="${esc(item.source || "")}">取消收藏</button>
          </article>
        `).join("") : `<div class="empty-state">还没有收藏。在焦点或情报里点「收藏」，条目会留在这里。</div>`}
      `;
    }

    function renderMePage() {
      const el = document.getElementById("page-me");
      if (!el) return;
      const d = state.data || {};
      const dates = (state.archive || []).map(item => item.date).filter(Boolean);
      el.innerHTML = `
        <div class="chapter-head">
          <div>
            <div class="chapter-kicker">Profile</div>
            <h2 class="chapter-title">我的</h2>
          </div>
          <div class="chapter-meta">${esc(d.date || "")}</div>
        </div>
        <div class="me-card">
          <h3>刊期</h3>
          <p class="wire-summary">切换后继续阅读所选刊期。</p>
          <div class="me-row">
            <select id="me-date-select" class="date-select" title="切换历史刊期">
              ${dates.map(date => `<option value="${esc(date)}" ${date === d.date ? "selected" : ""}>${esc(date)}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="me-card">
          <h3>阅读设置</h3>
          <div class="me-row">
            <button type="button" id="me-theme">${state.theme === "dark" ? "浅色模式" : "深色模式"}</button>
            <button type="button" id="me-color">${state.colorMode === "cn" ? "绿涨红跌" : "红涨绿跌"}</button>
            <button type="button" id="me-sound" aria-pressed="${state.soundOn ? "true" : "false"}">${state.soundOn ? "关闭声音" : "开启声音"}</button>
          </div>
        </div>
        <div class="me-card">
          <h3>本期</h3>
          <p class="wire-summary">覆盖 ${(d.stats && d.stats.succeeded_sources) || 0} 个信源，收录 ${(d.stats && d.stats.total_items) || 0} 条情报。</p>
        </div>
      `;
      const dateSel = document.getElementById("me-date-select");
      if (dateSel) {
        dateSel.addEventListener("change", () => {
          const main = document.getElementById("date-select");
          if (!main) return;
          main.value = dateSel.value;
          main.dispatchEvent(new Event("change"));
        });
      }
      const themeBtn = document.getElementById("me-theme");
      if (themeBtn) themeBtn.addEventListener("click", () => {
        document.getElementById("theme-toggle").click();
        renderMePage();
      });
      const colorBtn = document.getElementById("me-color");
      if (colorBtn) colorBtn.addEventListener("click", () => {
        document.getElementById("color-toggle").click();
        renderMePage();
      });
      const soundBtn = document.getElementById("me-sound");
      if (soundBtn) soundBtn.addEventListener("click", () => toggleLensSound());
    }

    function syncAppChrome() {
      const mobile = isMobileApp();
      document.documentElement.classList.toggle("app-pages", mobile);
      document.documentElement.classList.toggle("lens-ready", mobile);
      document.documentElement.setAttribute("data-app-page", state.appPage || "home");
    }

    function setAppPage(index, opts) {
      const pages = ["home", "discover", "messages", "saved", "me"];
      const next = pages[Math.max(0, Math.min(4, Number(index) || 0))];
      const changed = state.appPage !== next;
      state.appPage = next;
      if (next === "saved") renderSavedPage();
      if (next === "me") renderMePage();
      syncAppChrome();
      if (opts && opts.syncNav && changed && state.lensPlayer && state.lensPlayer.index !== pages.indexOf(next)) {
        state.lensPlayer.select(pages.indexOf(next));
      }
      if ((!opts || opts.scroll !== false) && (changed || (opts && opts.scroll))) {
        window.scrollTo(0, 0);
      }
      const live = document.getElementById("lens-live");
      if (live) live.textContent = ["首页", "发现", "消息", "收藏", "我的"][pages.indexOf(next)];
    }

    async function toggleLensSound() {
      const sound = window.navSound;
      if (!sound) return;
      const next = !state.soundOn;
      const on = await sound.enable(next);
      state.soundOn = Boolean(on);
      renderMePage();
    }

    function sizeLensCanvas() {
      const canvas = document.getElementById("lens-nav");
      if (!canvas) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = Math.round(1440 * dpr);
      const h = Math.round(600 * dpr);
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      if (state.lensPlayer) state.lensPlayer.redraw();
    }

    function mountLensNav() {
      const canvas = document.getElementById("lens-nav");
      if (!canvas || !window.XiaxiaNav || !window.XiaxiaNav.lens) return;
      sizeLensCanvas();
      state.lensPlayer = window.XiaxiaNav.lens.mount(canvas, {
        initial: 0,
        compact: true,
        transparent: true,
        onChange(index) { setAppPage(index, { scroll: true, syncNav: false }); },
        onReselect() { window.scrollTo({ top: 0, behavior: reduceMotion() ? "auto" : "smooth" }); },
        onSound(kind, n) { if (window.navSound) window.navSound.play(4, kind, n); },
      });
      syncAppChrome();
    }

    function observeReveals() {
      if (state.revealObserver) {
        state.revealObserver.disconnect();
        state.revealObserver = null;
      }
      const nodes = document.querySelectorAll(".reveal");
      if (reduceMotion() || !("IntersectionObserver" in window)) {
        nodes.forEach(n => n.classList.add("in"));
        return;
      }
      const io = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            io.unobserve(entry.target);
          }
        });
      }, { threshold: 0.08, rootMargin: "0px 0px -8% 0px" });
      state.revealObserver = io;
      nodes.forEach(n => io.observe(n));
    }

    function syncActiveChapter(animate) {
      const navH = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--nav-h")) || 78;
      const ids = chapterList().map(ch => ch.id);
      let current = ids[0];
      ids.forEach(id => {
        const el = document.getElementById(id);
        if (!el || el.style.display === "none") return;
        if (el.getBoundingClientRect().top - navH - 18 <= 0) current = id;
      });
      if (current === state.activeChapter) return;
      state.activeChapter = current;
      document.querySelectorAll("[data-jump]").forEach(btn => {
        btn.classList.toggle("active", btn.getAttribute("data-jump") === state.activeChapter);
      });
      syncChapterInk(Boolean(animate));
    }

    function observeChapters() {
      if (!state.chapterScrollBound) {
        window.addEventListener("scroll", () => syncActiveChapter(true), { passive: true });
        state.chapterScrollBound = true;
      }
      syncActiveChapter(false);
    }

    function renderAllSections() {
      if (state.oceanGl) {
        try { state.oceanGl.destroy(); } catch (err) {}
        state.oceanGl = null;
      }
      renderHero();
      renderAiInsights();
      renderHighlights();
      renderMarkets();
      renderEditorialSections();
      renderGossipHub();
      renderQuakesAndWatch();
      renderWire();
      renderNav();
      renderFooter();
      renderSavedPage();
      renderMePage();
      if (state.coverLocked) startCoverOcean();
      measureNav();
      observeReveals();
      observeChapters();
      syncAppChrome();
      requestAnimationFrame(() => syncChapterInk(false));
    }

    async function loadDate(dateStr) {
      const banner = document.getElementById("archive-banner");
      banner.hidden = true;
      banner.textContent = "";
      if (!dateStr) return;
      if (window.__INITIAL_BRIEFING__ && dateStr === window.__INITIAL_BRIEFING__.date) {
        state.data = window.__INITIAL_BRIEFING__;
        state.wireLimit = 18;
        state.trendLimit = 8;
        state.videoLimit = 6;
        state.quakeLimit = 8;
        state.wireOpen = Boolean(state.query);
        renderDateSelector();
        renderAllSections();
        pulseDateSwitch();
        setCoverLocked(!coverAlreadyEntered());
        return;
      }
      if (!window.location.protocol.startsWith("http")) {
        banner.hidden = false;
        banner.textContent = "历史刊期需要通过本地服务器或 GitHub Pages 打开。当前仍显示内嵌的最新一期。";
        renderDateSelector();
        return;
      }
      try {
        const resp = await fetch("data/" + encodeURIComponent(dateStr) + ".json", { cache: "no-store" });
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        const payload = await resp.json();
        if (!payload || typeof payload !== "object" || !payload.date) throw new Error("刊期数据不完整");
        state.data = payload;
        state.wireLimit = 18;
        state.trendLimit = 8;
        state.videoLimit = 6;
        state.quakeLimit = 8;
        state.marketGroup = "全部";
        state.trendSource = "全部";
        state.wireCat = "all";
        state.wireOpen = Boolean(state.query);
        renderDateSelector();
        renderAllSections();
        pulseDateSwitch();
        setCoverLocked(!coverAlreadyEntered());
      } catch (err) {
        banner.hidden = false;
        banner.textContent = "无法载入 " + dateStr + " 刊期：" + (err && err.message ? err.message : err);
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
      renderMarkets();
    });

    let searchTimer = 0;
    document.getElementById("global-search").addEventListener("input", (e) => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => {
        state.query = e.target.value.trim();
        state.wireLimit = 18;
        state.wireOpen = Boolean(state.query);
        renderAllSections();
      }, 80);
    });

    document.getElementById("date-select").addEventListener("change", (e) => {
      const target = e.target.value;
      try {
        const url = new URL(window.location.href);
        if (url.protocol.startsWith("http")) {
          url.searchParams.set("date", target);
          window.history.replaceState({}, "", url);
        }
      } catch (err) {}
      loadDate(target);
    });

    window.addEventListener("scroll", () => {
      const h = document.documentElement;
      const pct = (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)) * 100;
      document.getElementById("progress-bar").style.width = Math.min(100, Math.max(0, pct)) + "%";
    }, { passive: true });

    window.addEventListener("resize", () => {
      measureNav();
      syncChapterInk(false);
      sizeLensCanvas();
      syncAppChrome();
      if (state.coverLocked) startCoverOcean();
      if (state.coverLocked && isDesktopCover()) syncCoverDive();
    });
    if ("ResizeObserver" in window) {
      new ResizeObserver(measureNav).observe(document.getElementById("site-nav"));
    }

    document.addEventListener("click", (ev) => {
      const btn = ev.target.closest && ev.target.closest(".save-btn");
      if (!btn) return;
      ev.preventDefault();
      ev.stopPropagation();
      toggleSaved({
        title: btn.getAttribute("data-save-title") || "",
        link: btn.getAttribute("data-save-link") || "",
        summary: btn.getAttribute("data-save-summary") || "",
        source: btn.getAttribute("data-save-source") || "",
      });
    });

    loadSaved();
    applyTheme();
    bindNavAutoHide();
    setCoverLocked(!coverAlreadyEntered());
    renderDateSelector();
    renderAllSections();
    mountLensNav();
    if (!state.coverLocked) window.scrollTo(0, 0);

    const params = new URLSearchParams(window.location.search);
    const reqDate = params.get("date");
    if (reqDate && window.__INITIAL_BRIEFING__ && reqDate !== window.__INITIAL_BRIEFING__.date && window.location.protocol.startsWith("http")) {
      loadDate(reqDate);
    }
  </script>
</body>
</html>
"""
