"""utils.http_client — HTTP 客户端，含重试、代理、随机休眠"""

from __future__ import annotations

import logging
import random
import time
from typing import Optional

from tenacity import (
    retry,
    stop_after_attempt,
    wait_random_exponential,
    retry_if_exception_type,
    before_sleep_log,
)
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core.models import ProxyConfig

logger = logging.getLogger("HttpClient")


class HttpClient:
    """
    封装 HTTP 请求逻辑：
    - 自动重试（指数退避 + 随机抖动）
    - 随机休眠防封禁
    - 代理轮换
    - 可配置超时
    """

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
    }

    def __init__(
        self,
        timeout: int = 30,
        max_retries: int = 3,
        min_sleep: float = 1.0,
        max_sleep: float = 5.0,
        headers: Optional[dict] = None,
        proxy_config: Optional[ProxyConfig] = None,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_sleep = min_sleep
        self.max_sleep = max_sleep
        self.headers = headers or self.DEFAULT_HEADERS
        self.proxy_config = proxy_config or ProxyConfig()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def fetch_bytes(self, url: str) -> bytes:
        """带重试的字节流获取"""
        return self._fetch_with_retry(url)

    def random_sleep(self) -> None:
        """在请求间随机休眠"""
        t = random.uniform(self.min_sleep, self.max_sleep)
        logger.debug(f"Sleeping {t:.2f}s before next request")
        time.sleep(t)

    # ------------------------------------------------------------------
    # Private — retry-wrapped fetch
    # ------------------------------------------------------------------
    @retry(
        retry=retry_if_exception_type((URLError, TimeoutError, HTTPError)),
        stop=stop_after_attempt(3),
        wait=wait_random_exponential(min=1, max=10),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _fetch_with_retry(self, url: str) -> bytes:
        req = self._build_request(url)
        with urlopen(req, timeout=self.timeout) as resp:
            return resp.read()

    # ------------------------------------------------------------------
    # Private — request builder
    # ------------------------------------------------------------------
    def _build_request(self, url: str) -> Request:
        req = Request(url, headers=self.headers)
        proxy = self.proxy_config.get_proxy()
        if proxy:
            req.set_proxy(proxy["http"], "http")
            req.set_proxy(proxy["https"], "https")
        return req
