"""
demo_usage.py — CLI 入口演示

使用示例:
    # 美股 AAPL 近 10 年 10-K
    python demo_usage.py -t AAPL -m us -y 10

    # A 股 贵州茅台 2023 年报
    python demo_usage.py -t 600519 -m china -yr 2023

    # 批量（文件每行一个 ticker）
    python demo_usage.py -f tickers.txt -m us
"""

import argparse
import logging
import sys
from pathlib import Path

# 确保 huoqu 包可被导入（开发阶段）
sys.path.insert(0, str(Path(__file__).parent))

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
logger = logging.getLogger("demo")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args():
    parser = argparse.ArgumentParser(description="Financial Report Downloader")
    parser.add_argument("-t", "--ticker", help="Single ticker symbol (e.g. AAPL or 600519)")
    parser.add_argument(
        "-m", "--market", choices=["us", "china"], default="us", help="Market type"
    )
    parser.add_argument(
        "-y", "--years", type=int, default=10,
        help="Number of years to look back (US only, default: 10)"
    )
    parser.add_argument(
        "-yr", "--year", type=int,
        help="Specific year for China reports (default: last year)"
    )
    parser.add_argument(
        "-d", "--base-dir", default="./financial_data",
        help="Base download directory (default: ./financial_data)"
    )
    parser.add_argument(
        "-f", "--tickers-file",
        help="File containing tickers (one per line)"
    )
    parser.add_argument(
        "--proxy-pool", nargs="*",
        help="Optional proxy pool (e.g. http://proxy1:8080 http://proxy2:8080)"
    )
    parser.add_argument(
        "--debug", action="store_true", help="Enable debug logging"
    )
    return parser.parse_args()


def load_tickers(path: str) -> list[str]:
    with open(path) as f:
        return [line.strip() for line in f if line.strip()]


def print_results(results: dict[str, list]):
    for ticker, res in results.items():
        ok = [r for r in res if r.success]
        logger.info(f"  {ticker}: {len(ok)}/{len(res)} files — OK")
        for r in res:
            status = "OK" if r.success else f"FAIL ({r.error})"
            logger.info(f"    [{status}] {r.local_path}")


def main():
    args = parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    # 解析 ticker 列表
    if args.tickers_file:
        tickers = load_tickers(args.tickers_file)
    elif args.ticker:
        tickers = [args.ticker]
    else:
        logger.error("Provide --ticker or --tickers-file")
        sys.exit(1)

    # 代理配置（可选）
    proxy_cfg = None
    if args.proxy_pool:
        proxy_cfg = ProxyConfig(proxy_pool=args.proxy_pool)
        logger.info(f"Using proxy pool with {len(args.proxy_pool)} proxies")

    # 初始化下载器
    downloader = FinancialReportDownloader(
        base_dir=args.base_dir,
        min_sleep=2.0,
        max_sleep=6.0,
        proxy_config=proxy_cfg,
    )

    # 执行
    if args.market == "us":
        logger.info(f"=== US Market: downloading 10-K for {tickers} ===")
        results = downloader.download_us_batch(tickers, years=args.years)
    else:
        logger.info(f"=== China Market: downloading annual reports for {tickers} ===")
        results = downloader.download_china_batch(tickers, year=args.year)

    print_results(results)


if __name__ == "__main__":
    main()
