"""core — 数据模型、配置与异常定义"""

from core.models import DownloadResult, ProxyConfig
from core.exceptions import DownloadError, RetryExhaustedError

__all__ = [
    "DownloadResult",
    "ProxyConfig",
    "DownloadError",
    "RetryExhaustedError",
]
