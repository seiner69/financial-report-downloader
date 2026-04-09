"""
cli.py — Financial Report Downloader CLI
=========================================
独立命令行入口，支持美股/A股单票或批量下载。

使用示例:
    # 美股 AAPL 近 10 年 10-K + 10-Q
    python cli.py -t AAPL -m us -y 10

    # A 股 贵州茅台 2023 年报
    python cli.py -t 600519 -m china -yr 2023

    # 批量（文件每行一个 ticker）
    python cli.py -f tickers.txt -m us
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from financial_report_downloader import FinancialReportDownloader
from core.models import ProxyConfig
import config as CFG

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("cli")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Financial Report Downloader CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python cli.py -t AAPL -m us -y 10           # 美股 10-K + 10-Q
  python cli.py -t AAPL -m us --no-quarterly  # 仅 10-K
  python cli.py -t 600519 -m china -yr 2023   # A 股年报
  python cli.py -f us_tickers.txt -m us        # 批量
        """,
    )
    parser.add_argument("-t", "--ticker", help="Single ticker symbol (e.g. AAPL or 600519)")
    parser.add_argument("-m", "--market", choices=["us", "china"], default="us",
                        help="Market type (default: us)")
    parser.add_argument("-y", "--years", type=int, default=10,
                        help="Number of years to look back (US only, default: 10)")
    parser.add_argument("-yr", "--year", type=int,
                        help="Specific year for China reports (default: last year)")
    parser.add_argument("-d", "--base-dir", default=CFG.BASE_DIR,
                        help=f"Base download directory (default: {CFG.BASE_DIR})")
    parser.add_argument("-f", "--tickers-file",
                        help="File containing tickers (one per line)")
    parser.add_argument("--proxy-pool", nargs="*",
                        help="Optional proxy pool (e.g. http://proxy1:8080)")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--no-quarterly", dest="quarterly", action="store_false",
                        help="Disable 10-Q quarterly download (US only)")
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

    # Ticker 列表
    if args.tickers_file:
        tickers = load_tickers(args.tickers_file)
    elif args.ticker:
        tickers = [args.ticker]
    else:
        logger.error("Provide --ticker or --tickers-file")
        sys.exit(1)

    # 代理配置
    proxy_cfg = None
    if args.proxy_pool:
        proxy_cfg = ProxyConfig(proxy_pool=args.proxy_pool)
        logger.info(f"Using proxy pool: {len(args.proxy_pool)} proxies")

    # 初始化下载器
    downloader = FinancialReportDownloader(
        base_dir=args.base_dir,
        timeout=CFG.TIMEOUT,
        max_retries=CFG.MAX_RETRIES,
        min_sleep=CFG.MIN_SLEEP,
        max_sleep=CFG.MAX_SLEEP,
        proxy_config=proxy_cfg,
        include_quarterly=args.quarterly,
    )

    # 执行
    if args.market == "us":
        logger.info(f"=== US Market: {tickers}, years={args.years}, quarterly={args.quarterly} ===")
        results = downloader.download_us_batch(tickers, years=args.years, include_quarterly=args.quarterly)
    else:
        logger.info(f"=== China Market: {tickers}, year={args.year}")
        results = downloader.download_china_batch(tickers, year=args.year)

    print_results(results)


if __name__ == "__main__":
    main()
