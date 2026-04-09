"""
run.py — 一键运行爬取任务
=========================
读取 config.py 中的所有配置，执行美股和 A 股的下载任务。
直接运行即可：

    python run.py

无需修改任何代码，只修改 config.py 中的参数即可。
"""

import sys
import logging
import time
from pathlib import Path

# 确保 huogu 模块可被导入
sys.path.insert(0, str(Path(__file__).parent))

import config as CFG
from financial_report_downloader import FinancialReportDownloader
from core.models import ProxyConfig

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("run")


# ---------------------------------------------------------------------------
# 初始化下载器
# ---------------------------------------------------------------------------

def build_downloader() -> FinancialReportDownloader:
    """根据配置构建下载器实例"""
    proxy_cfg = ProxyConfig(proxy_pool=CFG.PROXY_POOL) if CFG.PROXY_POOL else None

    return FinancialReportDownloader(
        base_dir=CFG.BASE_DIR,
        timeout=CFG.TIMEOUT,
        max_retries=CFG.MAX_RETRIES,
        min_sleep=CFG.MIN_SLEEP,
        max_sleep=CFG.MAX_SLEEP,
        headers=CFG.HEADERS,
        proxy_config=proxy_cfg,
        sec_company_name=CFG.SEC_COMPANY_NAME,
        sec_email_address=CFG.SEC_EMAIL_ADDRESS,
        include_quarterly=CFG.US_DOWNLOAD_QUARTERLY,
        cninfo_session=None,
        cninfo_structured_json=CFG.CHINA_STRUCTURED_JSON,
    )


# ---------------------------------------------------------------------------
# 任务执行
# ---------------------------------------------------------------------------

def run_us(downloader: FinancialReportDownloader) -> dict:
    """执行美股下载任务（10-K 年报 + 可选 10-Q 季报）"""
    if not CFG.US_ENABLED:
        logger.info("美股下载已禁用（US_ENABLED=False），跳过")
        return {}

    logger.info(
        f"=== 开始美股下载: {CFG.US_TICKERS}，回溯 {CFG.US_YEARS} 年，"
        f"季报={CFG.US_DOWNLOAD_QUARTERLY} ==="
    )
    start = time.time()
    results = downloader.download_us_batch(
        CFG.US_TICKERS,
        years=CFG.US_YEARS,
        include_quarterly=CFG.US_DOWNLOAD_QUARTERLY,
    )
    elapsed = time.time() - start

    total = sum(len(r) for r in results.values())
    ok = sum(r.success for r_list in results.values() for r in r_list)
    logger.info(f"美股完成: {ok}/{total} 文件，耗时 {elapsed:.1f}s")

    for ticker, r_list in results.items():
        for r in r_list:
            status = "OK" if r.success else f"FAIL({r.error})"
            logger.info(f"  [{ticker}] [{status}] {r.local_path}")

    return results


def run_china(downloader: FinancialReportDownloader) -> dict:
    """执行 A 股下载任务"""
    if not CFG.CHINA_ENABLED:
        logger.info("A 股下载已禁用（CHINA_ENABLED=False），跳过")
        return {}

    all_results: dict = {}

    for year in CFG.iter_china_years():
        logger.info(f"=== 开始 A 股下载: {CFG.CHINA_TICKERS}，年份 {year} ===")
        start = time.time()
        results = downloader.download_china_batch(CFG.CHINA_TICKERS, year=year)
        elapsed = time.time() - start

        total = sum(len(r) for r in results.values())
        ok = sum(r.success for r_list in results.values() for r in r_list)
        logger.info(f"A 股完成: {ok}/{total} 文件，耗时 {elapsed:.1f}s")

        for ticker, r_list in results.items():
            for r in r_list:
                status = "OK" if r.success else f"FAIL({r.error})"
                logger.info(f"  [{ticker}] [{status}] {r.local_path}")

        all_results[f"{year}"] = results

        # 年份间额外休眠，防止高频请求
        if len(CFG.CHINA_TICKERS) > 1:
            time.sleep(CFG.MIN_SLEEP * 2)

    return all_results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    CFG.print_summary()

    downloader = build_downloader()

    run_us(downloader)
    print()
    run_china(downloader)

    logger.info("全部任务执行完毕")


if __name__ == "__main__":
    main()
