# Financial Report Downloader

金融财报数据采集模块，支持**美股**和**A股**财报的自动下载，适用于 RAG（检索增强生成）系统的原始数据构建。

## 支持的数据源

| 市场 | 数据类型 | 来源 | 格式 |
|------|---------|------|------|
| 美股 | 10-K 年报（近 N 年） | SEC EDGAR | `.txt` |
| A 股 | 年报 PDF | 巨潮资讯（cninfo）| `.pdf` |
| A 股 | 财务报表（资产负债表、利润表、现金流量表） | 巨潮资讯原始 API | `.json` |

## 目录结构

```
huoqu/
├── config.py                         # 所有爬取配置集中管理（ticker、年份、开关）
├── run.py                            # 一键运行入口
├── demo_usage.py                     # CLI 入口
├── financial_report_downloader.py     # 统一调度层
├── core/                             # 数据模型 & 异常定义
│   ├── models.py                     # DownloadResult, ProxyConfig
│   └── exceptions.py                 # DownloadError, RetryExhaustedError
├── utils/                            # 工具层
│   ├── http_client.py                # HTTP 客户端（重试、随机休眠、代理轮换）
│   └── storage.py                    # 文件存储管理
└── downloaders/                      # 下载器实现
    ├── base.py                       # 抽象基类
    ├── sec_edgar.py                  # 美股 10-K 下载器
    └── cninfo.py                     # A 股下载器（PDF + 财务报表 JSON）
```

## 快速开始（一键运行）

所有爬取目标通过 `config.py` 集中配置，修改配置后直接运行：

```bash
python run.py
```

查看配置摘要：

```bash
python -c "from config import print_summary; print_summary()"
```

## 安装

```bash
pip install sec-edgar-downloader akshare tenacity requests
```

## 存储结构

```
financial_data/
├── AAPL/
│   ├── 2024/
│   │   └── 10-K.txt
│   └── 2025/
│       └── 10-K.txt
└── 600519/
    └── 2023/
        ├── annual_report.pdf              # 年报全文（PDF）
        ├── financial_balance_sheet.json   # 资产负债表
        ├── financial_profit_statement.json # 利润表
        └── financial_cash_flow.json       # 现金流量表
```

## config.py 配置项说明

`config.py` 是所有爬取任务的单一配置源，修改后运行 `python run.py` 即可生效：

| 配置项 | 类型 | 说明 | 示例 |
|--------|------|------|------|
| `US_ENABLED` | `bool` | 是否启用美股下载 | `True` |
| `US_TICKERS` | `list[str]` | 美股 ticker 列表 | `["AAPL", "MSFT"]` |
| `US_YEARS` | `int` | 回溯年份数量 | `10` |
| `CHINA_ENABLED` | `bool` | 是否启用 A 股下载 | `True` |
| `CHINA_TICKERS` | `list[str]` | A 股 ticker 列表 | `["600519", "000858"]` |
| `CHINA_YEAR` | `int \| None` | A 股目标年份（`None` = 最新） | `2023` |
| `CHINA_STRUCTURED_JSON` | `bool` | 是否同时下载结构化 JSON（资产负债表、利润表、现金流量表） | `True` |
| `BASE_DIR` | `str` | 数据存储根目录 | `"./financial_data"` |
| `MIN_SLEEP` / `MAX_SLEEP` | `float` | 随机休眠范围（秒） | `2.0` / `6.0` |
| `PROXY_POOL` | `list[str]` | 代理池（留空 = 无代理） | `["http://x:8080"]` |

## A 股数据说明

A 股下载同时获取两类数据：

1. **年报 PDF**：通过巨潮资讯 `static.cninfo.com.cn` CDN 直接下载，无需登录
2. **财务报表 JSON**（可选，默认启用）：资产负债表、利润表、现金流量表，通过 akshare 新浪财经接口获取

`CHINA_STRUCTURED_JSON = True` 时，PDF 和 JSON 会同时下载，互不影响；关闭时仅下载 PDF。

年报通常在次年 4 月发布（例如 2023 年年报在 2024 年 4 月披露），因此查询范围自动覆盖上年 10 月至次年 6 月，确保不漏报。

## 反爬 / 并发控制

| 机制 | 实现 |
|------|------|
| 随机休眠 | `time.sleep(random.uniform(min_sleep, max_sleep))`，每次请求前 |
| 指数退避重试 | tenacity `wait_random_exponential(min=1, max=10)`，最多 3 次 |
| 代理池占位 | `ProxyConfig` 类，`get_proxy()` 替换为真实代理池即可 |
| 速率限制 | sec-edgar-downloader 内置 `pyrate-limiter`（10 req/s） |
| User-Agent | 默认 Chrome UA，可通过 `headers` 参数覆盖 |

## 异常处理

所有网络异常（`URLError`, `TimeoutError`, `HTTPError`）由 tenacity 自动重试。重试耗尽后返回 `success=False` 的 `DownloadResult`，错误信息写入 `error` 字段，程序不中断继续执行后续任务。

A 股 PDF 下载失败时会自动 fallback 到结构化财务数据，不影响任务完成。

## 依赖

```
sec-edgar-downloader  # SEC EDGAR 下载
akshare               # A 股数据（巨潮资讯 + 新浪财经原始 API）
tenacity              # 重试机制
requests              # HTTP 客户端
```
