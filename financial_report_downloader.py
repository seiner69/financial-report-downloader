"""
FinancialReportDownloader
=========================
统一调度层：对外暴露简洁 API，内部委托给各专用下载器。

目录结构:
    <base_dir>/<ticker>/<year>/<report_type>.<ext>

示例:
    financial_data/AAPL/2024/10-K.txt
    financial_data/600519/2024/annual_report.pdf
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from core.models import DownloadResult, ProxyConfig
from utils.http_client import HttpClient
from utils.storage import StorageManager
from downloaders.sec_edgar import SecEdgarDownloader
from downloaders.cninfo import CninfoDownloader

logger = logging.getLogger("FinancialReportDownloader")


class FinancialReportDownloader:
    """
    金融财报统一下载接口。

    支持:
      - 美股 10-K 年报（SEC EDGAR）
      - 美股 10-Q 季报（SEC EDGAR）
      - A 股年度报告（巨潮资讯 cninfo）
      - A 股季度报告（巨潮资讯 cninfo）

    使用示例:
        downloader = FinancialReportDownloader(base_dir="./financial_data")

        # 美股 10-K + 10-Q
        results = downloader.download_us("AAPL", years=10)

        # A 股年报
        results = downloader.download_china("600519", year=2023)
    """

    def __init__(
        self,
        base_dir: str | Path = "./financial_data",
        timeout: int = 30,
        max_retries: int = 3,
        min_sleep: float = 1.0,
        max_sleep: float = 5.0,
        headers: Optional[dict] = None,
        proxy_config: Optional[ProxyConfig] = None,
        sec_company_name: str = "Research",
        sec_email_address: str = "research@example.com",
        include_quarterly: bool = True,
        cninfo_session=None,
        cninfo_structured_json: bool = True,
    ):
        self.storage = StorageManager(base_dir=base_dir)
        self.http = HttpClient(
            timeout=timeout,
            max_retries=max_retries,
            min_sleep=min_sleep,
            max_sleep=max_sleep,
            headers=headers,
            proxy_config=proxy_config,
        )

        self._sec = SecEdgarDownloader(
            http_client=self.http,
            storage=self.storage,
            company_name=sec_company_name,
            email_address=sec_email_address,
            include_quarterly=include_quarterly,
        )
        self._cninfo = CninfoDownloader(
            http_client=self.http,
            storage=self.storage,
            session=cninfo_session,
            structured_json=cninfo_structured_json,
        )

    # ------------------------------------------------------------------
    # Public API — 美股
    # ------------------------------------------------------------------
    def download_us(
        self,
        ticker: str,
        years: int = 10,
        include_quarterly: Optional[bool] = None,
    ) -> list[DownloadResult]:
        """
        下载美股 10-K 年报（和可选 10-Q 季报）。

        参数:
            ticker: 股票代码，例如 "AAPL"
            years: 回溯年份数量（默认 10）
            include_quarterly: 是否同时下载 10-Q（默认继承构造函数值）
        """
        return self._sec.download(ticker=ticker, years=years, include_quarterly=include_quarterly)

    def download_us_batch(
        self,
        tickers: list[str],
        years: int = 10,
        include_quarterly: Optional[bool] = None,
    ) -> dict[str, list[DownloadResult]]:
        """批量下载多个美股 ticker 的 10-K + 10-Q"""
        all_results: dict[str, list[DownloadResult]] = {}
        for ticker in tickers:
            all_results[ticker] = self.download_us(ticker, years, include_quarterly)
            self.http.random_sleep()
        return all_results

    # ------------------------------------------------------------------
    # Public API — A 股
    # ------------------------------------------------------------------
    def download_china(
        self,
        ticker: str,
        year: Optional[int] = None,
    ) -> list[DownloadResult]:
        """
        下载 A 股年度报告（PDF）和财务报表（JSON）。

        参数:
            ticker: A 股代码，例如 "600519"
            year: 指定年份，None 表示最新年份
        """
        return self._cninfo.download(ticker=ticker, year=year)

    def download_china_batch(
        self,
        tickers: list[str],
        year: Optional[int] = None,
    ) -> dict[str, list[DownloadResult]]:
        """批量下载多个 A 股年报"""
        all_results: dict[str, list[DownloadResult]] = {}
        for ticker in tickers:
            all_results[ticker] = self.download_china(ticker, year)
            self.http.random_sleep()
        return all_results

    # ------------------------------------------------------------------
    # Direct download (bypass specialized downloaders)
    # ------------------------------------------------------------------
    def download_file(
        self,
        url: str,
        ticker: str,
        year: int,
        report_type: str,
        ext: str = "pdf",
    ) -> DownloadResult:
        """
        通用下载方法：从任意 URL 下载文件到标准目录结构。

        参数:
            url: 文件 URL
            ticker: 股票代码
            year: 报告年份
            report_type: 报告类型（10-K, annual_report 等）
            ext: 文件扩展名
        """
        path = self.storage.resolve(ticker, year, report_type, ext)

        if path.exists() and not self.storage.is_empty(path):
            logger.info(f"Already exists, skipping: {path}")
            return DownloadResult(ticker, year, report_type, path, True)

        try:
            data = self.http.fetch_bytes(url)
            self.storage.save(path, data)
            return DownloadResult(ticker, year, report_type, path, True)
        except Exception as exc:
            logger.error(f"Failed to download {url}: {exc}")
            return DownloadResult(ticker, year, report_type, path, False, str(exc))
