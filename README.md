# 🌍 自动化全球每日早报系统（零成本 GitHub Actions + 微信推送版）

每天早上 **北京时间 06:50–07:00** 自动运行，并发抓取过去 24 小时全球 5 大领域情报，由大模型去重、归类、翻译与因果分析，准时推送到你的个人微信——**0 服务器费用、0 本地开机成本，且支持完全免费的大模型额度**。

---

## ✨ 核心特性

- **5 大情报板块并发抓取**（单源超时/失败自动容错，绝不中断整体流程）：
  1. **🔴 政治 / 战争 / 全球突发**：BBC World、Al Jazeera、The Guardian、NPR、UN News、NYT World、Google News 中文国际。
  2. **🌋 地震 / 自然灾害**：USGS 实时 GeoJSON（过去 24h `M4.5+` 地震，含震级/深度/海啸预警并自动转北京时间）+ GDACS 全球灾害预警。
  3. **🤖 科技与 AI**：Hacker News 高热度讨论、arXiv (`cs.AI` / `cs.CL`) 最新论文、TechCrunch AI、The Verge、MIT Tech Review、Ars Technica。
  4. **🧬 医学与生命科学**：Nature、ScienceDaily、WHO、STAT News、The Lancet、NEJM。
  5. **📈 金融与全球股市**：`yfinance` 实时拉取 11 项核心行情（标普 500、纳指、道指、恒生、上证、深证、黄金、WTI 原油、美元/人民币、比特币、10 年期美债收益率）+ CNBC / MarketWatch / Yahoo Finance / BBC Business 财经快讯。
- **真正 0 元免费大模型支持**：
  - **免费方案 1（零注册推荐）**：**GitHub Models** —— 直接在 GitHub Actions 中使用仓库自带的 `GITHUB_TOKEN`（已配置 `permissions: models: read`），**不申请任何外部 API Key 就能免费跑**！
  - **免费方案 2（效果最佳）**：**Google Gemini API 免费层**（Google AI Studio 免费拿 Key，无需绑卡，使用最新官方 `google-genai` SDK）。
  - **免费方案 3**：OpenAI 兼容接口（支持硅基流动免费模型、Groq 免费层、DeepSeek、通义千问、Kimi 等）。
- **合规微信推送（严禁非官方协议，绝不封号）**：
  - 支持 **企业微信自建应用 + 个人微信「微信插件」**（内置 UTF-8 字节级自动分段与纯文本优化）、**PushPlus**、**Server酱**、**企业微信群机器人 Webhook**，环境变量一键切换或同时多通道推送。

---

## 🆓 一、零成本方案对比（大模型 & 微信推送）

### 1. 大模型免费方案怎么选？

| 方案 | 费用 | 所需配置（GitHub Secrets） | 特点 |
|---|---|---|---|
| **GitHub Models（默认开箱即用）** | **免费** | **无需配任何 Key**（自动用内置 `GITHUB_TOKEN`） | 零注册、最省心，默认模型 `openai/gpt-4.1-mini` |
| **Google Gemini（AI Studio）** | **免费层** | `GEMINI_API_KEY` | 中文总结与长文归纳极强，免费额度每天跑 1 次绰绰有余 |
| **硅基流动 / Groq / DeepSeek** | 免费模型 / 几分钱 | `OPENAI_API_KEY` + `OPENAI_BASE_URL` + `OPENAI_MODEL` | 国内直连友好，自由切换任意模型 |

> 💡 只要你什么大模型 Secret 都不配，GitHub Actions 运行时会自动通过 `LLM_PROVIDER=auto` 回落到 **GitHub Models 免费通道**！

### 2. 微信推送通道怎么选？

| 通道 (`NOTIFY_CHANNEL`) | 个人/企微直达 | GitHub Actions 适配度 | 说明 |
|---|---|---|---|
| **`wecom_aibot`（企业微信智能机器人·长连接，默认推荐）** | ✅ 企业微信单聊（免建群） | ⭐⭐⭐⭐⭐ 免域名/免 IP 白名单 | 只需在企微后台建「智能机器人 → API 模式 → 长连接」拿 `Bot ID` + `Secret`，首次主动给机器人发一条消息激活会话即可，原生支持 Markdown |
| **`wecom_webhook`（企业微信群机器人）** | 企微内部群 | ⭐⭐⭐⭐⭐ 免域名/免 IP 白名单 | 建内部群拿 Webhook 即可用，无 IP 白名单限制，支持 Markdown |
| **`pushplus`（PushPlus）** | ✅ 个人微信服务号 | ⭐⭐⭐⭐⭐ 免白名单 | 微信扫码拿 Token，支持 Markdown |
| **`serverchan`（Server酱）** | ✅ 个人微信服务号 | ⭐⭐⭐⭐⭐ 免白名单 | 微信扫码取 SendKey 即可 |
| **`wecom_app`（企业微信自建应用）** | ✅ 个人微信插件 | ⚠️ 需备案域名与固定可信 IP | 适合有固定公网 IP 反代的用户 |

---

## 🚀 二、保姆级部署指南（10 分钟上线）

### 第 1 步：本地测试验证

```bash
# 1. 安装依赖（Python 3.11+）
pip install -r requirements.txt

# 2. 仅测试 5 大板块多源并发抓取（不需要任何 API Key）
python -m src.main --fetch-only

# 3. 无 API Key 预览本地规则版早报排版
python -m src.main --dry-run --fallback-raw

# 4. 配置 .env 后测试大模型完整生成（不发微信）
copy .env.example .env   # Windows（macOS/Linux 用 cp）
# 编辑 .env 填入你的配置
python -m src.main --dry-run

# 5. 测试微信推送通道是否打通
python -m src.main --test-notify
```

---

### 第 2 步：配置微信推送通道（任选其一）

#### 通道 A：企业微信自建应用 + 个人微信「微信插件」

1. 打开 [企业微信官网](https://work.weixin.qq.com/) 注册一个免费企业（个人即可注册，无需营业执照认证）。
2. 登录管理后台：
   - **获取 `WECOM_CORP_ID`**：进入「我的企业」→ 底部复制 **企业 ID**。
   - **创建应用并获取 `WECOM_AGENT_ID` 和 `WECOM_SECRET`**：进入「应用管理」→「自建」→「创建应用」（例如命名“全球早报”）→ 记下 **AgentId** 和 **Secret**。
   - **开启个人微信接收（关键！）**：进入「我的企业」→「微信插件」→ 用你的**个人微信**扫描二维码关注，即可在个人微信聊天列表直接收消息（无需下载企业微信 App）。
3. **关于 `WECOM_MSG_TYPE`**：
   - 本项目默认 `WECOM_MSG_TYPE=text`，会自动把 Markdown 转成清爽的手机纯文本并按 UTF-8 字节安全分段，避免个人微信插件出现“暂不支持查看此消息类型”。
4. **关于 GitHub Actions 动态 IP（错误码 `60020`）的 2 种解法**：
   - **解法 1（最省事，强烈推荐）**：直接在 GitHub Secrets 中把 `NOTIFY_CHANNEL` 设为 `pushplus` 并填入 `PUSHPLUS_TOKEN`（完全免费、直达个人微信、免 IP 白名单、支持 Markdown）。
   - **解法 2（坚持用 `wecom_app`）**：若你有带固定公网 IP 的中转反代（把 `qyapi.weixin.qq.com` 转发出去），把该出口 IP 加进企业微信后台「应用 → 企业可信 IP」，并在 GitHub Secrets 中设置 `WECOM_API_BASE_URL=https://你的反代域名` 即可。

#### 通道 B：PushPlus（GitHub Actions 最省心搭档，1 分钟搞定）

1. 打开 [PushPlus 官网](https://www.pushplus.plus/)，用个人微信扫码登录并关注公众号。
2. 在「发送消息 → 一对一消息」页面复制你的 **Token**。
3. 在 GitHub Secrets 中设置：
   - `NOTIFY_CHANNEL` = `pushplus`
   - `PUSHPLUS_TOKEN` = `你复制的 Token`

---

### 第 3 步：推送到 GitHub 私有仓库

```bash
git init
git add .
git commit -m "feat: automated global morning briefing"
git branch -M main
# 先在 GitHub 创建一个 Private 私有仓库（如 daily-morning-briefing），然后关联：
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

---

### 第 4 步：在 GitHub 仓库配置 Secrets

打开你的 GitHub 仓库页面 → **Settings** → **Secrets and variables** → **Actions** → 点击 **New repository secret**：

1. **推送通道 Secrets**（默认推荐 `wecom_aibot`）：
   - **企业微信智能机器人长连接（推荐，免域名/免 IP 白名单）**：
     - `NOTIFY_CHANNEL`：`wecom_aibot`
     - `WECOM_AIBOT_ID`：智能机器人 `Bot ID`
     - `WECOM_AIBOT_SECRET`：智能机器人 `Secret`
     - `WECOM_AIBOT_CHATID`：你的企业微信通讯录账号（`userid`）
   - **或企业微信群机器人**：`NOTIFY_CHANNEL=wecom_webhook` + `WECOM_WEBHOOK_URL`
   - **或 PushPlus**：`NOTIFY_CHANNEL=pushplus` + `PUSHPLUS_TOKEN`
2. **大模型 Secrets（可选！）**：
   - **想零注册免费用 GitHub Models**：**什么都不用填！** 工作流会自动使用内置的 `GITHUB_TOKEN` + `openai/gpt-4.1-mini`。
   - **想用 Google Gemini 免费层**：去 [Google AI Studio](https://aistudio.google.com/apikey) 免费生成一个 Key，新增 Secret `GEMINI_API_KEY`（可选 `GEMINI_MODEL` 填 `gemini-4-hydrogen` 或 `gemini-3.5-flash-lite`）。
   - **想用硅基流动 / DeepSeek / 通义千问等**：新增 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL`。

---

### 第 5 步：手动触发首次测试

1. 打开 GitHub 仓库顶部菜单 **Actions** → 左侧点击 **Daily Global Morning Briefing**。
2. 点击右侧 **Run workflow** 按钮：
   - 可先勾选 `test_notify` 跑一次，10 秒内检查个人微信是否收到测试消息。
   - 再直接点击 **Run workflow**（不勾选），约 1 分钟后即可在个人微信收到第一份完整《全球每日早报》！
3. 之后每天 **北京时间 06:50** 系统会自动唤醒运行，并在 **06:50–07:05** 把早报送到你的微信。

---

## 📁 项目结构

```text
.
├── .github/
│   └── workflows/
│       └── daily_briefing.yml   # GitHub Actions 定时任务（每日 06:50 BJT）+ 手动触发
├── src/
│   ├── __init__.py
│   ├── config.py                # 5 大板块信源、11 项行情代码、环境变量配置
│   ├── fetchers.py              # 多源并发抓取、时间窗口过滤与去重清洗
│   ├── analyzer.py              # 大模型调用（GitHub Models / Gemini / OpenAI 兼容）+ 兜底模式
│   ├── notifier.py              # 合规微信推送（企微自建应用 / PushPlus / Server酱 / 群机器人）
│   └── main.py                  # CLI 主入口（--fetch-only / --dry-run / --test-notify）
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## 🔧 自定义调整

- **修改推送时间**：编辑 `.github/workflows/daily_briefing.yml` 中的 `cron: '50 22 * * *'`（注意 GitHub Actions 使用 **UTC 时间**，北京时间 = UTC + 8 小时）。
- **增删新闻源或行情标的**：直接编辑 `src/config.py` 中的 `RSS_SOURCES` 和 `MARKET_TICKERS`。
- **调整早报风格与字数**：编辑 `src/analyzer.py` 中的 `SYSTEM_PROMPT`。
