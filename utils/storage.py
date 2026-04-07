"""utils.storage — 文件存储管理"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger("StorageManager")


class StorageManager:
    """
    管理财报文件的本地存储路径与写入。

    目录结构:
        <base_dir>/<ticker>/<year>/<report_type>.<ext>
    示例:
        financial_data/AAPL/2024/10-K.htm
        financial_data/600519/2024/annual_report.pdf
    """

    def __init__(self, base_dir: str | Path = "./financial_data"):
        self.base_dir = Path(base_dir)

    def resolve(self, ticker: str, year: int, report_type: str, ext: str) -> Path:
        """计算目标存储路径（不创建目录）"""
        path = self.base_dir / ticker.upper() / str(year) / f"{report_type}.{ext}"
        return path

    def ensure_dir(self, path: Path) -> None:
        """确保父目录存在"""
        path.parent.mkdir(parents=True, exist_ok=True)

    def save(self, path: Path, data: bytes) -> None:
        """将字节数据写入文件"""
        self.ensure_dir(path)
        path.write_bytes(data)
        logger.info(f"Saved {path.relative_to(self.base_dir)} ({len(data):,} bytes)")

    def exists(self, path: Path) -> bool:
        return path.exists()

    def is_empty(self, path: Path, min_bytes: int = 100) -> bool:
        """判断文件是否不存在或过小（损坏）"""
        if not path.exists():
            return True
        return path.stat().st_size < min_bytes
