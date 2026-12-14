"""Timeouts and retries for every Google API call (Week 2 harness).

* Every client gets a socket timeout, so a hung connection fails instead of
  freezing a fetch for ever (httplib2's default is no timeout at all).
* Reads retry with the client library's exponential backoff (``num_retries``:
  5xx, 429, rate-limit 403s and dropped connections; waits ~1 s, ~2 s, random).
* Writes that send something (an email) are never retried: if the reply was lost
  after Gmail accepted it, a retry would send the email twice.
"""
import httplib2
from google_auth_httplib2 import AuthorizedHttp

GOOGLE_TIMEOUT_SECONDS = 30
GOOGLE_READ_RETRIES = 2


def authorized_http(credentials) -> AuthorizedHttp:
    return AuthorizedHttp(credentials, http=httplib2.Http(timeout=GOOGLE_TIMEOUT_SECONDS))


def execute_read(request):
    """Run a read-only API request with retries and backoff."""
    return request.execute(num_retries=GOOGLE_READ_RETRIES)
