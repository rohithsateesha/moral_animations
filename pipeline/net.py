"""Network helpers: retry on network errors and HTTP 429/5xx only, and file download."""
import urllib.request

from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

import config


def is_retryable(error: BaseException) -> bool:
    """True for connection problems, timeouts, and HTTP 429 or 5xx. Never for bad input."""
    if isinstance(error, (ConnectionError, TimeoutError)):
        return True
    status_code = getattr(error, "status_code", None) or getattr(error, "code", None)
    if isinstance(status_code, int):
        return status_code == 429 or status_code >= 500
    return type(error).__name__ in {"ConnectError", "ReadTimeout", "ConnectTimeout", "RemoteProtocolError"}


retry_network = retry(
    retry=retry_if_exception(is_retryable),
    stop=stop_after_attempt(config.NETWORK_RETRY_ATTEMPTS),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    reraise=True,
)


@retry_network
def download_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()
