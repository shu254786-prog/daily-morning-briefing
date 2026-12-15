"""Structured LLM briefing synthesizer: AI Domain Insights + 8 Deep Sections + Entertainment/Gossip."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from .config import Settings
from .fetchers import BriefingData, EarthquakeItem, MarketQuote, NewsItem

logger = logging.getLogger(__name__)

JSON_SYSTEM_PROMPT = """你是一家顶级全领域全球情报与热点数字晨报的总编辑，为高要求读者每天制作一份「严肃情报 + 跨领域 AI 深度分析 + 体育 + 全网娱乐吃瓜」全景早报（JSON 格式，供 Apple 液态玻璃网页端渲染）。

你必须严格遵守以下编辑铁律：
1. **单独的「AI 全领域深度复盘」栏目（`domain_insights`）**：
   - 必须输出 **8 个领域的独立 AI 深度复盘卡片**（国际政治、中国亚太、金融股市、科技AI、体育赛场、医学科学、航天能源、娱乐吃瓜）。
   - 每张卡片用 80–120 字直击要害地回答：**“过去 24 小时这个领域到底发生了什么大事？背后的底层逻辑、因果或趋势是什么？”**（不要复读单条标题，要做跨事件综合研判！）。
2. **8 大深度板块广度拉满（`sections`）**：
   - 覆盖全部 8 个板块，每个板块精选 **5 到 6 条**有分量的中文报道（总计 **40–48 篇深度报道**）。
   - **体育板块 (`sports`)**：覆盖 NBA、英超/欧冠足球、F1、网球及国内外重磅转会/赛果/伤病与争议。
   - **娱乐大瓜与全网吃瓜板块 (`entertainment`)**：大胆、生动、客观地整理过去 24 小时**国内外娱乐圈大瓜、明星恋情/出轨/离婚/官司争议、国内热搜爆点、B站热门吃瓜视频、电影与游戏圈热梗**（语气可以比严肃新闻更轻松有趣，但严格忠于采集到的真实新闻/热搜，绝不凭空造谣！）。
3. **绝对防幻觉（最高红线）**：
   - 所有震级、深度、点位、涨跌幅、比分、金额与链接必须**严格来自我提供的采集数据**，严禁编造数字或 URL。
   - 每条报道的 `sources` 中只能填写我提供的真实 `url` 和 `name`。
4. **严格 JSON 输出**：
   - 只输出一个合法的 JSON 对象，不要输出任何额外说明文字。
   - 全部正文用自然流畅的简体中文。

你必须严格按照以下 JSON Schema 输出：
{
  "headline": "一句 45–80 字的今日全网全景总览，串联国际、金融、科技与热点主线",
  "keywords": ["热词1", "热词2", "热词3", "热词4", "热词5", "热词6"],
  "domain_insights": [
    {
      "section_id": "world",
      "icon": "🔴",
      "domain": "国际与地缘",
      "mood": "3–6字态势短标签（如：多边博弈升温）",
      "what_happened": "80–120字 AI 综合研判：过去24小时国际政治与地缘到底发生了什么核心主线与连锁影响"
    },
    {"section_id": "finance", "icon": "📈", "domain": "金融与股市", "mood": "...", "what_happened": "..."},
    {"section_id": "tech_ai", "icon": "🤖", "domain": "科技与 AI", "mood": "...", "what_happened": "..."},
    {"section_id": "sports", "icon": "⚽", "domain": "体育赛场", "mood": "...", "what_happened": "..."},
    {"section_id": "asia_china", "icon": "🇨🇳", "domain": "中国与亚太", "mood": "...", "what_happened": "..."},
    {"section_id": "medicine", "icon": "🧬", "domain": "医学与科学", "mood": "...", "what_happened": "..."},
    {"section_id": "space_energy", "icon": "⚡", "domain": "航天与能源", "mood": "...", "what_happened": "..."},
    {"section_id": "entertainment", "icon": "🍉", "domain": "娱乐与吃瓜", "mood": "...", "what_happened": "..."}
  ],
  "top_highlights": [
    {
      "tag": "国际/财经/AI/体育/吃瓜/医药",
      "title": "精炼中文标题（18–32字）",
      "brief": "一句 35–60 字核心摘要",
      "url": "最权威的一条原始链接"
    }
  ],
  "market_commentary": "120–200 字全球跨市场总复盘：串讲美股、亚太、欧股、金银油、汇率、美债与加密资产的联动逻辑和驱动因素",
  "sections": [
    {
      "id": "world",
      "icon": "🔴",
      "title": "国际政治与地缘冲突",
      "lead": "35–65 字板块导读",
      "items": [
        {
          "title": "精炼中文标题",
          "importance": "重大 | 关注 | 趋势",
          "region": "简短地区或子领域标签",
          "summary": "75–135 字深度中文报道：事实进展 + 因果与影响",
          "sources": [{"name": "来源名", "url": "https://..."}]
        }
      ]
    },
    {"id": "asia_china", "icon": "🇨🇳", "title": "中国与亚太焦点", "lead": "...", "items": [...]},
    {"id": "finance", "icon": "📈", "title": "全球金融与商业复盘", "lead": "...", "items": [...]},
    {"id": "tech_ai", "icon": "🤖", "title": "科技、AI 与硬核工程", "lead": "...", "items": [...]},
    {"id": "sports", "icon": "⚽", "title": "体育全视野（NBA / 足球 / 综合）", "lead": "...", "items": [...]},
    {"id": "medicine", "icon": "🧬", "title": "医学与生命科学进展", "lead": "...", "items": [...]},
    {"id": "space_energy", "icon": "⚡", "title": "航天、能源与前沿科学", "lead": "...", "items": [...]},
    {"id": "entertainment", "icon": "🍉", "title": "娱乐大瓜、八卦与影视热梗", "lead": "...", "items": [...]}
  ],
  "today_watch": [
    {
      "topic": "关注主题",
      "detail": "40–80 字说明为何值得今日跟踪"
    }
  ]
}
"""


def _format_news_block(title: str, items: List[NewsItem], cap: int) -> str:
    subset = items[:cap]
    if not subset:
        return f"### {title}\n（暂无新条目）\n"
    lines = [f"### {title}（提供 {len(subset)} 条）"]
    for idx, item in enumerate(subset, 1):
        summary_part = f" | 摘要: {item.summary}" if item.summary else ""
        lines.append(
            f"{idx}. [{item.source}] ({item.published_bjt}) {item.title}{summary_part} | URL: {item.link}"
        )
    return "\n".join(lines) + "\n"


def _format_quakes_block(quakes: List[EarthquakeItem]) -> str:
    if not quakes:
        return "### USGS 全球地震（过去 24h M4.5+）\n（过去 24 小时无 M4.5+ 记录）\n"
    lines = [f"### USGS 全球地震（共 {len(quakes)} 条，按震级降序）"]
    for idx, q in enumerate(quakes[:10], 1):
        depth = f"深度 {q.depth_km}km" if q.depth_km is not None else "深度未知"
        tsunami = "⚠️海啸预警" if q.tsunami_alert else "无海啸预警"
        lines.append(
            f"{idx}. M{q.magnitude} | {q.place} | {depth} | {tsunami} | 北京时间 {q.time_bjt} | URL: {q.link}"
        )
    return "\n".join(lines) + "\n"


def _format_market_block(quotes: List[MarketQuote]) -> str:
    if not quotes:
        return "### 全球主要市场行情\n（行情暂不可用）\n"
    lines = ["### 全球 20 项主要市场行情（yfinance）"]
    for q in quotes:
        sign = "+" if q.change >= 0 else ""
        unit = f" {q.unit}" if q.unit else ""
        lines.append(
            f"- [{q.group}] {q.name} ({q.symbol}): {q.price}{unit} "
            f"({sign}{q.change}, {sign}{q.change_pct}%) | 交易日: {q.trade_date}"
        )
    return "\n".join(lines) + "\n"


def build_user_prompt(data: BriefingData) -> str:
    """Serialize all 9 domains + hot trends + Bilibili videos into a rich prompt."""
    sections = [
        f"日期：{data.date_bjt} | 生成时间：{data.generated_at_bjt} | 回溯窗口：过去 {data.lookback_hours} 小时",
        "请严格基于以下全领域实时采集数据，生成完整的 JSON 晨报（domain_insights 8 张必全、sections 8 大板块每块 5–6 条、top_highlights 6 条、today_watch 5 条）：\n",
        _format_news_block("1. 国际政治 / 战争 / 全球突发", data.world_news, cap=28),
        _format_news_block("2. 中国与亚太焦点", data.asia_china_news, cap=22),
        _format_quakes_block(data.earthquakes),
        _format_market_block(data.market_quotes),
        _format_news_block("3. 金融与宏观商业快讯", data.finance_news, cap=26),
        _format_news_block("4. 科技与 AI 媒体", data.tech_news, cap=24),
        _format_news_block("5. Hacker News 高热度讨论", data.hn_stories, cap=10),
        _format_news_block("6. Hugging Face 每日热门 AI 论文", data.hf_papers, cap=6),
        _format_news_block("7. arXiv AI/NLP/机器人论文", data.arxiv_papers, cap=6),
        _format_news_block("8. 体育全视野（NBA / 足球 / F1 / 综合）", data.sports_news, cap=26),
        _format_news_block("9. 医学与生命科学", data.medicine_news, cap=18),
        _format_news_block("10. 航天、能源与前沿科学", data.space_energy_news, cap=14),
        _format_news_block("11. 全球娱乐大瓜、绯闻八卦与影视游戏", data.entertainment_news, cap=30),
        _format_news_block("12. 国内全网实时热搜（头条/百度/B站热搜，含社会与娱乐大瓜）", data.hot_trends, cap=35),
        _format_news_block("13. B站当下热门视频（含吃瓜/娱乐/热点视频）", data.bilibili_videos, cap=18),
    ]
    return "\n".join(sections)


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict) or "sections" not in parsed:
        raise ValueError("LLM JSON 缺少必填字段 'sections'")
    return parsed


def _resolve_provider(settings: Settings) -> str:
    provider = settings.llm_provider
    if provider in {"gemini", "openai", "github"}:
        return provider

    if settings.gemini_api_key:
        return "gemini"
    if settings.openai_api_key:
        return "openai"
    if settings.github_token:
        return "github"

    raise RuntimeError(
        "未检测到可用的大模型凭证。请在环境变量或 .env 中配置 GEMINI_API_KEY 或 OPENAI_API_KEY。"
    )


def _call_gemini(user_prompt: str, settings: Settings) -> Tuple[str, str]:
    if not settings.gemini_api_key:
        raise RuntimeError("LLM_PROVIDER=gemini 但未配置 GEMINI_API_KEY。")

    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)

    candidate_models: List[str] = []
    for m in [settings.gemini_model, *settings.gemini_fallback_models]:
        if m and m not in candidate_models:
            candidate_models.append(m)

    last_err: Optional[Exception] = None
    for idx, model_name in enumerate(candidate_models):
        try:
            logger.info("Calling Gemini Interactions API (model=%s)...", model_name)
            interaction = client.interactions.create(
                model=model_name,
                input=user_prompt,
                system_instruction=JSON_SYSTEM_PROMPT,
                generation_config={"max_output_tokens": 16384},
                store=False,
            )
            text = (interaction.output_text or "").strip()
            if not text:
                raise RuntimeError(
                    f"Gemini ({model_name}) 返回空文本 (status={getattr(interaction, 'status', 'unknown')})"
                )
            return text, f"gemini/{model_name}"
        except Exception as exc:
            last_err = exc
            if idx + 1 < len(candidate_models):
                logger.warning(
                    "Gemini 模型 %s 调用失败（%s），自动切换备选模型 %s...",
                    model_name,
                    exc,
                    candidate_models[idx + 1],
                )
            else:
                logger.error("所有 Gemini 备选模型均调用失败。")

    raise RuntimeError(f"Gemini 调用失败: {last_err}")


def _call_openai_compatible(
    user_prompt: str,
    api_key: str,
    base_url: str,
    model: str,
    provider_label: str,
) -> Tuple[str, str]:
    if not api_key:
        raise RuntimeError(f"未配置 {provider_label} 所需的 API Key / Token。")

    from openai import OpenAI

    client_kwargs: Dict[str, Any] = {"api_key": api_key, "timeout": 150.0}
    if base_url:
        client_kwargs["base_url"] = base_url

    client = OpenAI(**client_kwargs)
    logger.info("Calling %s (model=%s, base_url=%s)...", provider_label, model, base_url or "default")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": JSON_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.35,
        max_tokens=12288,
    )
    if isinstance(response, str) or not hasattr(response, "choices"):
        preview = str(response)[:200].replace("\n", " ")
        raise RuntimeError(
            f"{provider_label} 未返回有效的 OpenAI JSON 响应：{preview}"
        )
    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError(f"{provider_label} 返回空内容。")
    return content, f"{provider_label}/{model}"


def build_fallback_structured(data: BriefingData, reason: str = "") -> Dict[str, Any]:
    def _items_to_cards(items: List[NewsItem], region: str, limit: int = 6) -> List[Dict[str, Any]]:
        return [
            {
                "title": it.title,
                "importance": "关注",
                "region": region,
                "summary": it.summary or f"来自 {it.source}（{it.published_bjt}），点击原文查看完整详情。",
                "sources": [{"name": it.source, "url": it.link}],
            }
            for it in items[:limit]
        ]

    highlights = []
    for tag, pool in [
        ("国际", data.world_news),
        ("财经", data.finance_news),
        ("科技", data.tech_news or data.hn_stories),
        ("体育", data.sports_news),
        ("吃瓜", data.entertainment_news or data.hot_trends),
        ("医药", data.medicine_news),
    ]:
        if pool:
            it = pool[0]
            highlights.append(
                {
                    "tag": tag,
                    "title": it.title,
                    "brief": it.summary[:80] if it.summary else f"来源：{it.source}",
                    "url": it.link,
                }
            )

    return {
        "headline": f"{data.date_bjt} 全领域全球情报早报（直出模式" + (f"：{reason[:35]}" if reason else "") + "）",
        "keywords": ["全球突发", "全球市场", "AI前沿", "体育热点", "娱乐大瓜", "生命科学"],
        "domain_insights": [
            {"section_id": "world", "icon": "🔴", "domain": "国际与地缘", "mood": "直出模式", "what_happened": f"已采集 {len(data.world_news)} 条国际要闻，点击下方板块查看详情。"},
            {"section_id": "finance", "icon": "📈", "domain": "金融与股市", "mood": "行情就绪", "what_happened": f"已采集 {len(data.market_quotes)} 项全球市场指标与 {len(data.finance_news)} 条财经快讯。"},
            {"section_id": "tech_ai", "icon": "🤖", "domain": "科技与 AI", "mood": "前沿跟踪", "what_happened": f"已汇总 {len(data.tech_news) + len(data.hn_stories) + len(data.hf_papers)} 条科技、HN 与 AI 论文动态。"},
            {"section_id": "sports", "icon": "⚽", "domain": "体育赛场", "mood": "赛果速览", "what_happened": f"已采集 {len(data.sports_news)} 条 NBA、足球、F1 与综合体育动态。"},
            {"section_id": "asia_china", "icon": "🇨🇳", "domain": "中国与亚太", "mood": "区域聚焦", "what_happened": f"已采集 {len(data.asia_china_news)} 条中国与亚太重点报道。"},
            {"section_id": "medicine", "icon": "🧬", "domain": "医学与科学", "mood": "科研进展", "what_happened": f"已采集 {len(data.medicine_news)} 条权威期刊与生命科学更新。"},
            {"section_id": "space_energy", "icon": "⚡", "domain": "航天与能源", "mood": "探索前沿", "what_happened": f"已采集 {len(data.space_energy_news)} 条航天与新能源报道。"},
            {"section_id": "entertainment", "icon": "🍉", "domain": "娱乐与吃瓜", "mood": "热搜直达", "what_happened": f"已聚合 {len(data.entertainment_news)} 条国内外娱乐八卦、{len(data.hot_trends)} 条热搜及 {len(data.bilibili_videos)} 条 B站热门视频。"},
        ],
        "top_highlights": highlights,
        "market_commentary": "以下展示最新自动采集的全球 20 项主要股指、商品、外汇与加密资产收盘行情。",
        "sections": [
            {"id": "world", "icon": "🔴", "title": "国际政治与地缘冲突", "lead": "全球国际要闻速览。", "items": _items_to_cards(data.world_news, "全球", 6)},
            {"id": "asia_china", "icon": "🇨🇳", "title": "中国与亚太焦点", "lead": "中国与亚太动态。", "items": _items_to_cards(data.asia_china_news, "亚太", 6)},
            {"id": "finance", "icon": "📈", "title": "全球金融与商业复盘", "lead": "全球市场与商业快讯。", "items": _items_to_cards(data.finance_news, "市场", 6)},
            {"id": "tech_ai", "icon": "🤖", "title": "科技、AI 与硬核工程", "lead": "科技媒体与 AI 论文。", "items": _items_to_cards(data.tech_news + data.hn_stories, "科技/AI", 6)},
            {"id": "sports", "icon": "⚽", "title": "体育全视野（NBA / 足球 / 综合）", "lead": "全球各大联赛与体坛焦点。", "items": _items_to_cards(data.sports_news, "体育", 6)},
            {"id": "medicine", "icon": "🧬", "title": "医学与生命科学进展", "lead": "权威期刊与医学突破。", "items": _items_to_cards(data.medicine_news, "医药", 6)},
            {"id": "space_energy", "icon": "⚡", "title": "航天、能源与前沿科学", "lead": "NASA、太空与能源。", "items": _items_to_cards(data.space_energy_news, "前沿", 6)},
            {"id": "entertainment", "icon": "🍉", "title": "娱乐大瓜、八卦与影视热梗", "lead": "全网热搜、欧美八卦与热门视频。", "items": _items_to_cards(data.entertainment_news + data.hot_trends, "吃瓜", 6)},
        ],
        "today_watch": [{"topic": "今日全网热点追踪", "detail": "关注全球市场开盘表现与各大热搜话题后续进展。"}],
    }


def render_wechat_digest(
    structured: Dict[str, Any],
    data: BriefingData,
    site_url: str = "",
) -> str:
    """Render a crisp WeChat push card linking directly to the Apple Liquid Glass Web UI."""
    lines: List[str] = [
        f"## ✦ 全球情报晨报｜{data.date_bjt}",
        f"> {structured.get('headline', '')}",
        "",
    ]

    if site_url:
        page_link = f"{site_url}/?date={data.date_bjt}"
        lines.extend([
            f"📰 **[👉 点击打开今日液态玻璃网页早报（8大AI复盘 · 娱乐吃瓜 · 全部报道）]({page_link})**",
            f"*(聚合 {data.source_stats.get('succeeded_sources', 0)} 个信源 · {data.source_stats.get('total_items', 0)} 条情报/热搜/视频 · {len(data.market_quotes)} 项全球行情)*",
            "",
        ])

    # Crisp 1-line AI pulse per key domain
    insights = structured.get("domain_insights") or []
    if insights:
        lines.append("### 🧠 AI 各领域一句话复盘")
        for ins in insights[:6]:
            wh = str(ins.get("what_happened", ""))
            short = wh[:56] + ("…" if len(wh) > 56 else "")
            lines.append(f"- {ins.get('icon', '•')} **{ins.get('domain', '')}**（{ins.get('mood', '')}）：{short}")
        lines.append("")

    # Compact market snapshot
    key_symbols = {"^GSPC", "^IXIC", "^HSI", "000001.SS", "GC=F", "CL=F", "CNY=X", "BTC-USD"}
    key_quotes = [q for q in data.market_quotes if q.symbol in key_symbols]
    if key_quotes:
        lines.append("### 📈 核心行情速览")
        mkt_parts = []
        for q in key_quotes:
            sign = "+" if q.change_pct >= 0 else ""
            icon = "🔺" if q.change_pct > 0 else ("🔻" if q.change_pct < 0 else "➖")
            mkt_parts.append(f"{icon} **{q.name}** `{q.price}` ({sign}{q.change_pct}%)")
        lines.append(" · ".join(mkt_parts[:4]))
        if len(mkt_parts) > 4:
            lines.append(" · ".join(mkt_parts[4:]))
        lines.append("")

    # Top highlights
    highlights = structured.get("top_highlights") or []
    if highlights:
        lines.append("### ✨ 今日必读与吃瓜精选")
        for idx, h in enumerate(highlights[:6], 1):
            url = h.get("url", "")
            link_str = f" [原文]({url})" if url else ""
            lines.append(f"{idx}. **[{h.get('tag', '焦点')}] {h.get('title', '')}** — {h.get('brief', '')}{link_str}")
        lines.append("")

    if site_url:
        lines.append(f"🔗 **完整交互阅读、吃瓜视频与 30 天归档**：[立即打开早报网页]({site_url}/?date={data.date_bjt})")
    return "\n".join(lines).strip()


def generate_briefing(
    data: BriefingData,
    settings: Settings,
    force_fallback: bool = False,
) -> Tuple[Dict[str, Any], str, str]:
    if force_fallback:
        structured = build_fallback_structured(data, reason="手动启用 --fallback-raw")
        wechat_md = render_wechat_digest(structured, data, settings.site_base_url)
        return structured, wechat_md, "fallback/raw"

    user_prompt = build_user_prompt(data)

    try:
        provider = _resolve_provider(settings)
        if provider == "gemini":
            raw_text, engine = _call_gemini(user_prompt, settings)
        elif provider == "github":
            raw_text, engine = _call_openai_compatible(
                user_prompt=user_prompt,
                api_key=settings.github_token,
                base_url=settings.github_models_base_url,
                model=settings.github_model,
                provider_label="github-models",
            )
        elif provider == "openai":
            raw_text, engine = _call_openai_compatible(
                user_prompt=user_prompt,
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                model=settings.openai_model,
                provider_label="openai-compat",
            )
        else:
            raise RuntimeError(f"不支持的 LLM_PROVIDER: {provider}")

        structured = _extract_json_object(raw_text)
        wechat_md = render_wechat_digest(structured, data, settings.site_base_url)
        return structured, wechat_md, engine
    except Exception as exc:
        if settings.llm_fallback_raw:
            logger.error("LLM 生成或 JSON 解析失败，已触发兜底直出模式：%s", exc)
            structured = build_fallback_structured(data, reason=str(exc))
            wechat_md = render_wechat_digest(structured, data, settings.site_base_url)
            return structured, wechat_md, "fallback/raw"
        raise
