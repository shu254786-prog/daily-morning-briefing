"""Structured LLM briefing synthesizer for rich Web UI + concise WeChat digest."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from .config import Settings
from .fetchers import BriefingData, EarthquakeItem, MarketQuote, NewsItem

logger = logging.getLogger(__name__)

JSON_SYSTEM_PROMPT = """你是一家顶级全球情报数字晨报（对标 The Economist Espresso + Bloomberg Morning Briefing）的总编辑。
每天早晨为高要求读者输出一份「深度 + 广度兼具、零幻觉、全中文」的结构化 JSON 全球早报，用于在精美交互式网页端阅读。

你必须严格遵守以下编辑铁律：
1. **广度覆盖、深度聚类**：
   - 必须充分吸收全部 7 大领域材料，输出 **6 个深度板块**，每个板块精选 **5 到 7 条**高价值报道（总计 30–40 条深度中文新闻，信息量充沛、视角多元，兼顾欧美、中东、亚太与中国视角）。
   - 同一重大事件若被多家媒体报道，合并为一条，同时列出多个来源链接，提炼核心事实、分歧与后续影响。
2. **拒绝流水账，强调因果与意义**：
   - 金融板块必须把昨夜美股/亚太/欧股/黄金/原油/美债/BTC 的**真实涨跌数字**与背后的宏观政策、财报、评级调整或地缘事件关联起来做因果复盘。
   - 科技、AI、医学、航天能源板块必须用通俗清晰的中文讲清“技术突破点是什么 + 对产业或现实生活意味着什么”。
3. **绝对防幻觉（最高红线）**：
   - 所有震级、深度、点位、涨跌幅、汇率、金额与链接必须**严格来自我提供的采集数据**，严禁编造数字或 URL。
   - 每条报道的 `sources` 中只能填写我提供的真实 `url` 和 `name`。
4. **严格 JSON 输出**：
   - 只输出一个合法的 JSON 对象，不要输出任何额外解释文字或 Markdown 代码块以外的内容。
   - 全部正文使用地道、干练的简体中文（公司、机构、人名或模型/论文缩写可保留英文）。

你必须严格按照以下 JSON Schema 输出：
{
  "headline": "一句 40–75 字的今日全球核心洞察总览，点出今日最重要的 2–3 条主线",
  "keywords": ["热词1", "热词2", "热词3", "热词4", "热词5"],
  "top_highlights": [
    {
      "tag": "地缘/财经/AI/医药/亚太",
      "title": "精炼中文标题（18–32字）",
      "brief": "一句 35–60 字核心摘要",
      "url": "最权威的一条原始链接"
    }
  ],
  "market_commentary": "120–200 字全球跨市场总复盘：串讲美股、亚太、欧股、金油、美债与加密资产的联动逻辑和核心驱动因素",
  "sections": [
    {
      "id": "world",
      "icon": "🔴",
      "title": "国际政治与地缘冲突",
      "lead": "40–70 字本板块一句话趋势导读",
      "items": [
        {
          "title": "精炼中文标题",
          "importance": "重大 | 关注 | 趋势",
          "region": "欧美/中东/俄乌/拉美/全球 等简短地区或子领域标签",
          "summary": "80–150 字深度中文报道：交代背景、最新进展、各方立场及影响",
          "sources": [{"name": "来源名", "url": "https://..."}]
        }
      ]
    },
    {
      "id": "asia_china",
      "icon": "🇨🇳",
      "title": "中国与亚太焦点",
      "lead": "...",
      "items": [...]
    },
    {
      "id": "finance",
      "icon": "📈",
      "title": "全球金融与商业深度复盘",
      "lead": "...",
      "items": [...]
    },
    {
      "id": "tech_ai",
      "icon": "🤖",
      "title": "科技、AI 与硬核工程",
      "lead": "...",
      "items": [...]
    },
    {
      "id": "medicine",
      "icon": "🧬",
      "title": "医学与生命科学进展",
      "lead": "...",
      "items": [...]
    },
    {
      "id": "space_energy",
      "icon": "⚡",
      "title": "航天、能源与前沿科学",
      "lead": "...",
      "items": [...]
    }
  ],
  "today_watch": [
    {
      "topic": "关注主题（如某重要财报/政策/地缘节点）",
      "detail": "40–80 字说明为何值得今日持续跟踪"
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
    for idx, q in enumerate(quakes[:12], 1):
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
    """Serialize expanded multi-source data into a rich prompt for deep JSON synthesis."""
    sections = [
        f"日期：{data.date_bjt} | 生成时间：{data.generated_at_bjt} | 时间窗口：过去 {data.lookback_hours} 小时",
        "请严格基于以下多源采集数据，生成符合 Schema 的深度中文 JSON 早报（每个板块 5–7 条，top_highlights 5 条，today_watch 4–5 条）：\n",
        _format_news_block("1. 国际政治 / 战争 / 全球突发", data.world_news, cap=32),
        _format_news_block("2. 中国与亚太焦点", data.asia_china_news, cap=24),
        _format_quakes_block(data.earthquakes),
        _format_news_block("3. 全球自然灾害速报", data.disaster_alerts, cap=8),
        _format_market_block(data.market_quotes),
        _format_news_block("4. 金融与宏观商业快讯", data.finance_news, cap=28),
        _format_news_block("5. 科技与 AI 媒体", data.tech_news, cap=24),
        _format_news_block("6. Hacker News 高热度讨论", data.hn_stories, cap=12),
        _format_news_block("7. Hugging Face 每日热门 AI 论文", data.hf_papers, cap=8),
        _format_news_block("8. arXiv AI/NLP/机器人最新论文", data.arxiv_papers, cap=8),
        _format_news_block("9. 医学与生命科学", data.medicine_news, cap=20),
        _format_news_block("10. 航天、能源与前沿科学", data.space_energy_news, cap=14),
    ]
    return "\n".join(sections)


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Robustly parse JSON even if wrapped in ```json fences or minor surrounding prose."""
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
                generation_config={"max_output_tokens": 12288},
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
        temperature=0.3,
        max_tokens=8192,
    )
    if isinstance(response, str) or not hasattr(response, "choices"):
        preview = str(response)[:200].replace("\n", " ")
        raise RuntimeError(
            f"{provider_label} 未返回有效的 OpenAI JSON 响应（可能是接口已下线或 Base URL 有误）：{preview}"
        )
    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError(f"{provider_label} 返回空内容。")
    return content, f"{provider_label}/{model}"


def build_fallback_structured(data: BriefingData, reason: str = "") -> Dict[str, Any]:
    """Build a valid structured briefing JSON directly from fetched data if LLM is skipped or unavailable."""
    def _items_to_cards(items: List[NewsItem], region: str, limit: int = 8) -> List[Dict[str, Any]]:
        cards = []
        for it in items[:limit]:
            cards.append(
                {
                    "title": it.title,
                    "importance": "关注",
                    "region": region,
                    "summary": it.summary or f"来自 {it.source}（{it.published_bjt}）的最新报道，点击原文查看详情。",
                    "sources": [{"name": it.source, "url": it.link}],
                }
            )
        return cards

    highlights = []
    for tag, pool in [
        ("国际", data.world_news),
        ("亚太", data.asia_china_news),
        ("财经", data.finance_news),
        ("科技", data.tech_news or data.hn_stories),
        ("医学", data.medicine_news),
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
        "headline": f"{data.date_bjt} 全球情报速览（直出模式" + (f"：{reason[:40]}" if reason else "") + "）",
        "keywords": ["全球突发", "亚太焦点", "全球市场", "AI前沿", "生命科学"],
        "top_highlights": highlights,
        "market_commentary": "以下展示最新自动采集的全球 20 项主要股指、商品、外汇与加密资产收盘行情，配置大模型密钥后可开启自动因果复盘。",
        "sections": [
            {
                "id": "world",
                "icon": "🔴",
                "title": "国际政治与地缘冲突",
                "lead": f"过去 {data.lookback_hours} 小时全球重点国际要闻直览。",
                "items": _items_to_cards(data.world_news, "全球", 8),
            },
            {
                "id": "asia_china",
                "icon": "🇨🇳",
                "title": "中国与亚太焦点",
                "lead": "东亚、东南亚及中国相关最新动态。",
                "items": _items_to_cards(data.asia_china_news, "亚太", 8),
            },
            {
                "id": "finance",
                "icon": "📈",
                "title": "全球金融与商业深度复盘",
                "lead": "全球资本市场与重点商业动态。",
                "items": _items_to_cards(data.finance_news, "市场", 8),
            },
            {
                "id": "tech_ai",
                "icon": "🤖",
                "title": "科技、AI 与硬核工程",
                "lead": "硅谷动态、Hacker News 热议与最新 AI 论文。",
                "items": _items_to_cards(data.tech_news + data.hn_stories + data.hf_papers, "科技/AI", 8),
            },
            {
                "id": "medicine",
                "icon": "🧬",
                "title": "医学与生命科学进展",
                "lead": "Nature、Science、STAT、Lancet 等权威进展。",
                "items": _items_to_cards(data.medicine_news, "医药", 6),
            },
            {
                "id": "space_energy",
                "icon": "⚡",
                "title": "航天、能源与前沿科学",
                "lead": "NASA、SpaceNews 与清洁能源进展。",
                "items": _items_to_cards(data.space_energy_news, "前沿", 6),
            },
        ],
        "today_watch": [
            {
                "topic": "全球市场联动观察",
                "detail": "关注美债收益率、美元指数与亚太主要股指开盘联动表现。",
            }
        ],
    }


def render_wechat_digest(
    structured: Dict[str, Any],
    data: BriefingData,
    site_url: str = "",
) -> str:
    """Render a crisp, scannable WeChat push card that links straight to the full interactive Web UI."""
    lines: List[str] = [
        f"## 🌍 全球每日早报｜{data.date_bjt}",
        f"> {structured.get('headline', '')}",
        "",
    ]

    # Prominent web link right at the top when hosted on GitHub Pages
    if site_url:
        page_link = f"{site_url}/?date={data.date_bjt}"
        lines.extend([
            f"📰 **[👉 点击打开今日精美早报网页（交互看板 · 全部报道）]({page_link})**",
            f"*(收录 {data.source_stats.get('succeeded_sources', 0)} 个权威信源 · {data.source_stats.get('total_items', 0)} 条情报 · {len(data.market_quotes)} 项全球行情)*",
            "",
        ])

    # Top 5 highlights
    highlights = structured.get("top_highlights") or []
    if highlights:
        lines.append("### ✨ 今日 5 大必读")
        for idx, h in enumerate(highlights[:5], 1):
            tag = h.get("tag", "要闻")
            title = h.get("title", "")
            brief = h.get("brief", "")
            url = h.get("url", "")
            link_str = f" [原文]({url})" if url else ""
            lines.append(f"{idx}. **[{tag}] {title}** — {brief}{link_str}")
        lines.append("")

    # Compact market snapshot (key 6 indicators)
    key_symbols = {"^GSPC", "^IXIC", "^HSI", "000001.SS", "GC=F", "CL=F", "CNY=X", "BTC-USD"}
    key_quotes = [q for q in data.market_quotes if q.symbol in key_symbols]
    if key_quotes:
        lines.append("### 📈 全球核心行情速览")
        mkt_parts = []
        for q in key_quotes:
            sign = "+" if q.change_pct >= 0 else ""
            icon = "🔺" if q.change_pct > 0 else ("🔻" if q.change_pct < 0 else "➖")
            mkt_parts.append(f"{icon} **{q.name}** `{q.price}` ({sign}{q.change_pct}%)")
        lines.append(" · ".join(mkt_parts[:4]))
        if len(mkt_parts) > 4:
            lines.append(" · ".join(mkt_parts[4:]))
        lines.append("")

    # Top earthquake alert if any >= 5.0
    big_quakes = [q for q in data.earthquakes if q.magnitude >= 5.0]
    if big_quakes:
        q0 = big_quakes[0]
        lines.append(
            f"🌋 **震情提醒**：过去 24h 最高 **M{q0.magnitude}**（{q0.place}，{q0.time_bjt}）"
            + (" ⚠️海啸预警" if q0.tsunami_alert else "")
        )
        lines.append("")

    if site_url:
        lines.append(f"🔗 **完整深度阅读与历史归档**：[打开全球情报晨报网页]({site_url}/?date={data.date_bjt})")
    else:
        # If no site_url configured, include section summaries so WeChat stays self-contained
        for sec in structured.get("sections") or []:
            lines.append(f"### {sec.get('icon', '📌')} {sec.get('title', '')}")
            for it in (sec.get("items") or [])[:4]:
                srcs = it.get("sources") or []
                src_md = f" [{srcs[0]['name']}]({srcs[0]['url']})" if srcs and srcs[0].get("url") else ""
                lines.append(f"- **{it.get('title', '')}**：{it.get('summary', '')}{src_md}")
            lines.append("")

    return "\n".join(lines).strip()


def generate_briefing(
    data: BriefingData,
    settings: Settings,
    force_fallback: bool = False,
) -> Tuple[Dict[str, Any], str, str]:
    """Generate structured JSON briefing + concise WeChat markdown digest.

    Returns:
        (structured_dict, wechat_markdown, provider_used)
    """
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
