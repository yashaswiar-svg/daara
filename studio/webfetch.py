"""Bounded, cookie-free public HTTPS retrieval for a locally run photo studio."""

import http.client
import ipaddress
import re
import socket
import ssl
import time
import zlib
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

import certifi

from .vision import LIMIT

HTML_LIMIT = 5 * 1024**2
IMAGE_TYPES = {"image/png", "image/webp", "image/jpeg", "image/jpg"}
HTML_TYPES = {"text/html", "application/xhtml+xml"}
MAX_URL = 4096
STORES = {
    "Myntra": ("myntra.com", "myntassets.com", "myntr.it"),
    "Amazon": (
        "amazon.in",
        "amazon.com",
        "amzn.in",
        "amzn.to",
        "a.co",
        "media-amazon.com",
        "ssl-images-amazon.com",
    ),
    "Flipkart": ("flipkart.com", "flipkart.in", "fkrt.it", "flixcart.com"),
    "Meesho": ("meesho.com", "meesho.in", "meeshocdn.com"),
    "AJIO": ("ajio.com", "ajio.in", "ajio.media"),
    "Tata CLiQ": ("tatacliq.com", "tatacliqassets.com"),
    "Nykaa Fashion": ("nykaafashion.com", "nykaa.com", "nykaaimages.com"),
    "Nalli": ("nalli.com",),
    "Kalyan Silks": ("kalyansilks.com",),
    "Pothys": ("pothys.com",),
}


class Unavailable(ValueError):
    """Public site unavailable or unsuited to image import."""


def belongs(host, domain):
    return host == domain or host.endswith("." + domain)


def shop_name(url):
    host = urlsplit(url).hostname
    for shop, domains in STORES.items():
        if any(belongs(host, d) for d in domains):
            return shop
    return host.removeprefix("www.")


def normal_url(url):
    """Parse once, reject ambiguous authorities and never pass URL credentials through."""
    url = url.strip()
    message = "Use a public HTTPS product or image link without a login or port."
    if len(url) > MAX_URL or any(c in url for c in "\\\r\n\t\0"):
        raise ValueError(message)
    try:
        p = urlsplit(url)
        if (
            p.scheme != "https"
            or not p.hostname
            or p.username is not None
            or p.password is not None
            or p.port not in (443, None)
        ):
            raise ValueError
        host = p.hostname.encode("idna").decode("ascii").lower()
    except (ValueError, UnicodeError) as exc:
        raise ValueError(message) from exc
    labels = host.split(".")
    if (
        len(host) > 253
        or len(labels) < 2
        or not re.fullmatch("[a-z][a-z0-9-]{1,62}", labels[-1])
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
            for part in labels
        )
        or labels[-1]
        in {
            "localhost",
            "local",
            "lan",
            "internal",
            "home",
            "example",
            "invalid",
            "test",
            "onion",
            "arpa",
        }
        or any(
            belongs(host, suffix)
            for suffix in ("example.net", "example.org", "example.com")
        )
    ):
        raise ValueError(message)
    safe = "/!$&'()*+,;=:@%~-._"
    result = urlunsplit(
        (
            "https",
            host,
            quote(p.path or "/", safe=safe),
            quote(p.query, safe=safe + "?"),
            "",
        )
    )
    if len(result) > MAX_URL:
        raise ValueError(message)
    return result


def public_link(url):
    """Store only recognised product selectors, omitting sign-in, referral and campaign data."""
    p = urlsplit(normal_url(url))
    keep = {
        "id",
        "p",
        "item",
        "itemid",
        "product",
        "product_id",
        "productid",
        "pid",
        "sku",
        "asin",
        "lid",
        "variant",
        "variantid",
        "color",
        "colour",
        "size",
        "style",
        "styleid",
        "iid",
        "vid",
        "productcode",
        "options",
    }
    args = [(k, v) for k, v in parse_qsl(p.query) if k.lower() in keep and len(v) < 200]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(args), ""))


def public_addresses(host):
    # Require all answers to be routable. Use the already checked IP for the socket
    # and the original hostname for the HTTP host, TLS SNI and certificate check.
    blocked = [
        ipaddress.ip_network(x)
        for x in (
            "64:ff9b::/96",
            "64:ff9b:1::/48",
            "2002::/16",
            "2001::/32",
            "::ffff:0:0/96",
        )
    ]
    addresses = []
    for family, _, _, _, addr in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(addr[0])
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_private
            or any(ip in b for b in blocked)
        ):
            raise ValueError("Only public shop and image addresses are allowed.")
        if (family, addr) not in addresses:
            addresses.append((family, addr))
    if not addresses:
        raise Unavailable("The store address could not be resolved.")
    return addresses


class PublicConnection(http.client.HTTPSConnection):
    def connect(self):
        last = None
        for family, addr in public_addresses(self.host)[:3]:
            channel = socket.socket(family, socket.SOCK_STREAM)
            try:
                channel.settimeout(self.timeout)
                channel.connect(addr)
                self.sock = self._context.wrap_socket(
                    channel, server_hostname=self.host
                )
                return
            except ssl.SSLError:
                channel.close()
                raise
            except OSError as e:
                channel.close()
                last = e
        raise last or OSError("Connection failed")


def read_limited(response, limit, deadline):
    encoding = response.getheader("Content-Encoding", "identity").strip().lower()
    if encoding not in ("identity", "", "gzip", "deflate"):
        raise Unavailable("The site returned unsupported compression.")
    decoder = (
        zlib.decompressobj(31 if encoding == "gzip" else 15)
        if encoding in ("gzip", "deflate")
        else None
    )
    total = 0
    buf = bytearray()
    while True:
        if time.monotonic() > deadline:
            raise Unavailable("The store took too long to respond.")
        data = response.read1(65536)
        if not data:
            break
        total += len(data)
        if decoder:
            data = decoder.decompress(data, limit + 1 - len(buf))
        if total > limit or len(buf) + len(data) > limit:
            raise Unavailable("The page or image exceeds the size limit.")
        buf.extend(data)
    if decoder and not decoder.eof:
        raise Unavailable("Incomplete response from the store.")
    return bytes(buf)


def fetch(url, *, image_only=False, deadline=None):
    """Return (final URL, MIME, data) for one verified public page or photo."""
    deadline = deadline or time.monotonic() + 18
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=certifi.where())
    for _ in range(5):
        url = normal_url(url)
        p = urlsplit(url)
        time_left = deadline - time.monotonic()
        if time_left <= 0:
            raise Unavailable("The store took too long to respond.")
        c = PublicConnection(p.hostname, timeout=min(time_left, 6), context=ctx)
        try:
            accept = "image/jpeg,image/webp,image/png"
            if not image_only:
                accept = "text/html,application/xhtml+xml," + accept
            c.request(
                "GET",
                p.path + ("?" + p.query if p.query else ""),
                headers={
                    "Accept": accept,
                    "Accept-Encoding": "gzip, identity",
                    "Accept-Language": "en-IN,en;q=0.8",
                    "User-Agent": "DhaagaStudio/1.1 (public product preview)",
                    "Connection": "close",
                },
            )
            r = c.getresponse()
            if r.status in {301, 302, 303, 307, 308} and r.getheader("Location"):
                url = urljoin(url, r.getheader("Location"))
                continue
            if r.status in (401, 403, 429):
                raise Unavailable(
                    "This shop needs sign-in or restricts automated access."
                )
            if r.status != 200:
                raise Unavailable("The store did not return a public page or photo.")
            mime = r.getheader("Content-Type", "").split(";")[0].strip().lower()
            if mime in IMAGE_TYPES:
                limit = LIMIT
            elif mime in HTML_TYPES and not image_only:
                limit = HTML_LIMIT
            else:
                raise Unavailable(
                    "Use a public product page or a JPG, PNG or WebP image."
                )
            return url, mime, read_limited(r, limit, deadline)
        except (socket.gaierror, TimeoutError) as e:
            raise Unavailable(
                "The shop could not be reached. Check the link and your connection."
            ) from e
        except (OSError, http.client.HTTPException, zlib.error, UnicodeError) as e:
            raise Unavailable(
                "The store did not return a readable public response."
            ) from e
        finally:
            c.close()
    raise Unavailable("Too many redirects. Paste the full product page address.")
