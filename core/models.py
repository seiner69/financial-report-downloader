"""core.models — 数据模型"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class DownloadResult:
    """单次下载操作的返回结果"""

    ticker: str
    year: int
    report_type: str
    local_path: Path
    success: bool
    error: Optional[str] = None


@dataclass
class ProxyConfig:
    """代理池配置。替换 get_proxy() 为真实实现即可接入生产代理池。"""

    proxy_pool: list[str] = field(default_factory=list)

    def get_proxy(self) -> Optional[dict]:
        """随机返回一个代理dict，无代理可用时返回 None。"""
        if not self.proxy_pool:
            return None
        proxy = random.choice(self.proxy_pool)
        return {"http": proxy, "https": proxy}
