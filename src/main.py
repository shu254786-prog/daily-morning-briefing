"""Main CLI entrypoint for the Automated Global Morning Briefing system (Web UI + WeChat)."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from .analyzer import generate_briefing
from .config import BJT, load_settings
from .fetchers import fetch_all_data
from .notifier import send_notifications
from .site_builder import build_site


def _ensure_utf8_stdio() -> None:
    """Ensure UTF-8 output on Windows consoles so Chinese & emojis print cleanly."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    if not verbose:
        for noisy in ("urllib3", "yfinance", "peewee", "httpx"):
            logging.getLogger(noisy).setLevel(logging.WARNING)


def _print_fetch_summary(data) -> None:
    stats = data.source_stats
    counts = stats.get("counts", {})
    print("\n" + "=" * 66)
    print(f"📡 全球多源情报抓取完成 | {data.generated_at_bjt}")
    print("=" * 66)
    print(f"成功信源数: {stats.get('succeeded_sources', 0)} | 原始情报总量: {stats.get('total_items', 0)} 条")
    failed = stats.get("failed_sources", [])
    print(f"失败信源数: {len(failed)}" + (f" ({', '.join(failed[:8])}{'…' if len(failed) > 8 else ''})" if failed else ""))
    print("-" * 66)
    print(f"  1. 国际政治/突发新闻   : {counts.get('world_news', 0)} 条")
    print(f"  2. 中国与亚太焦点      : {counts.get('asia_china_news', 0)} 条")
    print(f"  3. USGS 地震 (M4.5+)   : {counts.get('earthquakes', 0)} 条 | 灾害速报: {counts.get('disaster_alerts', 0)} 条")
    print(f"  4. 全球市场行情指标    : {counts.get('market_quotes', 0)} 项 | 财经快讯: {counts.get('finance_news', 0)} 条")
    print(f"  5. 科技/AI 媒体        : {counts.get('tech_news', 0)} 条 | HN: {counts.get('hn_stories', 0)} | HF论文: {counts.get('hf_papers', 0)} | arXiv: {counts.get('arxiv_papers', 0)}")
    print(f"  6. 医学与生命科学      : {counts.get('medicine_news', 0)} 条")
    print(f"  7. 航天、能源与科学    : {counts.get('space_energy_news', 0)} 条")
    print(f"  8. 体育全视野          : {counts.get('sports_news', 0)} 条")
    print(f"  9. 娱乐大瓜/热搜/视频  : 娱乐 {counts.get('entertainment_news', 0)} 条 | 全网热搜 {counts.get('hot_trends', 0)} 条 | B站热门视频 {counts.get('bilibili_videos', 0)} 条")
    print("=" * 66 + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="自动化全球每日早报系统（多源并发抓取 + AI 深度网页早报 + 企业微信导读推送）"
    )
    parser.add_argument("--fetch-only", action="store_true", help="仅抓取并展示数据统计，不调用大模型、不生成网页、不推送")
    parser.add_argument("--dry-run", action="store_true", help="抓取 + 生成 AI 网页与微信导读，但不发送微信推送")
    parser.add_argument("--fallback-raw", action="store_true", help="跳过大模型调用，直接用本地规则生成早报网页与摘要")
    parser.add_argument("--test-notify", action="store_true", help="仅发送一条微信测试消息，验证推送通道")
    parser.add_argument("--notify-file", type=str, default="", help="直接读取已生成的 Markdown 文件并发送微信推送")
    parser.add_argument("--site-dir", type=str, default="", help="自定义静态网页输出目录（默认读 SITE_OUTPUT_DIR，通常为 docs）")
    parser.add_argument("--no-site", action="store_true", help="不生成静态网页文件")
    parser.add_argument("--save-raw", type=str, default="", help="将原始抓取数据保存为 JSON 文件路径")
    parser.add_argument("--save-output", type=str, default="", help="将企业微信推送用的 Markdown 导读保存为文件路径")
    parser.add_argument("--verbose", action="store_true", help="输出详细调试日志")
    return parser.parse_args()


def main() -> int:
    _ensure_utf8_stdio()
    args = parse_args()
    _configure_logging(args.verbose)
    logger = logging.getLogger("main")

    settings = load_settings()
    today_bjt = datetime.now(BJT).strftime("%Y-%m-%d")
    title = f"🌍 全球每日早报｜{today_bjt}"

    # Quick notification test mode
    if args.test_notify:
        test_md = (
            f"🌍 全球每日早报｜测试消息（{datetime.now(BJT).strftime('%Y-%m-%d %H:%M')} 北京时间）\n\n"
            "✅ 恭喜！你的企业微信推送通道已配置成功。\n"
            "每天北京时间 07:00 左右，系统将自动把全球早报导读与精美网页链接发送到此处。"
        )
        channels = send_notifications(title + "（测试）", test_md, settings)
        logger.info("测试消息发送成功！已送达通道：%s", ", ".join(channels))
        return 0

    # Push a pre-generated markdown digest file (used by CI after deploying GitHub Pages)
    if args.notify_file:
        md_path = Path(args.notify_file)
        if not md_path.exists():
            raise FileNotFoundError(f"找不到待推送文件: {md_path}")
        content_md = md_path.read_text(encoding="utf-8")
        channels = send_notifications(title, content_md, settings)
        logger.info("全球早报推送完成！送达通道：%s", ", ".join(channels))
        return 0

    # Step 1: Concurrently fetch all 7 domains + 20 market tickers
    logger.info("开始并发抓取过去 %d 小时全球多源情报数据...", settings.lookback_hours)
    data = fetch_all_data(settings)
    _print_fetch_summary(data)

    if args.save_raw:
        raw_path = Path(args.save_raw)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(
            json.dumps(data.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("已保存原始抓取数据至：%s", raw_path)

    if args.fetch_only:
        logger.info("--fetch-only 模式完成，跳过大模型分析与网页生成。")
        return 0

    # Step 2: Generate structured deep JSON briefing + concise WeChat digest
    structured, wechat_md, provider_used = generate_briefing(
        data, settings, force_fallback=args.fallback_raw
    )
    total_articles = sum(len(s.get("items") or []) for s in (structured.get("sections") or []))
    logger.info(
        "AI 早报生成完成（引擎：%s，深度报道：%d 篇，微信导读字符数：%d）",
        provider_used,
        total_articles,
        len(wechat_md),
    )

    # Step 3: Build interactive editorial static website (`docs/index.html` + daily archive JSON)
    if not args.no_site:
        site_dir = Path(args.site_dir or settings.site_output_dir)
        index_html = build_site(data, structured, provider_used, site_dir)
        logger.info("精美交互式网页已生成：%s", index_html.resolve())

    print("\n" + "=" * 66)
    print("📱 企业微信导读内容预览：")
    print("=" * 66)
    print(wechat_md)
    print("=" * 66 + "\n")

    if args.save_output:
        out_path = Path(args.save_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(wechat_md, encoding="utf-8")
        logger.info("已保存微信导读文件至：%s", out_path)

    if args.dry_run:
        logger.info("--dry-run 模式完成，跳过微信推送。")
        return 0

    # Step 4: Push concise digest + web URL to configured WeChat channel(s)
    channels = send_notifications(title, wechat_md, settings)
    logger.info("全球早报推送完成！送达通道：%s", ", ".join(channels))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
