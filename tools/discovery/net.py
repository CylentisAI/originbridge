"""Fixed public feeds only. This process has no access to an OriginBridge conversation."""
from __future__ import annotations

from email.utils import parsedate_to_datetime
import gzip
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit, urlunsplit, quote

from cepa.discovery.contracts import SOURCE_LIMIT, public_url
from cepa.discovery.screening import UN_URL


class FeedStatus(ConnectionError):
    """HTTP status only. Never leak a private redirect or response body."""
    def __init__(self, code, retry_after=None):
        self.status = int(code)
        self.retry_at = 0
        if retry_after and len(retry_after) < 96:
            try:
                self.retry_at = (int(time.time()) + int(retry_after) if retry_after.isdecimal()
                                 else int(parsedate_to_datetime(retry_after).timestamp()))
            except (TypeError, ValueError, OverflowError, OSError):
                pass
        super().__init__("HTTP " + str(self.status))


def _public(host):
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    if not infos:
        raise ValueError("No public address.")
    for item in infos:
        addr = ipaddress.ip_address(item[4][0])
        if (not addr.is_global or addr.is_multicast or addr.is_loopback or addr.is_reserved
                or addr.is_link_local or addr.is_unspecified or getattr(addr, "ipv4_mapped", None)
                or getattr(addr, "teredo", None) or getattr(addr, "sixtofour", None)):
            raise ValueError("Public destinations only.")
    return sorted(infos, key=lambda i: i[0] != socket.AF_INET)


class _Pinned(http.client.HTTPSConnection):
    def connect(self):
        # Validate the entire resolver response, then dial one of those
        # addresses directly. Keep SNI and certificate checks on the host.
        infos = _public(self.host)
        for family, socktype, proto, _, address in infos[:3]:
            conn = socket.socket(family, socktype, proto)
            try:
                conn.settimeout(self.timeout)
                conn.connect(address)
                self.sock = self._context.wrap_socket(conn, server_hostname=self.host)
                return
            except ssl.SSLError:
                conn.close()
                raise
            except OSError:
                conn.close()
        raise ConnectionError("Public feed did not connect.")


def _target(url, source, hosts):
    item = urlsplit(url)
    # The UN list redirects to a short-lived organisation-owned file.
    # Keep the query in process only. Never persist it or log any URL.
    if (source == UN_URL and item.hostname == "unsolprodfiles.blob.core.windows.net"
            and item.path == "/publiclegacyxmlfiles/EN/consolidatedLegacyByNAME.xml"
            and item.netloc == item.hostname and item.scheme == "https" and len(url) < 1800
            and all(32 < ord(x) < 127 for x in url)):
        return item
    public_url(url)
    if item.hostname not in hosts:
        raise ValueError("Unexpected public redirect.")
    return item


def get(url, *, limit=SOURCE_LIMIT, timeout=12, redirects=(), max_seconds=45):
    if not 0 < limit <= 32 * 1024 * 1024:
        raise ValueError("Bad public response limit.")
    source = public_url(url)
    hosts = {urlsplit(source).hostname, *redirects}
    end = time.monotonic() + max_seconds
    for _ in range(4):
        item = _target(url, source, hosts)
        if time.monotonic() > end:
            raise TimeoutError
        conn = _Pinned(item.hostname, timeout=min(timeout, max(1, end - time.monotonic())),
                       context=ssl.create_default_context())
        try:
            path = urlunsplit(("", "", item.path or "/", item.query, ""))
            conn.request("GET", quote(path, safe="!$&'()*+,/:;=?@[]~%-._"), headers={
                "User-Agent": "OriginBridge/1.0 (public supplier directory updates, +https://www.cylentis.com/about)",
                "Accept-Encoding": "gzip, identity", "Accept": "*/*", "Connection": "close"})
            reply = conn.getresponse()
            if reply.status in {301, 302, 303, 307, 308}:
                dest = reply.getheader("Location")
                if not dest:
                    raise ValueError("Missing public redirect.")
                url = urljoin(url, dest)
                continue
            if reply.status != 200:
                raise FeedStatus(reply.status, reply.getheader("Retry-After"))
            length = reply.getheader("Content-Length")
            if length is not None and not 0 < int(length) <= limit:
                raise ValueError("Response outside budget.")
            encoding = (reply.getheader("Content-Encoding") or "identity").lower()
            if encoding not in ("gzip", "identity"):
                raise ValueError("Unknown public response encoding.")
            body = bytearray()
            while len(body) <= limit:
                if time.monotonic() > end:
                    raise TimeoutError
                block = reply.read1(min(65536, limit + 1 - len(body)))
                if not block:
                    break
                body.extend(block)
            if not body or len(body) > limit or length and len(body) != int(length):
                raise ValueError("Public feed incomplete or too large.")
            if encoding == "gzip":
                import io
                with gzip.GzipFile(fileobj=io.BytesIO(body)) as gz:
                    body = gz.read(limit + 1)
                if len(body) > limit:
                    raise ValueError("Compressed feed outside budget.")
            return bytes(body)
        finally:
            conn.close()
    raise ValueError("Too many redirects.")
