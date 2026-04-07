"""downloaders.base — 下载器抽象基类"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from core.models import DownloadResult, ProxyConfig
    from utils.http_client import HttpClient
    from utils.storage import StorageManager

logger = logging.getLogger("BaseDownloader")


class BaseDownloader(ABC):
    """
    所有下载器的抽象基类，定义统一接口。

    子类必须实现:
        - _do_download(): 执行实际下载逻辑
        - name: 标识下载器名称
    """

    name: str = "BaseDownloader"

    def __init__(
        self,
        http_client: HttpClient,
        storage: StorageManager,
    ):
        self.http = http_client
        self.storage = storage

    @abstractmethod
    def _do_download(self, **kwargs) -> list["DownloadResult"]:
        """子类实现具体的下载逻辑，返回 DownloadResult 列表"""
        raise NotImplementedError

    def download(self, **kwargs) -> list["DownloadResult"]:
        """
        统一入口：下载前随机休眠 → 调用子类逻辑 → 返回结果
        """
        self.http.random_sleep()
        return self._do_download(**kwargs)

    def _make_result(
        self,
        ticker: str,
        year: int,
        report_type: str,
        path: "Path",
        success: bool,
        error: Optional[str] = None,
    ) -> "DownloadResult":
        """构造 DownloadResult 的快捷方法"""
        from core.models import DownloadResult

        return DownloadResult(
            ticker=ticker,
            year=year,
            report_type=report_type,
            local_path=path,
            success=success,
            error=error,
        )
