"""LLM briefing synthesizer supporting Gemini, GitHub Models (free), and OpenAI-compatible APIs."""

from __future__ import annotations

import logging
from typing import List, Tuple

from .config import Settings
from .fetchers import BriefingData, EarthquakeItem, MarketQuote, NewsItem

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一位服务于高要求个人读者的全球情报主编，每天早晨 07:00（北京时间）为读者撰写一份 3–5 分钟可读完的高密度《全球每日早报》。

你必须严格遵守以下 5 条编辑铁律：
1. **去重聚类**：同一重大事件若被多家媒体重复报道，必须合并为一条，提炼核心事实、进展与各方态度，不要重复罗列。
2. **拒绝流水账**：
   - 金融板块必须把“昨夜指数/黄金/原油/美债/BTC 的真实涨跌数字”与“背后的宏观数据、政策表态或财报事件”关联起来，解释涨跌原因。
   - 科技与医学板块必须用通俗易懂的中文讲清楚“突破点是什么 + 现实意义/影响是什么”，避免照搬英文学术腔。
3. **严格防幻觉（最高优先级）**：
   - 所有震级、震源深度、涨跌幅、点位、汇率、时间必须**严格来自我提供的采集数据**，绝不编造、补全或猜测未给出的数字或事件。
   - 重要新闻请在句末附带原始链接，格式为 `[来源](URL)`；如果某板块在过去 24 小时确实无重大突发（如无显著强震），请如实简短说明。
4. **中文与移动端友好排版**：
   - 全部输出为简体中文（专有名词、公司/机构缩写、论文或产品名可保留英文）。
   - 控制总篇幅在 **1000–1600 中文字**，适合手机微信 3–5 分钟快速扫读，每条用简明要点符号 `- ` 呈现，善用重点加粗，避免冗长段落。
5. **固定 5 大板块结构（标题必须原样保留）**：
   - 顶部先写一行标题：`🌍 全球每日早报｜YYYY-MM-DD（北京时间）` 和一句 40 字以内的「今日一句话总览」。
   - 随后严格按以下 5 个二级标题顺序输出：
     ## 🔴 睡眠期间重大突发（政治 / 冲突 / 地震灾害）
     ## 📈 全球市场与股市涨跌复盘
     ## 🤖 科技与 AI 新动向
     ## 🧬 医学与生命科学进展
     ## 📅 今日重点关注（财报 / 经济数据 / 议程）
   - 在 `📅 今日重点关注` 中，仅提炼采集材料中明确提到今日/即将发生的会议、财报、政策节点、科学或地缘议程；若采集材料中未明确列出具体时间表，则结合昨夜主线给出 2–3 条今日值得跟踪的观察点，不要凭空编造具体财报或数据发布时间。
"""


def _format_news_block(title: str, items: List[NewsItem]) -> str:
    if not items:
        return f"### {title}\n（本次未采集到过去时间窗口内的新条目）\n"
    lines = [f"### {title}（共 {len(items)} 条）"]
    for idx, item in enumerate(items, 1):
        summary_part = f" | 摘要: {item.summary}" if item.summary else ""
        lines.append(
            f"{idx}. [{item.source}] ({item.published_bjt}) {item.title}{summary_part} | 链接: {item.link}"
        )
    return "\n".join(lines) + "\n"


def _format_quakes_block(quakes: List[EarthquakeItem]) -> str:
    if not quakes:
        return "### USGS 全球地震（过去 24h M4.5+）\n（过去 24 小时无 M4.5 及以上地震记录或接口暂不可用）\n"
    lines = [f"### USGS 全球地震（共 {len(quakes)} 条，按震级降序）"]
    for idx, q in enumerate(quakes, 1):
        depth = f"深度 {q.depth_km}km" if q.depth_km is not None else "深度未知"
        tsunami = "⚠️海啸预警" if q.tsunami_alert else "无海啸预警"
        lines.append(
            f"{idx}. M{q.magnitude} | {q.place} | {depth} | {tsunami} | 北京时间 {q.time_bjt} | 链接: {q.link}"
        )
    return "\n".join(lines) + "\n"


def _format_market_block(quotes: List[MarketQuote]) -> str:
    if not quotes:
        return "### 全球主要市场行情\n（行情数据暂不可用）\n"
    lines = ["### 全球主要市场最新收盘/实时行情（yfinance）"]
    for q in quotes:
        sign = "+" if q.change >= 0 else ""
        unit = f" {q.unit}" if q.unit else ""
        lines.append(
            f"- [{q.group}] {q.name} ({q.symbol}): {q.price}{unit} "
            f"({sign}{q.change}, {sign}{q.change_pct}%) | 最新交易日: {q.trade_date}"
        )
    return "\n".join(lines) + "\n"


def build_user_prompt(data: BriefingData) -> str:
    """Serialize fetched multi-source data into a compact, structured prompt."""
    sections = [
        f"生成时间：{data.generated_at_bjt}",
        f"回溯时间窗口：过去 {data.lookback_hours} 小时",
        "以下是本次自动采集的原始事实材料，请严格基于这些材料撰写今日《全球每日早报》：\n",
        _format_news_block("1. 国际政治 / 战争 / 突发新闻", data.world_news),
        _format_quakes_block(data.earthquakes),
        _format_news_block("2. 全球自然灾害预警 (GDACS)", data.disaster_alerts),
        _format_market_block(data.market_quotes),
        _format_news_block("3. 财经与市场快讯", data.finance_news),
        _format_news_block("4. 科技与 AI 媒体动态", data.tech_news),
        _format_news_block("5. Hacker News 高热度讨论", data.hn_stories),
        _format_news_block("6. arXiv AI/NLP 最新论文", data.arxiv_papers),
        _format_news_block("7. 医学与生命科学动态", data.medicine_news),
    ]
    return "\n".join(sections)


def _resolve_provider(settings: Settings) -> str:
    provider = settings.llm_provider
    if provider in {"gemini", "openai", "github"}:
        return provider

    # Auto selection priority: Gemini -> OpenAI-compatible -> GitHub Models (free in Actions)
    if settings.gemini_api_key:
        return "gemini"
    if settings.openai_api_key:
        return "openai"
    if settings.github_token:
        return "github"

    raise RuntimeError(
        "未检测到可用的大模型凭证。请在环境变量或 .env 中配置以下任一项：\n"
        "  1) GITHUB_TOKEN（GitHub Actions 免费 GitHub Models，零注册）\n"
        "  2) GEMINI_API_KEY（Google AI Studio 免费层）\n"
        "  3) OPENAI_API_KEY + OPENAI_BASE_URL（硅基流动免费模型 / Groq / DeepSeek / 通义千问等）"
    )


def _call_gemini(user_prompt: str, settings: Settings) -> Tuple[str, str]:
    if not settings.gemini_api_key:
        raise RuntimeError("LLM_PROVIDER=gemini 但未配置 GEMINI_API_KEY。")

    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)

    # Deduplicated ordered model chain: primary model + fast high-availability fallbacks
    candidate_models: List[str] = []
    for m in [settings.gemini_model, *settings.gemini_fallback_models]:
        if m and m not in candidate_models:
            candidate_models.append(m)

    last_err: Exception | None = None
    for idx, model_name in enumerate(candidate_models):
        try:
            logger.info("Calling Gemini Interactions API (model=%s)...", model_name)
            interaction = client.interactions.create(
                model=model_name,
                input=user_prompt,
                system_instruction=SYSTEM_PROMPT,
                generation_config={"max_output_tokens": 4096},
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

    client_kwargs = {"api_key": api_key, "timeout": 120.0}
    if base_url:
        client_kwargs["base_url"] = base_url

    client = OpenAI(**client_kwargs)
    logger.info("Calling %s (model=%s, base_url=%s)...", provider_label, model, base_url or "default")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
        max_tokens=4096,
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


def build_fallback_briefing(data: BriefingData, reason: str = "") -> str:
    """Rule-based fallback briefing when LLM is skipped (--fallback-raw) or temporarily unavailable."""
    date_str = data.generated_at_bjt.split(" ")[0]
    lines: List[str] = [
        f"🌍 全球每日早报｜{date_str}（北京时间）",
        "> ⚡ 当前为本地直出摘要模式" + (f"（原因：{reason}）" if reason else ""),
        "",
        "## 🔴 睡眠期间重大突发（政治 / 冲突 / 地震灾害）",
    ]

    if data.world_news:
        for item in data.world_news[:6]:
            lines.append(f"- [{item.source}] {item.title} ({item.published_bjt}) [原文]({item.link})")
    else:
        lines.append("- 暂无国际突发新闻采集结果。")

    if data.earthquakes:
        top_q = data.earthquakes[:4]
        for q in top_q:
            depth = f"深度 {q.depth_km}km" if q.depth_km is not None else ""
            tsunami = "⚠️海啸预警" if q.tsunami_alert else ""
            lines.append(
                f"- 🌋 地震 M{q.magnitude}：{q.place}（{depth} {tsunami}，{q.time_bjt}）[USGS]({q.link})"
            )
    else:
        lines.append("- 过去 24 小时未监测到 M4.5+ 显著地震。")

    lines.extend(["", "## 📈 全球市场与股市涨跌复盘"])
    if data.market_quotes:
        for q in data.market_quotes:
            sign = "+" if q.change >= 0 else ""
            arrow = "🔺" if q.change > 0 else ("🔻" if q.change < 0 else "➖")
            unit = f" {q.unit}" if q.unit else ""
            lines.append(f"- {arrow} **{q.name}**：{q.price}{unit}（{sign}{q.change_pct}%，{q.trade_date}）")
    if data.finance_news:
        lines.append("- 财经要闻速览：")
        for item in data.finance_news[:4]:
            lines.append(f"  - [{item.source}] {item.title} [原文]({item.link})")

    lines.extend(["", "## 🤖 科技与 AI 新动向"])
    for item in data.tech_news[:4]:
        lines.append(f"- [{item.source}] {item.title} [原文]({item.link})")
    for item in data.hn_stories[:3]:
        lines.append(f"- [HN {item.extra.get('score', 0)}分] {item.title} [原文]({item.link})")
    for item in data.arxiv_papers[:2]:
        lines.append(f"- [arXiv] {item.title} [论文]({item.link})")

    lines.extend(["", "## 🧬 医学与生命科学进展"])
    if data.medicine_news:
        for item in data.medicine_news[:5]:
            lines.append(f"- [{item.source}] {item.title} [原文]({item.link})")
    else:
        lines.append("- 近期权威医学期刊暂无新更新。")

    lines.extend([
        "",
        "## 📅 今日重点关注（财报 / 经济数据 / 议程）",
        "- 建议配置免费大模型密钥（GitHub Models 或 Google Gemini）以开启自动深度因果分析与今日议程提炼。",
    ])
    return "\n".join(lines)


def generate_briefing(
    data: BriefingData,
    settings: Settings,
    force_fallback: bool = False,
) -> Tuple[str, str]:
    """Generate the structured morning briefing. Returns (markdown_text, provider_used)."""
    if force_fallback:
        return build_fallback_briefing(data, reason="手动启用 --fallback-raw"), "fallback/raw"

    user_prompt = build_user_prompt(data)

    try:
        provider = _resolve_provider(settings)
        if provider == "gemini":
            return _call_gemini(user_prompt, settings)
        if provider == "github":
            return _call_openai_compatible(
                user_prompt=user_prompt,
                api_key=settings.github_token,
                base_url=settings.github_models_base_url,
                model=settings.github_model,
                provider_label="github-models",
            )
        if provider == "openai":
            return _call_openai_compatible(
                user_prompt=user_prompt,
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                model=settings.openai_model,
                provider_label="openai-compat",
            )
        raise RuntimeError(f"不支持的 LLM_PROVIDER: {provider}")
    except Exception as exc:
        if settings.llm_fallback_raw:
            logger.error("LLM 生成失败，已触发兜底直出模式：%s", exc)
            return build_fallback_briefing(data, reason=str(exc)), "fallback/raw"
        raise
