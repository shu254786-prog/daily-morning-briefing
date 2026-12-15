"""Compliant WeChat notification channels with UTF-8 byte-safe auto-chunking.

Supported official / compliant channels (NO unofficial personal WeChat protocols):
  1. wecom_app     - 企业微信自建应用 + 个人微信「微信插件」(default & recommended)
  2. pushplus      - PushPlus 微信推送 (Markdown supported)
  3. serverchan    - Server酱 (Markdown supported)
  4. wecom_webhook - 企业微信群机器人 Webhook (Markdown supported)
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any, Dict, List

import requests
from websockets.sync.client import connect as ws_connect

from .config import Settings

logger = logging.getLogger(__name__)

_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
_HEADING_RE = re.compile(r"^#{1,6}\s+", re.MULTILINE)
_QUOTE_RE = re.compile(r"^>\s?", re.MULTILINE)


def markdown_to_wecom_text(md: str) -> str:
    """Convert Markdown into clean mobile-readable plain text for WeChat Plugin (`msgtype=text`).

    Personal WeChat's WeCom Plugin does NOT render `msgtype=markdown` (shows "暂不支持查看此消息类型"),
    so converting to crisp plain text with clickable URLs ensures native reading in personal WeChat.
    """
    text = md.strip()
    text = _LINK_RE.sub(r"\1 \2", text)
    text = _BOLD_RE.sub(r"【\1】", text)
    text = _HEADING_RE.sub("", text)
    text = _QUOTE_RE.sub("", text)
    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_by_utf8_bytes(text: str, max_bytes: int = 1900) -> List[str]:
    """Split text cleanly along section/line boundaries so every chunk stays within max_bytes UTF-8."""
    if len(text.encode("utf-8")) <= max_bytes:
        return [text]

    # Prefer splitting at blank lines / paragraphs first, then individual lines
    blocks = text.split("\n\n")
    chunks: List[str] = []
    current = ""

    def _flush() -> None:
        nonlocal current
        if current.strip():
            chunks.append(current.strip())
        current = ""

    def _append_unit(unit: str, sep: str) -> None:
        nonlocal current
        candidate = f"{current}{sep}{unit}" if current else unit
        if len(candidate.encode("utf-8")) <= max_bytes:
            current = candidate
            return

        _flush()
        if len(unit.encode("utf-8")) <= max_bytes:
            current = unit
            return

        # Fallback: unit itself exceeds max_bytes -> split line by line, then char by char
        if sep == "\n\n" and "\n" in unit:
            for line in unit.split("\n"):
                _append_unit(line, "\n")
            return

        buf = ""
        for ch in unit:
            if len((buf + ch).encode("utf-8")) > max_bytes:
                if buf:
                    chunks.append(buf)
                buf = ch
            else:
                buf += ch
        if buf:
            current = buf

    for block in blocks:
        _append_unit(block, "\n\n")
    _flush()

    if len(chunks) <= 1:
        return chunks

    # Prefix multi-part indicators while staying safely under API byte limit
    total = len(chunks)
    return [f"【第 {i}/{total} 部分】\n{chunk}" for i, chunk in enumerate(chunks, 1)]


# =============================================================================
# Channel 1: 企业微信自建应用 (wecom_app) — 最稳、免费、可直达个人微信
# =============================================================================


def _get_wecom_access_token(corp_id: str, secret: str, api_base: str, timeout: int) -> str:
    url = f"{api_base}/cgi-bin/gettoken"
    resp = requests.get(
        url,
        params={"corpid": corp_id, "corpsecret": secret},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("errcode") != 0 or not data.get("access_token"):
        raise RuntimeError(f"企业微信获取 access_token 失败: {data}")
    return str(data["access_token"])


def send_wecom_app(content_md: str, settings: Settings) -> None:
    if not (settings.wecom_corp_id and settings.wecom_agent_id and settings.wecom_secret):
        raise RuntimeError(
            "wecom_app 配置不完整：需要同时配置 WECOM_CORP_ID、WECOM_AGENT_ID、WECOM_SECRET。"
        )

    api_base = settings.wecom_api_base_url or "https://qyapi.weixin.qq.com"
    token = _get_wecom_access_token(
        settings.wecom_corp_id, settings.wecom_secret, api_base, settings.request_timeout
    )
    send_url = f"{api_base}/cgi-bin/message/send?access_token={token}"

    msg_type = settings.wecom_msg_type if settings.wecom_msg_type in {"text", "markdown"} else "text"
    body_text = markdown_to_wecom_text(content_md) if msg_type == "text" else content_md

    # WeCom app message hard limit is 2048 UTF-8 bytes; reserve ~140 bytes for part header
    chunks = split_by_utf8_bytes(body_text, max_bytes=1880)
    logger.info("Sending via wecom_app (msgtype=%s, parts=%d)...", msg_type, len(chunks))

    for idx, chunk in enumerate(chunks, 1):
        payload: Dict[str, object] = {
            "touser": settings.wecom_to_user,
            "msgtype": msg_type,
            "agentid": int(settings.wecom_agent_id),
            msg_type: {"content": chunk},
            "enable_duplicate_check": 0,
        }
        resp = requests.post(send_url, json=payload, timeout=settings.request_timeout)
        resp.raise_for_status()
        res = resp.json()
        if res.get("errcode") != 0:
            if res.get("errcode") == 60020:
                raise RuntimeError(
                    f"企业微信返回 60020（IP 不在「企业可信 IP」白名单内）：{res.get('errmsg', '')}\n"
                    "说明：GitHub Actions 动态 IP 无法直接加入企业微信固定 IP 白名单。\n"
                    "解决方式（任选其一，详见 README.md）：\n"
                    "  1) 改用 PushPlus（设置 NOTIFY_CHANNEL=pushplus + PUSHPLUS_TOKEN），免 IP 白名单、直达个人微信；\n"
                    "  2) 或配置 WECOM_API_BASE_URL 指向固定出口 IP 的反代；\n"
                    "  3) 或改用企业微信群机器人 Webhook（NOTIFY_CHANNEL=wecom_webhook）。"
                )
            raise RuntimeError(f"企业微信自建应用发送第 {idx}/{len(chunks)} 段失败: {res}")
        if idx < len(chunks):
            time.sleep(0.6)


# =============================================================================
# Channel 2: PushPlus (pushplus) — 扫码即用、原生支持 Markdown
# =============================================================================


def send_pushplus(title: str, content_md: str, settings: Settings) -> None:
    if not settings.pushplus_token:
        raise RuntimeError("pushplus 配置不完整：未设置 PUSHPLUS_TOKEN。")

    url = "https://www.pushplus.plus/send"
    payload = {
        "token": settings.pushplus_token,
        "title": title,
        "content": content_md,
        "template": "markdown",
    }
    logger.info("Sending via pushplus...")
    resp = requests.post(url, json=payload, timeout=settings.request_timeout)
    resp.raise_for_status()
    res = resp.json()
    if res.get("code") != 200:
        raise RuntimeError(f"PushPlus 推送失败: {res}")


# =============================================================================
# Channel 3: Server酱 (serverchan)
# =============================================================================


def send_serverchan(title: str, content_md: str, settings: Settings) -> None:
    if not settings.serverchan_key:
        raise RuntimeError("serverchan 配置不完整：未设置 SERVERCHAN_KEY。")

    key = settings.serverchan_key
    # Support both Server酱 Turbo (SCT...) and Server酱3 (sctp...)
    if key.startswith("sctp"):
        match = re.match(r"^sctp(\d+)t", key)
        if not match:
            raise RuntimeError("无效的 Server酱3 SendKey 格式。")
        url = f"https://{match.group(1)}.push.ft07.com/send/{key}.send"
    else:
        url = f"https://sctapi.ftqq.com/{key}.send"

    logger.info("Sending via serverchan...")
    resp = requests.post(
        url,
        data={"title": title, "desp": content_md},
        timeout=settings.request_timeout,
    )
    resp.raise_for_status()
    res = resp.json()
    if res.get("code") != 0:
        raise RuntimeError(f"Server酱推送失败: {res}")


# =============================================================================
# Channel 4: 企业微信群机器人 Webhook (wecom_webhook)
# =============================================================================


def send_wecom_webhook(content_md: str, settings: Settings) -> None:
    if not settings.wecom_webhook_url:
        raise RuntimeError("wecom_webhook 配置不完整：未设置 WECOM_WEBHOOK_URL。")

    # Webhook markdown limit is 4096 UTF-8 bytes
    chunks = split_by_utf8_bytes(content_md, max_bytes=3900)
    logger.info("Sending via wecom_webhook (parts=%d)...", len(chunks))

    for idx, chunk in enumerate(chunks, 1):
        payload = {
            "msgtype": "markdown",
            "markdown": {"content": chunk},
        }
        resp = requests.post(
            settings.wecom_webhook_url, json=payload, timeout=settings.request_timeout
        )
        resp.raise_for_status()
        res = resp.json()
        if res.get("errcode") != 0:
            raise RuntimeError(f"企业微信群机器人发送第 {idx}/{len(chunks)} 段失败: {res}")
        if idx < len(chunks):
            time.sleep(0.6)


# =============================================================================
# Channel 0: 企业微信智能机器人长连接 (wecom_aibot) — 免域名、免IP白名单、支持单聊Markdown
# =============================================================================


def _ws_wait_reply(ws: Any, req_id: str, timeout: int) -> Dict[str, Any]:
    """Wait for the response frame matching req_id (ignoring unrelated server events)."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"等待企业微信长连接响应超时 (req_id={req_id})")
        raw = ws.recv(timeout=remaining)
        data = json.loads(raw)
        resp_req_id = (data.get("headers") or {}).get("req_id")
        if resp_req_id == req_id or "errcode" in data:
            return data


def send_wecom_aibot(content_md: str, settings: Settings) -> None:
    if not (settings.wecom_aibot_id and settings.wecom_aibot_secret and settings.wecom_aibot_chatid):
        raise RuntimeError(
            "wecom_aibot 配置不完整：需要同时设置 WECOM_AIBOT_ID、WECOM_AIBOT_SECRET、WECOM_AIBOT_CHATID。"
        )

    chunks = split_by_utf8_bytes(content_md, max_bytes=3900)
    logger.info(
        "Sending via wecom_aibot (chatid=%s, chat_type=%d, parts=%d)...",
        settings.wecom_aibot_chatid,
        settings.wecom_aibot_chat_type,
        len(chunks),
    )

    with ws_connect(
        settings.wecom_aibot_ws_url,
        open_timeout=settings.request_timeout,
        close_timeout=5,
    ) as ws:
        # 1. Authenticate via aibot_subscribe
        sub_req_id = f"sub-{uuid.uuid4().hex[:12]}"
        ws.send(
            json.dumps(
                {
                    "cmd": "aibot_subscribe",
                    "headers": {"req_id": sub_req_id},
                    "body": {
                        "bot_id": settings.wecom_aibot_id,
                        "secret": settings.wecom_aibot_secret,
                    },
                },
                ensure_ascii=False,
            )
        )
        sub_res = _ws_wait_reply(ws, sub_req_id, settings.request_timeout)
        if sub_res.get("errcode") != 0:
            raise RuntimeError(f"企业微信智能机器人长连接鉴权失败: {sub_res}")

        # 2. Proactively send markdown chunks via aibot_send_msg
        for idx, chunk in enumerate(chunks, 1):
            msg_req_id = f"msg-{uuid.uuid4().hex[:12]}"
            body: Dict[str, Any] = {
                "chatid": settings.wecom_aibot_chatid,
                "chat_type": settings.wecom_aibot_chat_type,
                "msgtype": "markdown",
                "markdown": {"content": chunk},
            }
            ws.send(
                json.dumps(
                    {
                        "cmd": "aibot_send_msg",
                        "headers": {"req_id": msg_req_id},
                        "body": body,
                    },
                    ensure_ascii=False,
                )
            )
            msg_res = _ws_wait_reply(ws, msg_req_id, settings.request_timeout)
            if msg_res.get("errcode") != 0:
                if msg_res.get("errcode") == 846607:
                    raise RuntimeError(
                        f"企业微信智能机器人返回 846607（会话未激活或主动推送受限）：{msg_res}\n"
                        "请先在企业微信 App 中找到该智能机器人，主动给它发送任意一条消息（如“你好”）以开启会话，然后再重试。"
                    )
                raise RuntimeError(
                    f"企业微信智能机器人发送第 {idx}/{len(chunks)} 段失败: {msg_res}"
                )
            if idx < len(chunks):
                time.sleep(0.6)


# =============================================================================
# Dispatcher
# =============================================================================


def send_notifications(title: str, content_md: str, settings: Settings) -> List[str]:
    """Dispatch the briefing to all configured channels. Returns list of succeeded channels."""
    channels = settings.notify_channels
    if not channels:
        raise RuntimeError("未配置任何推送通道（请设置 NOTIFY_CHANNEL）。")

    succeeded: List[str] = []
    errors: List[str] = []

    for ch in channels:
        try:
            if ch == "wecom_aibot":
                send_wecom_aibot(content_md, settings)
            elif ch == "wecom_app":
                send_wecom_app(content_md, settings)
            elif ch == "pushplus":
                send_pushplus(title, content_md, settings)
            elif ch == "serverchan":
                send_serverchan(title, content_md, settings)
            elif ch == "wecom_webhook":
                send_wecom_webhook(content_md, settings)
            else:
                raise ValueError(f"未知的推送通道: {ch}")
            succeeded.append(ch)
            logger.info("Notification sent successfully via [%s].", ch)
        except Exception as exc:
            logger.error("Notification failed via [%s]: %s", ch, exc)
            errors.append(f"{ch}: {exc}")

    if not succeeded:
        raise RuntimeError("所有微信推送通道均发送失败：\n  - " + "\n  - ".join(errors))
    if errors:
        logger.warning("部分通道发送失败：%s", "; ".join(errors))
    return succeeded
