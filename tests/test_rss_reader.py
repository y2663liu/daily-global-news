import unittest
from unittest.mock import MagicMock, patch

import requests

import rss_reader as reader


def response(*chunks, redirect=None):
    result = MagicMock()
    result.__enter__.return_value = result
    result.is_redirect = redirect is not None
    result.headers = {"Location": redirect}
    result.iter_content.return_value = chunks
    return result


class FeedReaderTests(unittest.TestCase):
    def setUp(self):
        dns = patch("rss_reader.socket.getaddrinfo", return_value=[(0, 0, 0, "", ("93.184.216.34", 0))])
        http = patch("rss_reader.requests.Session.get")
        self.dns = dns.start()
        self.get = http.start()
        self.addCleanup(dns.stop)
        self.addCleanup(http.stop)

    def test_reads_rss_after_relative_redirect(self):
        self.get.side_effect = [
            response(redirect="/feed"),
            response(b'<rss version="2.0"><channel><item>', b"<title>Example</title></item></channel></rss>"),
        ]
        feed = reader.read_feed("https://example.org/start")
        self.assertEqual(feed.entries[0].title, "Example")
        self.get.assert_called_with("https://example.org/feed", stream=True, timeout=(5, 15), allow_redirects=False)

    def test_invalid_urls_are_rejected_before_network_access(self):
        for value in (None, "", "file:///tmp/feed", "https://user:pass@example.org", "ftp://example.org",
                      "http://localhost", "https://127.0.0.1", "http://[::1]", "http://10.1.1.1",
                      "http://example.org:99999", "https://example.org/\nbad"):
            with self.subTest(value=value):
                self.assertFalse(reader.is_web_url(value))
                with self.assertRaises(reader.FeedError):
                    reader.read_feed(value)
        self.dns.assert_not_called()
        self.get.assert_not_called()
        self.assertTrue(reader.is_web_url("https://example.org/story?q=AI%20news"))

    def test_redirect_to_private_address_is_blocked(self):
        self.dns.side_effect = [[(0, 0, 0, "", (ip, 0))] for ip in ("93.184.216.34", "192.168.0.1")]
        self.get.return_value = response(redirect="https://internal.example.org/feed")
        with self.assertRaisesRegex(reader.FeedError, "not public"):
            reader.read_feed("https://example.org")
        self.get.assert_called_once()

    def test_network_error_does_not_expose_url(self):
        url = "https://example.org/feed?key=secret"
        self.get.side_effect = requests.Timeout(f"Timeout on {url}")
        with self.assertRaises(reader.FeedError) as caught:
            reader.read_feed(url)
        self.assertNotIn("secret", str(caught.exception))
        self.assertNotIn("example.org", str(caught.exception))

    def test_size_limit_counts_all_chunks(self):
        self.get.return_value = response(b"abcd", b"e")
        with patch.object(reader, "MAX_BYTES", 4), self.assertRaisesRegex(reader.FeedError, "size"):
            reader.read_feed("https://example.org")

    def test_html_error_page_is_not_a_feed(self):
        self.get.return_value = response(b"<html><body>Unavailable</body></html>")
        with self.assertRaisesRegex(reader.FeedError, "recognized"):
            reader.read_feed("https://example.org")
