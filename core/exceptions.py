"""core.exceptions — 自定义异常"""


class DownloadError(Exception):
    """下载过程中发生非重试性错误时抛出"""

    pass


class RetryExhaustedError(DownloadError):
    """所有重试次数耗尽后仍然失败时抛出"""

    pass
