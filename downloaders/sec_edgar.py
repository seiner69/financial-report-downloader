"""downloaders.sec_edgar — 美股 SEC EDGAR 10-K 下载器"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from core.models import DownloadResult, ProxyConfig

logger = logging.getLogger("SecEdgarDownloader")


class SecEdgarDownloader:
    """
    使用 sec-edgar-downloader 获取美股 10-K 年报。

    存储路径: <base_dir>/<ticker>/<year>/10-K.htm
    """

    name = "SecEdgarDownloader"

    def __init__(
        self,
        http_client,
        storage,
        years: int = 10,
        company_name: str = "Research",
        email_address: str = "research@example.com",
    ):
        self.http = http_client
        self.storage = storage
        self.years = years
        self.company_name = company_name
        self.email_address = email_address

    def download(self, ticker: str, years: int = 10) -> list["DownloadResult"]:
        """
        下载指定 ticker 最近 N 年的所有 10-K 文件。

        参数:
            ticker: 股票代码，例如 "AAPL"
            years: 回溯年份数量（默认 10）
        """
        self.http.random_sleep()
        return self._do_download(ticker, years)

    def _do_download(self, ticker: str, years: int) -> list["DownloadResult"]:
        results: list["DownloadResult"] = []

        try:
            import sec_edgar_downloader
        except ImportError:
            logger.error(
                "sec-edgar-downloader not installed. "
                "Run: pip install sec-edgar-downloader"
            )
            return results

        logger.info(f"[{self.name}] Starting 10-K download for {ticker}")

        downloader = sec_edgar_downloader.Downloader(
            company_name=self.company_name,
            email_address=self.email_address,
            download_folder=str(self.storage.base_dir / ticker.upper()),
        )

        try:
            downloader.get("10-K", ticker, limit=years)
            logger.info(f"[{self.name}] Download completed, reorganizing files...")
            results = self._reorganize(ticker)
        except Exception as exc:
            logger.error(f"[{self.name}] Download failed for {ticker}: {exc}")

        return results

    def _reorganize(self, ticker: str) -> list["DownloadResult"]:
        """
        将 sec-edgar-downloader 的默认输出
            <base>/<ticker>/sec-edgar-filings/<ticker>/10-K/<accession>/full-submission.txt
        重新组织为:
            <base>/<ticker>/<year>/10-K.txt
        """
        results: list["DownloadResult"] = []
        src_dir = self.storage.base_dir / ticker.upper() / "sec-edgar-filings" / ticker.upper() / "10-K"

        if not src_dir.exists():
            logger.warning(f"[{self.name}] Source directory not found: {src_dir}")
            return results

        for file_path in src_dir.rglob("full-submission.txt"):
            year = self._extract_year(file_path)
            dest = self.storage.resolve(ticker, year, "10-K", "txt")

            if dest.exists() and dest.stat().st_size > 100:
                logger.debug(f"Already exists, skipping: {dest}")
                results.append(self._make_result(ticker, year, "10-K", dest, True))
                continue

            try:
                self.storage.ensure_dir(dest)
                dest.write_bytes(file_path.read_bytes())
                logger.info(f"[{self.name}] Saved {dest.relative_to(self.storage.base_dir)}")
                results.append(self._make_result(ticker, year, "10-K", dest, True))
            except Exception as exc:
                logger.warning(f"[{self.name}] Failed to copy {file_path}: {exc}")
                results.append(
                    self._make_result(ticker, year, "10-K", dest, False, str(exc))
                )

        return results

    @staticmethod
    def _extract_year(file_path: Path) -> int:
        """从文件路径或内容中提取年份。路径格式: .../<accession>/full-submission.txt"""
        # accession 格式: 0000320193-24-000123 → 年份在第二段 (24 = 2024)
        try:
            parts = file_path.parent.name.split("-")
            if len(parts) >= 2:
                yy = int(parts[1])
                # 处理两位年份: 24 → 2024, 93 → 1993
                year = 2000 + yy if yy < 100 else yy
                return year
        except Exception:
            pass
        # fallback: 从文件内容首行解析
        try:
            first_line = file_path.read_text(errors="ignore").split("\n")[0]
            # 格式: <SEC-DOCUMENT>0000320193-24-000123.txt : 20241101
            for token in first_line.split():
                if token.isdigit() and len(token) == 8:
                    return int(token[:4])
        except Exception:
            pass
        from datetime import datetime
        return datetime.now().year

    def _make_result(self, ticker, year, report_type, path, success, error=None):
        from core.models import DownloadResult

        return DownloadResult(
            ticker=ticker,
            year=year,
            report_type=report_type,
            local_path=path,
            success=success,
            error=error,
        )
