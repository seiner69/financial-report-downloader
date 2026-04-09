"""
downloaders.cninfo — A 股巨潮资讯年报下载器
=============================================
数据来源: akshare.stock_zh_a_disclosure_report_cninfo (巨潮资讯)
PDF 下载 : requests.Session 模拟浏览器请求

注意: 巨潮资讯 (cninfo.com.cn) 的 PDF 附件接口需要有效的 Session Cookie，
在未登录状态下请求会返回 HTTP 404 或 {"resultmsg":"002 ErrorChangeController"}。
如遇下载失败，推荐使用以下替代方案：
  1. Selenium/Playwright 登录后获取 Cookie，再注入到 HTTP Client
  2. 使用东方财富/新浪等无需登录的数据源
  3. 直接从上市公司官网 IR 页面获取 PDF 链接
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import TYPE_CHECKING, Optional

try:
    import requests
except ImportError:
    requests = None  # type: ignore

if TYPE_CHECKING:
    from core.models import DownloadResult

logger = logging.getLogger("CninfoDownloader")


# 巨潮资讯已知可工作的端点（需要登录 Cookie）
# 以下为占位，真实生产环境请通过浏览器自动化获取 Cookie
CNINFO_API_BASE = "http://webapi.cninfo.com.cn"
CNINFO_CDNPDF_BASE = "http://static.cninfo.com.cn"


class CninfoDownloader:
    """
    A 股年报下载器。

    流程:
      1. 通过 akshare 获取年报公告列表（announcementId, 公告标题, 公告链接）
      2. 从公告链接中提取 announcementId
      3. 携带浏览器 Session Cookie 请求 PDF 下载接口
         - 如已通过 inject_into_session() 注入 Cookie：直接下载
         - 如无 Cookie：自动 fallback 到结构化 JSON 数据

    存储路径: <base_dir>/<ticker>/<year>/annual_report.pdf
    """

    name = "CninfoDownloader"

    def __init__(
        self,
        http_client,
        storage,
        session: Optional["requests.Session"] = None,
        structured_json: bool = True,
    ):
        self.http = http_client
        self.storage = storage
        # 支持外部注入已登录的 requests.Session
        self._external_session: Optional["requests.Session"] = session
        # 是否同时下载结构化财务数据（资产负债表、利润表、现金流量表 JSON）
        self._structured_json = structured_json

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------
    def download(
        self,
        ticker: str,
        year: Optional[int] = None,
    ) -> list["DownloadResult"]:
        """
        下载指定 A 股 ticker 的最新年度报告。

        参数:
            ticker: A 股代码，例如 "600519"（贵州茅台）
            year: 指定年份，None 表示取最新可用年份
        """
        self.http.random_sleep()
        return self._do_download(ticker, year)

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------
    def _do_download(
        self,
        ticker: str,
        year: Optional[int] = None,
    ) -> list["DownloadResult"]:
        results: list["DownloadResult"] = []
        year = year or datetime.now().year - 1

        try:
            import akshare as ak
        except ImportError:
            logger.error("akshare not installed. Run: pip install akshare")
            return results

        logger.info(
            f"[{self.name}] Fetching annual report list for {ticker}, year {year}"
        )

        # 调用原始 API，获取含 adjunctUrl 的完整数据
        # 注意: 年报通常在次年 4 月发布，所以查询范围要从上年 10 月到次年 6 月
        start_ts = f"{year}-10-01"
        end_ts = f"{year + 1}-06-30"
        disclosure_df = self._fetch_disclosure_list_raw(ticker, year, start_ts, end_ts)
        if disclosure_df.empty:
            try:
                df = ak.stock_zh_a_disclosure_report_cninfo(
                    symbol=ticker,
                    end_date=f"{year + 1}1231",
                )
            except Exception as exc:
                logger.error(f"[{self.name}] Failed to fetch report list: {exc}")
                return results

            if df is None or df.empty:
                logger.warning(f"[{self.name}] No data returned for {ticker}")
                return results

            # 过滤：仅保留"XXXX年年度报告"（不含摘要、英文版）
            mask = (
                df["公告标题"].str.contains(f"{year}年年度报告", na=False)
                & ~df["公告标题"].str.contains("摘要|英文版", na=False)
            )
            df_annual = df[mask]
        else:
            df_annual = disclosure_df

        if df_annual.empty:
            logger.warning(
                f"[{self.name}] No annual report found for {ticker} in {year}"
            )
            return results

        logger.info(
            f"[{self.name}] Found {len(df_annual)} annual report(s) for {ticker}"
        )

        # 建立 announcementId → adjunctUrl 映射，供 _fetch_pdf 使用
        self._ann_id_to_adjunct_url: dict[str, str] = {}
        for _, row in df_annual.iterrows():
            ann_id_val = str(row.get("announcementId", ""))
            adjunct = str(row.get("adjunctUrl", ""))
            if ann_id_val and adjunct and adjunct != "nan":
                self._ann_id_to_adjunct_url[ann_id_val] = adjunct

        for _, row in df_annual.iterrows():
            # 优先从原始 API 的 announcementId 字段获取，
            # akshare 包装版本则从"公告链接"列提取
            ann_id = str(row.get("announcementId", ""))
            if not ann_id or ann_id == "nan":
                link = str(row.get("公告链接", ""))
                if not link:
                    continue
                ann_id = self._extract_announcement_id(link)
                if not ann_id:
                    logger.warning(
                        f"[{self.name}] Cannot extract announcementId from: {link}"
                    )
                    continue

            dest = self.storage.resolve(ticker, year, "annual_report", "pdf")

            # 1. 处理 PDF
            pdf_ok = False
            if dest.exists() and not self.storage.is_empty(dest):
                logger.info(f"[{self.name}] PDF already exists, skipping: {dest}")
                pdf_ok = True
                results.append(
                    self._make_result(ticker, year, "annual_report", dest, True)
                )
            else:
                pdf_data, error = self._fetch_pdf(ticker, ann_id)
                if pdf_data:
                    self.storage.save(dest, pdf_data)
                    logger.info(f"[{self.name}] PDF saved: {dest.name} ({len(pdf_data):,} bytes)")
                    pdf_ok = True
                    results.append(
                        self._make_result(ticker, year, "annual_report", dest, True)
                    )
                else:
                    logger.warning(f"[{self.name}] PDF download failed: {error}")
                    results.append(
                        self._make_result(
                            ticker, year, "annual_report", dest, False, error
                        )
                    )

            # 2. 处理结构化 JSON（可与 PDF 并行下载，互不影响）
            if self._structured_json:
                structured_results = self._download_structured_data(ticker, year)
                if structured_results:
                    results.extend(structured_results)
                else:
                    logger.warning(
                        f"[{self.name}] No structured JSON data for {ticker}/{year}"
                    )

            self.http.random_sleep()

        return results

    def _fetch_pdf(
        self, ticker: str, ann_id: str
    ) -> tuple[Optional[bytes], Optional[str]]:
        """
        从 _do_download 建立的 announcementId → adjunctUrl 映射中获取 PDF URL，
        用 requests 直接下载。

        流程:
          1. 从 _ann_id_to_adjunct_url 查找 PDF 相对路径
          2. 构造完整 URL: http://static.cninfo.com.cn/{adjunctUrl}
          3. 带浏览器请求头发请求（无需 Cookie，static CDN 无需登录）

        PDF URL 示例:
            http://static.cninfo.com.cn/finalpage/2024-04-03/1219506510.PDF

        返回:
            (pdf_bytes, None)           — 成功
            (None, error_message)       — 失败
        """
        adjunct_url = getattr(self, "_ann_id_to_adjunct_url", {}).get(ann_id)
        if not adjunct_url:
            return (
                None,
                f"announcementId={ann_id} not in disclosure list; "
                "cannot construct PDF URL",
            )

        pdf_url = f"http://static.cninfo.com.cn/{adjunct_url}"
        logger.info(f"[{self.name}] Fetching PDF: {pdf_url}")

        session = self._external_session or self._get_session()

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "application/pdf,application/xhtml+xml,"
            "application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": (
                "http://www.cninfo.com.cn/new/disclosure/detail"
                f"?announcementId={ann_id}&orgId=gssh{ticker.zfill(6)}"
            ),
        }

        try:
            resp = session.get(pdf_url, headers=headers, timeout=30)
        except Exception as exc:
            return None, f"PDF request failed: {exc}"

        if resp.status_code == 200 and b"%PDF" in resp.content[:10]:
            logger.info(
                f"[{self.name}] PDF downloaded: {len(resp.content):,} bytes"
            )
            return resp.content, None

        if resp.status_code == 500:
            return (
                None,
                "cninfo PDF returned HTTP 500 — "
                "PDF requires browser rendering; "
                "falling back to structured data.",
            )

        return (
            None,
            f"cninfo PDF returned HTTP {resp.status_code}; "
            "falling back to structured data.",
        )

    def _fetch_disclosure_list_raw(
        self, ticker: str, year: int,
        start_date: str = None, end_date: str = None,
    ):
        """
        直接调用 cninfo hisAnnouncement/query API，获取含 adjunctUrl 的原始数据。

        akshare.stock_zh_a_disclosure_report_cninfo 包装后不返回 adjunctUrl 字段，
        因此本方法直接调原始接口，返回含 announcementId / orgId / adjunctUrl 的 DataFrame。
        返回空 DataFrame 表示调用失败（不影响主流程，会 fallback 到 akshare 包装接口）。

        参数:
            start_date: 查询起始日期，格式 "YYYY-MM-DD"，默认 "{year}-10-01"
                       （年报在次年 4 月发布，所以从上年 10 月开始查）
            end_date: 查询结束日期，格式 "YYYY-MM-DD"，默认 "{year+1}-06-30"
        """
        try:
            import pandas as pd
            import requests as _req
        except ImportError:
            return pd.DataFrame()

        # 判断交易所: 沪市以 6/5 开头 → szse，深市以 0/3 开头 → szse
        # （沪市和深市均用 szse，区分通过 stock 参数）
        stock_id_map = self._get_stock_id_map()
        stock_key = f"{ticker},{stock_id_map.get(ticker, '')}"

        url = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
        _start = start_date or f"{year}-10-01"
        _end = end_date or f"{year + 1}-06-30"
        se_date = f"{_start}~{_end}"

        all_anns = []
        page_num = 1
        page_size = 30

        while True:
            payload = {
                "pageNum": str(page_num),
                "pageSize": str(page_size),
                "column": "szse",
                "tabName": "fulltext",
                "plate": "",
                "stock": stock_key,
                "searchkey": "",
                "secid": "",
                "category": "",
                "trade": "",
                "seDate": se_date,
                "sortName": "",
                "sortType": "",
                "isHLtitle": "true",
            }
            try:
                resp = _req.post(url, data=payload, timeout=15)
                data = resp.json()
            except Exception:
                break

            anns = data.get("announcements") or []
            if not anns:
                break
            all_anns.extend(anns)

            total = int(data.get("totalAnnouncement", 0))
            if page_num * page_size >= total:
                break
            page_num += 1

        if not all_anns:
            return pd.DataFrame()

        df = pd.DataFrame(all_anns)
        # 过滤年报（akshare isHLtitle=true 会注入 <em> 标签，用 regex 忽略标签干扰）
        import re
        year_str = str(year)
        # 去掉 <em>...</em> 标签后再匹配
        title_clean = df["announcementTitle"].str.replace(r"<[^>]+>", "", regex=True)
        mask = (
            title_clean.str.contains(f"{year_str}年年度报告", na=False)
            & ~title_clean.str.contains("摘要|英文版", na=False)
        )
        df = df[mask]
        return df

    def _get_stock_id_map(self) -> dict:
        """获取 ticker → orgId 的映射（沪市/深市分开）"""
        try:
            import requests as _req
        except ImportError:
            return {}

        cache = getattr(self, "_stock_id_map_cache", None)
        if cache is not None:
            return cache

        self._stock_id_map_cache = {}
        for market, url in [
            ("szse", "http://www.cninfo.com.cn/new/data/szse_stock.json"),
            ("sh", "http://www.cninfo.com.cn/new/data/sh_stock.json"),
        ]:
            try:
                resp = _req.get(url, timeout=10)
                for item in resp.json().get("stockList", []):
                    self._stock_id_map_cache[item["code"]] = item["orgId"]
            except Exception:
                pass
        return self._stock_id_map_cache

    def _download_structured_data(
        self, ticker: str, year: int
    ) -> list["DownloadResult"]:
        """
        Fallback: 通过新浪财经获取指定年份的结构化财务数据（资产负债表、
        利润表、现金流量表），以 JSON 格式保存。

        对于 RAG 系统，结构化数值数据比 PDF 原文更易于检索和向量化。

        返回:
            list[DownloadResult] — 所有成功下载的报表
        """
        import json

        stock_code = f"sh{ticker}" if ticker.startswith(("6", "5")) else f"sz{ticker}"

        tables = [
            ("balance_sheet", "资产负债表"),
            ("profit_statement", "利润表"),
            ("cash_flow", "现金流量表"),
        ]

        downloaded: list["DownloadResult"] = []

        for table_key, table_name in tables:
            try:
                import akshare as ak

                df = ak.stock_financial_report_sina(
                    stock=stock_code, symbol=table_name
                )
            except Exception as exc:
                logger.warning(f"[{self.name}] Failed to fetch {table_name}: {exc}")
                continue

            if df is None or df.empty:
                continue

            # 过滤目标年份
            if "报告日" in df.columns:
                df = df[df["报告日"].astype(str).str.startswith(str(year))]

            if df.empty:
                continue

            dest = self.storage.resolve(ticker, year, f"financial_{table_key}", "json")
            try:
                records = df.to_dict(orient="records")
                # 递归将 NaN / NaT / None 替换为 None（合法 JSON null）
                records = self._clean_nan(records)
                self.storage.save(
                    dest,
                    json.dumps(records, ensure_ascii=False, indent=2).encode("utf-8"),
                )
                logger.info(
                    f"[{self.name}] Saved structured {table_name} → {dest.name}"
                )
                downloaded.append(
                    self._make_result(
                        ticker, year, f"financial_{table_key}", dest, True
                    )
                )
            except Exception as exc:
                logger.warning(f"[{self.name}] Failed to save {table_name}: {exc}")

        return downloaded

    def _get_session(self) -> "requests.Session":
        """
        获取已登录的 requests.Session。

        优先级:
          1. 外部注入的已登录 Session（通过 Selenium cookie 获得）
          2. 内部新建的匿名 Session（无法下载 PDF，仅用于列表查询）
        """
        if self._external_session is not None:
            return self._external_session
        if not hasattr(self, "_session") or self._session is None:
            self._session = requests.Session()
            self._session.headers.update(self.http.headers)
        return self._session

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _clean_nan(obj):
        """
        递归将 dict/list 中的 float('nan') / NaT 替换为 None，
        确保 json.dumps 输出标准 JSON（null 而非 NaN）。
        同时将所有 pandas 序列化产生的特殊浮点值（inf/-inf）也替换为 None。
        """
        import math

        if isinstance(obj, dict):
            return {k: CninfoDownloader._clean_nan(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [CninfoDownloader._clean_nan(v) for v in obj]
        elif isinstance(obj, float):
            if math.isnan(obj) or math.isinf(obj):
                return None
            return obj
        elif obj is None or isinstance(obj, (str, int, bool)):
            return obj
        else:
            return obj

    @staticmethod
    def _extract_announcement_id(link: str) -> Optional[str]:
        """从 cninfo 公告链接中提取 announcementId"""
        for seg in link.split("&"):
            if "announcementId=" in seg:
                return seg.split("=")[1]
        return None

    def _make_result(
        self, ticker, year, report_type, path, success, error=None
    ):
        from core.models import DownloadResult

        return DownloadResult(
            ticker=ticker,
            year=year,
            report_type=report_type,
            local_path=path,
            success=success,
            error=error,
        )
