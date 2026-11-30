"""HTTPS GETs only. Pin a public address for the TLS session and never follow redirects."""

import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlsplit
from defusedxml.ElementTree import fromstring

READ_HOSTS = frozenset(
    {
        "en.wikipedia.org",
        "docs.python.org",
        "www.bbc.com",
        "www.bbc.co.uk",
        "learn.microsoft.com",
        "www.gov.uk",
        "www.pna.gov.ph",
        "www.officialgazette.gov.ph",
    }
)
SERVICE_HOSTS = READ_HOSTS | {
    "html.duckduckgo.com",
    "feeds.bbci.co.uk",
    "api.open-meteo.com",
}


def target(url, hosts):
    if (
        not isinstance(url, str)
        or len(url) > 1600
        or any(ord(c) < 33 or ord(c) > 126 or c == "\\" for c in url)
    ):
        raise ValueError("Use a complete HTTPS link with percent-encoded spaces.")
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
    ):
        raise ValueError("That website is outside the approved domains.")
    path = parsed.path or "/"
    return parsed.hostname, path + ("?" + parsed.query if parsed.query else "")


class PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        addresses = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
        if not addresses or any(
            not ipaddress.ip_address(rec[4][0]).is_global
            or ipaddress.ip_address(rec[4][0]).is_multicast
            for rec in addresses
        ):
            raise ValueError("Website address is outside the network policy.")
        for af, typ, proto, _, addr in addresses[:4]:
            sock = socket.socket(af, typ, proto)
            try:
                sock.settimeout(self.timeout)
                sock.connect(addr)
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                return
            except OSError:
                sock.close()
        raise OSError("Website unavailable.")


def fetch(url, hosts, types):
    host, path = target(url, hosts)
    con = PublicHTTPS(host, timeout=7, context=ssl.create_default_context())
    try:
        con.request(
            "GET",
            path,
            headers={
                "User-Agent": "NovaLocal/1.0 interactive desktop reader",
                "Accept-Encoding": "identity",
            },
        )
        with con.getresponse() as res:
            if res.status != 200:
                raise ValueError("Website unavailable or request limited.")
            kind = res.getheader("Content-Type", "").split(";")[0].lower().strip()
            if kind not in types:
                raise ValueError("Unsupported web content.")
            data = bytearray()
            deadline = time.monotonic() + 15
            while len(data) <= 1024 * 1024 and time.monotonic() < deadline:
                chunk = res.read1(min(32768, 1024 * 1024 + 1 - len(data)))
                if not chunk:
                    return bytes(data)
                data.extend(chunk)
            raise ValueError("Web response exceeded the size or time limit.")
    finally:
        con.close()


class TextPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.text = []
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style", "noscript", "svg", "template"):
            self.skip += 1
        if self.skip:
            return
        if tag in ("p", "h1", "h2", "h3", "li", "br"):
            self.text.append("\n")
        if tag == "a" and "result__a" in attrs.get("class", "").split():
            self.current = [attrs.get("href", ""), ""]

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "template"):
            self.skip = max(0, self.skip - 1)
        if tag == "a" and self.current:
            self.links.append(tuple(self.current))
            self.current = None

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)
            if self.current:
                self.current[1] += data


def search(query):
    if not 1 <= len(query.strip()) <= 200:
        raise ValueError("Enter a search of 1–200 characters.")
    q = urlencode({"q": query})
    url = "https://html.duckduckgo.com/html/?" + q
    page = TextPage()
    page.feed(
        fetch(url, {"html.duckduckgo.com"}, {"text/html"}).decode("utf8", "replace")
    )
    out = []
    for href, title in page.links:
        link = urlsplit(href)
        if link.hostname in (
            "duckduckgo.com",
            "html.duckduckgo.com",
        ) or href.startswith("/l/"):
            href = parse_qs(link.query).get("uddg", [""])[0]
        link = urlsplit(href)
        if (
            link.scheme == "https"
            and link.hostname
            and link.username is None
            and title.strip()
        ):
            out.append((title.strip()[:240], href[:1400]))
        if len(out) == 5:
            break
    return out


def encyclopedia(query):
    url = "https://en.wikipedia.org/w/api.php?" + urlencode(
        {"action": "opensearch", "search": query[:200], "limit": 5, "format": "json"}
    )
    data = json.loads(fetch(url, {"en.wikipedia.org"}, {"application/json"}))
    return [
        (str(t)[:240], u)
        for t, u in zip(data[1], data[3])
        if isinstance(u, str) and u.startswith("https://en.wikipedia.org/wiki/")
    ]


def read(url):
    parser = TextPage()
    parser.feed(
        fetch(
            url, READ_HOSTS, {"text/html", "text/plain", "application/xhtml+xml"}
        ).decode("utf-8", "replace")
    )
    return re.sub(r"[ \t]+", " ", " ".join(parser.text)).strip()[:14000]


def headlines():
    url = "https://feeds.bbci.co.uk/news/world/rss.xml"
    root = fromstring(
        fetch(
            url,
            {"feeds.bbci.co.uk"},
            {"application/rss+xml", "application/xml", "text/xml"},
        )
    )
    return [
        (n.findtext("title", "")[:240], n.findtext("link", ""))
        for n in root.findall("./channel/item")[:5]
    ]


def weather(lat, lon):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid location.")
    url = "https://api.open-meteo.com/v1/forecast?" + urlencode(
        {
            "latitude": round(lat, 2),
            "longitude": round(lon, 2),
            "current": "temperature_2m,wind_speed_10m",
        }
    )
    now = json.loads(fetch(url, {"api.open-meteo.com"}, {"application/json"}))[
        "current"
    ]
    return f"{now['temperature_2m']} °C, wind {now['wind_speed_10m']} km/h · Open-Meteo"
