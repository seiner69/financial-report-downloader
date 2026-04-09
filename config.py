"""
config.py — 爬取任务配置
=======================
所有涉及爬取目标的输入参数均在此文件中集中管理，
修改此处即可改变爬取范围，无需改动业务代码。

使用方式:
    from config import CFG, print_summary
    print_summary()
    downloader = FinancialReportDownloader(...)
    downloader.download_china_batch(CFG.china_tickers, year=CFG.china_year)
"""

from __future__ import annotations
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# 下载器基础配置
# ---------------------------------------------------------------------------

BASE_DIR: str = "./financial_data"      # 数据存储根目录
TIMEOUT: int = 30                       # HTTP 请求超时（秒）
MAX_RETRIES: int = 3                    # 最大重试次数
MIN_SLEEP: float = 2.0                  # 请求间随机休眠最小值（秒）
MAX_SLEEP: float = 6.0                  # 请求间随机休眠最大值（秒）

# 请求头（可选，建议保持默认以避免被识别为机器人）
HEADERS: dict | None = None

# 代理池（替换为真实代理地址即可启用）
# 格式: ["http://proxy1:8080", "http://proxy2:8080"]
PROXY_POOL: list[str] = []

# SEC EDGAR 下载器身份标识（SEC 要求提供联系方式）
SEC_COMPANY_NAME: str = "Research"
SEC_EMAIL_ADDRESS: str = "research@example.com"


# ---------------------------------------------------------------------------
# 美股爬取任务
# ---------------------------------------------------------------------------

# 是否启用美股下载
US_ENABLED: bool = False

# 美股 ticker 列表（支持多个）
US_TICKERS: list[str] = [
    "AAPL",    # Apple
    # "MSFT",  # Microsoft — 追加只需在列表中添加
    # "GOOG",  # Alphabet
]

# 美股回溯年份数量（从当前年份往前算）
US_YEARS: int = 10

# 是否同时下载 10-Q 季报（默认 True，与 10-K 一起下载）
US_DOWNLOAD_QUARTERLY: bool = True


# ---------------------------------------------------------------------------
# A 股爬取任务
# ---------------------------------------------------------------------------

# 是否启用 A 股下载
CHINA_ENABLED: bool = True

# A 股 ticker 列表（上交所以 "6" 开头，深交所以 "0" 开头）
CHINA_TICKERS: list[str] = [
    "600519",  # 贵州茅台
    # "000858",  # 五粮液 — 追加只需在列表中添加
]

# A 股下载目标年份（None = 最新可用年份）
# 多年度下载示例: YEARS = [2023, 2022, 2021]
CHINA_YEAR: int | None = 2024

# A 股是否同时下载结构化财务数据（资产负债表、利润表、现金流量表 JSON）
# 即使 PDF 下载成功，也会额外下载这三份 JSON，数据更利于 RAG 向量化检索
CHINA_STRUCTURED_JSON: bool = True


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------

def print_summary() -> None:
    """打印当前配置摘要（方便运行前检查）"""
    print("=" * 50)
    print("  爬取任务配置摘要")
    print("=" * 50)

    if US_ENABLED:
        print(f"\n  [美股] 启用")
        print(f"    Tickers : {', '.join(US_TICKERS)}")
        print(f"    回溯年数: {US_YEARS} 年")
        print(f"    下载 10-Q 季报: {'是' if US_DOWNLOAD_QUARTERLY else '否'}")
    else:
        print("\n  [美股] 未启用")

    if CHINA_ENABLED:
        yr = CHINA_YEAR or "最新年份"
        json_note = "是" if CHINA_STRUCTURED_JSON else "否"
        print(f"\n  [A 股] 启用")
        print(f"    Tickers : {', '.join(CHINA_TICKERS)}")
        print(f"    目标年份: {yr}")
        print(f"    下载结构化 JSON: {json_note}")
    else:
        print("\n  [A 股] 未启用")

    print(f"\n  存储路径: {BASE_DIR}")
    print(f"  休眠范围: {MIN_SLEEP}~{MAX_SLEEP}s")
    print(f"  代理池  : {'无' if not PROXY_POOL else str(len(PROXY_POOL)) + ' 个代理'}")
    print("=" * 50)


def iter_china_years():
    """生成 A 股目标年份迭代器（支持单年份或多年份列表）"""
    if CHINA_YEAR is None:
        from datetime import datetime
        yield datetime.now().year - 1
    elif isinstance(CHINA_YEAR, (list, tuple)):
        yield from CHINA_YEAR
    else:
        yield CHINA_YEAR
