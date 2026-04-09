# Financial Report Downloader

金融财报数据采集模块，支持**美股**和**A股**财报的自动下载，适用于 RAG（检索增强生成）系统的原始数据构建。

## 支持的数据源

| 市场 | 数据类型 | 来源 | 格式 | 存储路径 |
|------|---------|------|------|---------|
| 美股 | 10-K 年报 | SEC EDGAR | `.txt` | `<ticker>/<year>/10-K.txt` |
| 美股 | 10-Q 季报 | SEC EDGAR | `.txt` | `<ticker>/<year>/Q1_10-Q.txt` ~ `Q4_10-Q.txt` |
| A 股 | 年报 PDF | 巨潮资讯 | `.pdf` | `<ticker>/<year>/annual_report.pdf` |
| A 股 | 财务报表 JSON | 新浪财经 | `.json` | `<ticker>/<year>/financial_{balance_sheet,profit_statement,cash_flow}.json` |

## 项目结构

```
huoqu/
├── config.py                     # 全站配置（ticker、年份、开关）
├── run.py                        # 一键批量调度（读取 config.py）
├── cli.py                        # 独立 CLI 入口（支持单票/批量/参数化）
├── financial_report_downloader.py # 统一调度层
├── core/                        # 核心数据模型 & 异常定义
│   ├── models.py                # DownloadResult, ProxyConfig
│   └── exceptions.py            # DownloadError, RetryExhaustedError
├── downloaders/                  # 各站点下载器实现
│   ├── base.py                  # 抽象基类 BaseDownloader
│   ├── sec_edgar.py             # 美股 10-K / 10-Q（SEC EDGAR）
│   └── cninfo.py                # A 股 PDF + JSON（巨潮资讯）
└── utils/                       # 通用工具
    ├── http_client.py            # HTTP 客户端（重试/随机休眠/代理）
    └── storage.py                # 文件存储管理
```

## 快速开始

### 方式一：一键批量运行（推荐）

修改 `config.py` 中的目标配置，直接运行：

```bash
python run.py
```

### 方式二：CLI 独立命令

```bash
# 美股 10-K + 10-Q
python cli.py -t AAPL -m us -y 10

# 仅 10-K（跳过季报）
python cli.py -t AAPL -m us -y 10 --no-quarterly

# A 股年报
python cli.py -t 600519 -m china -yr 2024

# 批量
python cli.py -f tickers.txt -m us
```

### 方式三：代码调用

```python
from financial_report_downloader import FinancialReportDownloader

downloader = FinancialReportDownloader(base_dir="./financial_data")

# 美股 10-K + 10-Q
results = downloader.download_us_batch(["AAPL", "MSFT"], years=10)

# A 股年报（含财务报表 JSON）
results = downloader.download_china_batch(["600519"], year=2024)
```

## config.py 配置项

| 配置项 | 类型 | 说明 | 默认值 |
|--------|------|------|--------|
| `US_ENABLED` | `bool` | 是否启用美股下载 | `False` |
| `US_TICKERS` | `list[str]` | 美股 ticker 列表 | `["AAPL"]` |
| `US_YEARS` | `int` | 美股回溯年份数量 | `10` |
| `US_DOWNLOAD_QUARTERLY` | `bool` | 是否下载 10-Q 季报 | `True` |
| `CHINA_ENABLED` | `bool` | 是否启用 A 股下载 | `True` |
| `CHINA_TICKERS` | `list[str]` | A 股 ticker 列表 | `["600519"]` |
| `CHINA_YEAR` | `int \| None` | A 股目标年份（`None`=最新） | `2024` |
| `CHINA_STRUCTURED_JSON` | `bool` | 是否下载结构化 JSON | `True` |
| `BASE_DIR` | `str` | 数据存储根目录 | `"./financial_data"` |
| `MIN_SLEEP` / `MAX_SLEEP` | `float` | 随机休眠范围（秒） | `2.0` / `6.0` |
| `PROXY_POOL` | `list[str]` | 代理池（留空=无代理） | `[]` |

## 存储目录结构

```
financial_data/
├── AAPL/
│   ├── 2024/
│   │   ├── 10-K.txt
│   │   ├── Q1_10-Q.txt
│   │   ├── Q2_10-Q.txt
│   │   ├── Q3_10-Q.txt
│   │   └── Q4_10-Q.txt
│   └── 2023/
│       └── ...
└── 600519/
    └── 2024/
        ├── annual_report.pdf
        ├── financial_balance_sheet.json
        ├── financial_profit_statement.json
        └── financial_cash_flow.json
```

## 反爬 / 健壮性机制

| 机制 | 实现 |
|------|------|
| 随机休眠 | `random.uniform(min_sleep, max_sleep)`，每次请求前 |
| 指数退避重试 | tenacity `wait_random_exponential(min=1, max=10)`，最多 3 次 |
| 代理池占位 | `ProxyConfig.get_proxy()`，替换为真实代理池即可 |
| 速率限制 | sec-edgar-downloader 内置 `pyrate-limiter`（10 req/s） |
| User-Agent | 默认 Chrome UA，可通过 `headers` 参数覆盖 |
| A 股 PDF Fallback | 下载失败时自动 fallback 到结构化 JSON |

## 异常处理

所有网络异常（`URLError`, `TimeoutError`, `HTTPError`）由 tenacity 自动重试。重试耗尽后返回 `success=False` 的 `DownloadResult`，错误信息写入 `error` 字段，**程序不中断**，继续执行后续任务。

## 依赖

```bash
pip install sec-edgar-downloader akshare tenacity requests
```

## 未来发展方向

以下为已知但尚未接入的能力方向，记录在此作为技术储备和未来开发参考。

---

### 财报电话会议文字稿（Earnings Call Transcripts）

**目标**：抓取美股公司的财报电话会议完整文字稿（区分 Presentation 和 Q&A 环节），以 Markdown 格式存储，供 RAG 系统使用。

**已尝试的方案（均未成功）**：

| 数据源 | 问题 |
|--------|------|
| **Financial Modeling Prep (FMP)** | API 已全面停用旧版 v3/v4/v5 端点（2025年8月起），新 API 需要付费订阅且端点格式未知。错误：`"Legacy Endpoint: Due to Legacy endpoints being no longer supported"` |
| **Seeking Alpha** | 无公开官方 API，网页数据受版权保护且反爬机制严格（IP 易被封禁），擅自爬取违反 ToS。 |
| **Finchat.io** | 公开 API（`https://api.finchat.io`）主要为其 AI 金融对话平台后端，文档中未发现独立的 earnings transcript 专用端点。 |

**可行替代方向**：

1. **付费数据服务商**（推荐）：
   - **AlphaSense** / **Bloomberg** / **FactSet**：机构级服务，API 完整但价格昂贵
   - **Finchat Enterprise**：需申请企业账号，认证后可访问完整数据
   - **Tiingo**：提供有限免费 tier，美股覆盖，可尝试

2. **上市公司 IR 页面直爬**：
   - 部分公司（如 Apple、Microsoft）在投资者关系页面直接提供 transcript 下载（通常为 PDF 或 HTML）
   - 需按公司逐一对接，通用性差，但零成本

3. **SEC EDGAR 全文**：
   - 部分 8-K 文件（特别是 8-K/A 修订版）包含电话会议相关披露文本
   - 可通过 `sec-edgar-downloader` 的 `8-K` 类型抓取，缺点是内容不如正式 transcript 完整

> **优先级建议**：若预算允许，优先对接 AlphaSense 或 Bloomberg；若成本敏感，从各公司 IR 页面逐一突破是更现实的低成本路径。
