import calendar
import hashlib
import ipaddress
import re
import socket
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET
from email.utils import formatdate

import feedparser
import urllib3
import certifi

LIMIT = 3_000_000


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def clean(value):
    parser = Text()
    parser.feed(value or "")
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def fetch(url):
    # При каждом редиректе проверяем новый адрес. Соединяемся с проверенным IP.
    for _ in range(5):
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            raise ValueError("Нужна публичная HTTP(S)-ссылка на RSS или Atom")
        host = u.hostname.encode("idna").decode()
        port = u.port or (443 if u.scheme == "https" else 80)
        ips = [ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
        if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
            raise ValueError("Локальные и служебные адреса недоступны")
        ip = str(min(ips, key=lambda a: a.version))
        pool = (urllib3.HTTPSConnectionPool(ip, port, server_hostname=host, assert_hostname=host,
                                           cert_reqs="CERT_REQUIRED", ca_certs=certifi.where())
                if u.scheme == "https" else urllib3.HTTPConnectionPool(ip, port))
        with pool:
            path = (u.path or "/") + (("?" + u.query) if u.query else "")
            response = pool.urlopen("GET", path, redirect=False, retries=False, preload_content=False,
                                    timeout=urllib3.Timeout(connect=5, read=8),
                                    headers={"Host": u.netloc, "User-Agent": "SpektrRSS/1.0",
                                             "Accept-Encoding": "identity"})
            try:
                if response.status in (301, 302, 303, 307, 308):
                    url = urljoin(url, response.headers["Location"])
                    continue
                if response.status != 200:
                    raise ValueError(f"Источник ответил HTTP {response.status}")
                data = response.read(LIMIT+1)
                if len(data) > LIMIT:
                    raise ValueError("Размер RSS превышает 3 МБ")
                return data
            finally:
                response.close()
    raise ValueError("Слишком много перенаправлений")


def rss(posts, base):
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    for k, v in [("title", "Редакция Спектра"), ("link", base),
                 ("description", "Открытый тестовый канал проекта Спектр")]:
        ET.SubElement(channel, k).text = v
    for post in posts:
        item = ET.SubElement(channel, "item")
        for k, v in [("title", post["title"]), ("description", post["body"]),
                     ("link", base + "posts/" + str(post["id"])),
                     ("pubDate", formatdate(post["ts"], usegmt=True))]:
            ET.SubElement(item, k).text = v
        ET.SubElement(item, "guid", isPermaLink="false").text = "spektr-" + str(post["id"])
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def parse(data, base):
    if re.search(br"<!ENTITY", data, re.I):
        raise ValueError("XML с пользовательскими сущностями не поддерживается")
    doc = feedparser.parse(data, resolve_relative_uris=False)
    if not doc.version or (not doc.entries and doc.bozo):
        raise ValueError("Не удалось прочитать RSS или Atom. Проверьте адрес канала")
    items = []
    for entry in doc.entries[:80]:
        title = clean(entry.get("title"))[:350]
        body = clean(entry.get("summary") or (entry.get("content") or [{}])[0].get("value"))[:5000]
        if not (title or body):
            continue
        raw = entry.get("link", "")
        link = urljoin(base, raw) if raw else ""
        if urlsplit(link).scheme not in ("http", "https") and not link.startswith("/posts/"):
            link = ""
        uid = entry.get("id") or link or hashlib.sha256((title+body).encode()).hexdigest()
        date = entry.get("published_parsed") or entry.get("updated_parsed")
        now = int(time.time())
        ts = min(calendar.timegm(date), now) if date else now
        items.append((uid, title or body[:90], body, link, ts))
    return clean(doc.feed.get("title"))[:100] or urlsplit(base).hostname or "RSS", items
