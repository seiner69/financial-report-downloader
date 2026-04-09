"""downloaders — 各类财报下载器"""

from downloaders.base import BaseDownloader
from downloaders.sec_edgar import SecEdgarDownloader
from downloaders.cninfo import CninfoDownloader

__all__ = [
    "BaseDownloader",
    "SecEdgarDownloader",
    "CninfoDownloader",
]
