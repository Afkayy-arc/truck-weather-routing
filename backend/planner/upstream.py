"""HTTP access to the free routing, weather and geocoding services."""

import logging

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)
TIMEOUT = (4, 20)  # connect, read


class UpstreamError(Exception):
    """A service failed after retries. The message is safe to show to the user."""


def _session() -> requests.Session:
    # Every call is a read, so repeating a POST is safe. Jitter stops retries arriving together.
    # 429 is not retried: asking a busy service again at once is how clients get blocked.
    retry = Retry(
        total=2,
        connect=1,
        backoff_factor=0.4,
        backoff_jitter=0.3,
        status_forcelist=(502, 503, 504),
        allowed_methods=None,
        respect_retry_after_header=False,
        raise_on_status=False,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    session.headers["User-Agent"] = settings.USER_AGENT
    return session


_shared = _session()


def fetch(service: str, method: str, url: str, **kwargs) -> requests.Response:
    """Return any response below 500 except 429, so callers can read 4xx details."""
    try:
        response = _shared.request(method, url, timeout=TIMEOUT, **kwargs)
    except requests.RequestException as error:
        log.warning("%s unreachable: %s", service, type(error).__name__)
        raise UpstreamError(f"The {service} service is not responding. Try again shortly.") from error
    if response.status_code == 429:
        log.warning("%s rate limited us", service)
        raise UpstreamError(f"The {service} service is busy. Wait a minute and try again.")
    if response.status_code >= 500:
        log.warning("%s returned %s", service, response.status_code)
        raise UpstreamError(f"The {service} service has a problem. Try again shortly.")
    return response
