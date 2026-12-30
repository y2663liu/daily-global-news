"""Bounded HTTP reads for public RSS and Atom feeds."""

import ipaddress
import socket
from io import BytesIO
from urllib.parse import urljoin, urlsplit

import feedparser
import requests

MAX_BYTES = 4 * 1024 * 1024
MAX_REDIRECTS = 5


class FeedError(Exception):
    """Safe to log without exposing a feed URL, query or credentials."""


def _public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast


def is_web_url(value: str) -> bool:
    """Check article links locally, without a DNS request per headline."""
    if not isinstance(value, str) or "\\" in value or any(c.isspace() or ord(c) < 32 for c in value):
        return False
    try:
        url = urlsplit(value)
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
            return False
        if url.port == 0:  # Accessing port also validates its format and range.
            return False
        host = url.hostname.rstrip(".")
        try:
            return _public_ip(host)
        except ValueError:
            return "." in host and not host.endswith((".localhost", ".local"))
    except ValueError:
        return False


def _check_destination(url: str) -> None:
    if not is_web_url(url):
        raise FeedError("Expected a public HTTP(S) feed URL without credentials.")
    host = urlsplit(url).hostname
    addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    if not addresses or not all(_public_ip(item[4][0]) for item in addresses):
        raise FeedError("Feed address is not public.")


def read_feed(url: str) -> feedparser.FeedParserDict:
    """Download one feed. Validate each redirect and cap decoded response bytes."""
    try:
        with requests.Session() as session:
            # Explicit no-op auth skips .netrc credentials but honors system proxies.
            session.auth = lambda request: request
            for _ in range(MAX_REDIRECTS + 1):
                _check_destination(url)
                with session.get(url, stream=True, timeout=(5, 15), allow_redirects=False) as response:
                    if response.is_redirect:
                        url = urljoin(url, response.headers["Location"])
                        continue
                    response.raise_for_status()
                    data = BytesIO()
                    for chunk in response.iter_content(chunk_size=64 * 1024):
                        if data.tell() + len(chunk) > MAX_BYTES:
                            raise FeedError("Feed exceeds the size limit.")
                        data.write(chunk)
                    data.seek(0)
                    # A file-like object avoids interpreting feed content as a file path.
                    feed = feedparser.parse(data)
                    if not feed.version and not feed.entries:
                        raise FeedError("Response is not a recognized feed.")
                    return feed
            raise FeedError("Too many feed redirects.")
    except FeedError:
        raise
    except Exception as error:
        # HTTP and parser exceptions may include private query strings or response data.
        raise FeedError(f"Unable to read feed ({type(error).__name__}).") from None
