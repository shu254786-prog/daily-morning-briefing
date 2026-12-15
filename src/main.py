"""Main CLI entrypoint for the Automated Global Morning Briefing system."""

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
    # Silence noisy third-party loggers unless verbose
    if not verbose:
        for noisy in ("urllib3", "yfinance", "peewee", "httpx"):
            logging.getLogger(noisy).setLevel(logging.WARNING)


def _print_fetch_summary(data) -> None:
    stats = data.source_stats
    counts = stats.get("counts", {})
    print("\n" + "=" * 60)
    print(f"📡 数据抓取完成 | {data.generated_at_bjt}")
    print("=" * 60)
    print(f"成功信源数: {stats.get('succeeded_sources', 0)}")
    failed = stats.get("failed_sources", [])
    print(f"失败信源数: {len(failed)}" + (f" ({', '.join(failed)})" if failed else ""))
    print("-" * 60)
    print(f"  1. 国际政治/突发新闻 : {counts.get('world_news', 0)} 条")
    print(f"  2. USGS 地震 (M4.5+) : {counts.get('earthquakes', 0)} 条")
    print(f"     GDACS 灾害预警    : {counts.get('disaster_alerts', 0)} 条")
    print(f"  3. 科技与 AI 媒体    : {counts.get('tech_news', 0)} 条")
    print(f"     Hacker News 热议  : {counts.get('hn_stories', 0)} 条")
    print(f"     arXiv 最新论文    : {counts.get('arxiv_papers', 0)} 条")
    print(f"  4. 医学与生命科学    : {counts.get('medicine_news', 0)} 条")
    print(f"  5. 全球市场行情指标  : {counts.get('market_quotes', 0)} 项")
    print(f"     财经快讯          : {counts.get('finance_news', 0)} 条")
    print("-" * 60)

    if data.market_quotes:
        print("\n📈 行情预览：")
        for q in data.market_quotes:
            sign = "+" if q.change >= 0 else ""
            unit = f" {q.unit}" if q.unit else ""
            print(f"  - {q.name:10s}: {q.price}{unit} ({sign}{q.change_pct}%) [{q.trade_date}]")

    if data.earthquakes:
        print("\n🌋 地震预览 (Top 3)：")
        for q in data.earthquakes[:3]:
            print(f"  - M{q.magnitude} {q.place} ({q.time_bjt})")

    if data.world_news:
        print("\n🔴 国际头条预览 (Top 3)：")
        for item in data.world_news[:3]:
            print(f"  - [{item.source}] {item.title}")
    print("=" * 60 + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="自动化全球每日早报系统（多源并发抓取 + AI 深度总结 + 微信合规推送）"
    )
    parser.add_argument(
        "--fetch-only",
        action="store_true",
        help="仅抓取并展示数据统计，不调用大模型、不推送微信",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="执行抓取与早报生成并打印结果，但不推送微信",
    )
    parser.add_argument(
        "--fallback-raw",
        action="store_true",
        help="跳过大模型调用，直接使用本地规则直出早报（适合无 API Key 时快速预览）",
    )
    parser.add_argument(
        "--test-notify",
        action="store_true",
        help="仅发送一条微信测试消息，验证推送通道配置是否打通",
    )
    parser.add_argument(
        "--save-raw",
        type=str,
        default="",
        help="将抓取到的原始结构化数据保存为 JSON 文件路径",
    )
    parser.add_argument(
        "--save-output",
        type=str,
        default="",
        help="将生成的最终早报保存为 Markdown 文件路径",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="输出详细调试日志",
    )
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
            "✅ 恭喜！你的微信推送通道已配置成功。\n"
            "每天北京时间 07:00 左右，系统将自动把全球早报发送到这里。"
        )
        channels = send_notifications(title + "（测试）", test_md, settings)
        logger.info("测试消息发送成功！已送达通道：%s", ", ".join(channels))
        return 0

    # Step 1: Fetch all 5 intelligence categories concurrently
    logger.info("开始并发抓取过去 %d 小时全球情报数据...", settings.lookback_hours)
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
        logger.info("--fetch-only 模式完成，跳过大模型分析与微信推送。")
        return 0

    # Step 2: Generate structured briefing via LLM (or local fallback)
    briefing_md, provider_used = generate_briefing(
        data, settings, force_fallback=args.fallback_raw
    )
    logger.info("早报生成完成（引擎：%s，字符数：%d）", provider_used, len(briefing_md))

    print("\n" + "=" * 60)
    print(briefing_md)
    print("=" * 60 + "\n")

    if args.save_output:
        out_path = Path(args.save_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(briefing_md, encoding="utf-8")
        logger.info("已保存早报文件至：%s", out_path)

    if args.dry_run:
        logger.info("--dry-run 模式完成，跳过微信推送。")
        return 0

    # Step 3: Push to configured WeChat channel(s)
    channels = send_notifications(title, briefing_md, settings)
    logger.info("全球早报推送完成！送达通道：%s", ", ".join(channels))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
