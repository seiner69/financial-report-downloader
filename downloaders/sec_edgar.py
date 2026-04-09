"""downloaders.sec_edgar — 美股 SEC EDGAR 10-K / 10-Q 下载器"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from core.models import DownloadResult, ProxyConfig

logger = logging.getLogger("SecEdgarDownloader")


class SecEdgarDownloader:
    """
    使用 sec-edgar-downloader 获取美股 10-K 年报和 10-Q 季报。

    存储路径:
        <base_dir>/<ticker>/<year>/10-K.txt
        <base_dir>/<ticker>/<year>/Q1_10-Q.txt
        <base_dir>/<ticker>/<year>/Q2_10-Q.txt
        <base_dir>/<ticker>/<year>/Q3_10-Q.txt
        <base_dir>/<ticker>/<year>/Q4_10-Q.txt
    """

    name = "SecEdgarDownloader"

    # SEC 财年 Q1-Q4 对应月份（SEC 10-Q 按自然季度归档）
    QUARTER_MONTHS = {
        "Q1": ["01", "02", "03"],
        "Q2": ["04", "05", "06"],
        "Q3": ["07", "08", "09"],
        "Q4": ["10", "11", "12"],
    }

    def __init__(
        self,
        http_client,
        storage,
        years: int = 10,
        company_name: str = "Research",
        email_address: str = "research@example.com",
        include_quarterly: bool = True,
    ):
        self.http = http_client
        self.storage = storage
        self.years = years
        self.company_name = company_name
        self.email_address = email_address
        self.include_quarterly = include_quarterly

    def download(
        self,
        ticker: str,
        years: int = 10,
        include_quarterly: Optional[bool] = None,
    ) -> list["DownloadResult"]:
        """
        下载指定 ticker 最近 N 年的所有 10-K（和可选 10-Q）文件。

        参数:
            ticker: 股票代码，例如 "AAPL"
            years: 回溯年份数量（默认 10）
            include_quarterly: 是否同时下载 10-Q 季报（默认继承构造函数值）
        """
        self.http.random_sleep()
        incl_q = (
            include_quarterly
            if include_quarterly is not None
            else self.include_quarterly
        )
        return self._do_download(ticker, years, include_quarterly=incl_q)

    def _do_download(
        self, ticker: str, years: int, include_quarterly: bool = True
    ) -> list["DownloadResult"]:
        results: list["DownloadResult"] = []

        try:
            import sec_edgar_downloader
        except ImportError:
            logger.error(
                "sec-edgar-downloader not installed. "
                "Run: pip install sec-edgar-downloader"
            )
            return results

        logger.info(f"[{self.name}] Starting download for {ticker} (10-K: yes, 10-Q: {include_quarterly})")

        downloader = sec_edgar_downloader.Downloader(
            company_name=self.company_name,
            email_address=self.email_address,
            download_folder=str(self.storage.base_dir / ticker.upper()),
        )

        try:
            # 10-K
            downloader.get("10-K", ticker, limit=years)
            logger.info(f"[{self.name}] 10-K download completed, reorganizing...")
            results.extend(self._reorganize_10k(ticker))

            # 10-Q
            if include_quarterly:
                downloader.get("10-Q", ticker, limit=years)
                logger.info(f"[{self.name}] 10-Q download completed, reorganizing...")
                results.extend(self._reorganize_10q(ticker))

        except Exception as exc:
            logger.error(f"[{self.name}] Download failed for {ticker}: {exc}")

        return results

    def _reorganize_10k(self, ticker: str) -> list["DownloadResult"]:
        """
        将 sec-edgar-downloader 的 10-K 默认输出
            <base>/<ticker>/sec-edgar-filings/<ticker>/10-K/<accession>/full-submission.txt
        重新组织为:
            <base>/<ticker>/<year>/10-K.txt
        """
        results: list["DownloadResult"] = []
        src_dir = (
            self.storage.base_dir
            / ticker.upper()
            / "sec-edgar-filings"
            / ticker.upper()
            / "10-K"
        )

        if not src_dir.exists():
            logger.warning(f"[{self.name}] 10-K source directory not found: {src_dir}")
            return results

        for file_path in src_dir.rglob("full-submission.txt"):
            year = self._extract_year(file_path)
            dest = self.storage.resolve(ticker, year, "10-K", "txt")

            if dest.exists() and dest.stat().st_size > 100:
                logger.debug(f"10-K already exists, skipping: {dest}")
                results.append(self._make_result(ticker, year, "10-K", dest, True))
                continue

            try:
                self.storage.ensure_dir(dest)
                dest.write_bytes(file_path.read_bytes())
                logger.info(f"[{self.name}] Saved 10-K: {dest.relative_to(self.storage.base_dir)}")
                results.append(self._make_result(ticker, year, "10-K", dest, True))
            except Exception as exc:
                logger.warning(f"[{self.name}] Failed to copy 10-K {file_path}: {exc}")
                results.append(
                    self._make_result(ticker, year, "10-K", dest, False, str(exc))
                )

        return results

    def _reorganize_10q(self, ticker: str) -> list["DownloadResult"]:
        """
        将 sec-edgar-downloader 的 10-Q 默认输出重新组织为:
            <base>/<ticker>/<year>/Q1_10-Q.txt
            <base>/<ticker>/<year>/Q2_10-Q.txt
            <base>/<ticker>/<year>/Q3_10-Q.txt
            <base>/<ticker>/<year>/Q4_10-Q.txt

        季度判定：从文件内容首行的 8 位日期串 (YYYYMMDD) 中提取月份，
        映射到 Q1~Q4。
        """
        results: list["DownloadResult"] = []
        src_dir = (
            self.storage.base_dir
            / ticker.upper()
            / "sec-edgar-filings"
            / ticker.upper()
            / "10-Q"
        )

        if not src_dir.exists():
            logger.warning(f"[{self.name}] 10-Q source directory not found: {src_dir}")
            return results

        for file_path in src_dir.rglob("full-submission.txt"):
            year, quarter = self._extract_year_and_quarter(file_path)
            if year is None or quarter is None:
                logger.warning(f"[{self.name}] Cannot determine year/quarter for: {file_path}")
                continue

            dest = self.storage.resolve(ticker, year, f"{quarter}_10-Q", "txt")

            if dest.exists() and dest.stat().st_size > 100:
                logger.debug(f"10-Q {quarter} already exists, skipping: {dest}")
                results.append(
                    self._make_result(ticker, year, f"{quarter}_10-Q", dest, True)
                )
                continue

            try:
                self.storage.ensure_dir(dest)
                dest.write_bytes(file_path.read_bytes())
                logger.info(
                    f"[{self.name}] Saved {quarter}_10-Q: {dest.relative_to(self.storage.base_dir)}"
                )
                results.append(
                    self._make_result(ticker, year, f"{quarter}_10-Q", dest, True)
                )
            except Exception as exc:
                logger.warning(f"[{self.name}] Failed to copy 10-Q {file_path}: {exc}")
                results.append(
                    self._make_result(
                        ticker, year, f"{quarter}_10-Q", dest, False, str(exc)
                    )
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
        return datetime.now().year

    @staticmethod
    def _extract_year_and_quarter(file_path: Path) -> tuple[Optional[int], Optional[str]]:
        """
        从 10-Q 文件中提取年份和季度。

        季度判定策略：
          1. 从文件路径的 accession 中尝试提取（格式不固定，降级到内容）
          2. 从首行 8 位日期 (YYYYMMDD) 中取月份，映射到 Q1~Q4

        返回: (year, "Q1"|"Q2"|"Q3"|"Q4") 或 (None, None)
        """
        year: Optional[int] = None
        month_str: Optional[str] = None

        # 策略1: 路径 accession 降级 — 10-Q 的 accession 不保证包含月份
        # 直接从内容提取
        try:
            first_line = file_path.read_text(errors="ignore").split("\n")[0]
            for token in first_line.split():
                if token.isdigit() and len(token) == 8:
                    year = int(token[:4])
                    month_str = token[4:6]
                    break
        except Exception:
            pass

        if year is None:
            year = datetime.now().year

        if month_str is None:
            return year, None

        # 月份 → 季度
        month = int(month_str)
        quarter: Optional[str] = None
        for q, months in SecEdgarDownloader.QUARTER_MONTHS.items():
            if month_str in months:
                quarter = q
                break

        return year, quarter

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
