"""Anonymous, bounded public-web reader. No credentials, cookies or form submissions."""

import hashlib
import ipaddress
import json
import re
import shutil
import socket
import ssl
import subprocess
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import getproxies, proxy_bypass

import urllib3
from bs4 import BeautifulSoup
from dateutil.parser import parse as parse_date
from defusedxml import ElementTree as xml
from protego import Protego

AGENT = "SignalIQBot/1.0 (Introspective Market Research; public news reader)"
MAX_SIZE = 8 * 1024 * 1024
LINK_LIMIT = 10
ITEM_LIMIT = 100
ALLOWED = {"http", "https"}


class Manual(Exception):
    """The access policy requires a human reader."""


class Failed(Exception):
    """A fetch can be tried again."""


def normalize(raw, base=""):
    try:
        raw = raw.strip()
        if not raw or len(raw) > 2048 or re.search(r"[\s\\\x00-\x1f\x7f]", raw):
            raise ValueError
        p = urlsplit(urljoin(base, raw))
        if (
            p.scheme not in ALLOWED
            or not p.hostname
            or p.username is not None
            or p.password is not None
            or p.port not in (None, 80 if p.scheme == "http" else 443)
        ):
            raise ValueError
        host = p.hostname.lower().rstrip(".").encode("idna").decode()
        if (
            not re.fullmatch(r"[a-z0-9.-]+", host)
            or "." not in host
            or host.endswith(
                (".local", ".internal", ".localhost", ".onion", ".test", ".invalid")
            )
        ):
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address and not public(address):
            raise ValueError
        if re.search(
            r"(?:^|&)(?:access_token|token|password|api[_-]?key|secret|signature)=",
            p.query,
            re.I,
        ):
            raise ValueError
        return urlunsplit((p.scheme, host, p.path or "/", p.query, ""))
    except (ValueError, UnicodeError):
        raise ValueError(
            "Use a public HTTP or HTTPS URL without credentials or custom ports."
        ) from None


def public(ip):
    return ip.is_global and not (
        ip.is_multicast
        or ip.is_reserved
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_unspecified
    )


def site(url):
    return urlsplit(url).hostname.removeprefix("www.")


def clean(value):
    return " ".join(str(value or "").replace("\0", "").split())


def day(raw):
    if not raw:
        return None
    try:
        # Avoid filling a partial publication date with today's month or day.
        if not re.search(r"\b\d{4}\b", str(raw)[:80].replace("T", " ")):
            return None
        from datetime import datetime

        a = parse_date(str(raw)[:80], default=datetime(2000, 1, 1))
        b = parse_date(str(raw)[:80], default=datetime(2000, 2, 2))
        if a.date() != b.date():
            return None
        return str(a.date())
    except (ValueError, OverflowError, TypeError):
        return None


def plain(value):
    return clean(BeautifulSoup(str(value), "html.parser").get_text(" ", strip=True))


def item(url, title, body, published=None, language=None):
    title = clean(title)[:1000]
    text = clean(body)
    if not text and not title:
        raise Failed("No readable text found.")
    if len(text) > 500000:
        raise Manual("Document exceeds the text limit.")
    digest = hashlib.sha256((title + "\n" + text).encode()).hexdigest()
    return {
        "url": url,
        "title": title,
        "body": text,
        "published": day(published),
        "language": clean(language)[:50] or None,
        "content_hash": digest,
    }


@dataclass
class Response:
    url: str
    status: int
    body: bytes
    headers: dict = field(default_factory=dict)


def request(url, headers):
    """One hop only. Pin direct connections and preserve a configured outbound proxy."""
    p = urlsplit(url)
    ips = {
        ipaddress.ip_address(x[4][0])
        for x in socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
    }
    if not ips or not all(public(ip) for ip in ips):
        raise Manual("Non-public destinations are blocked.")
    proxy = getproxies().get(p.scheme)
    ctx = ssl.create_default_context()
    if proxy and not proxy_bypass(p.hostname):
        pool = urllib3.ProxyManager(proxy, ssl_context=ctx)
        target = url
    else:
        ip = str(sorted(ips, key=lambda x: x.version)[0])
        pool = (
            urllib3.HTTPSConnectionPool(
                ip,
                server_hostname=p.hostname,
                assert_hostname=p.hostname,
                ssl_context=ctx,
            )
            if p.scheme == "https"
            else urllib3.HTTPConnectionPool(ip)
        )
        target = urlunsplit(("", "", p.path, p.query, ""))
    try:
        r = pool.request(
            "GET",
            target,
            headers={
                "Host": p.hostname,
                "User-Agent": AGENT,
                "Accept-Encoding": "identity",
                **headers,
            },
            redirect=False,
            retries=False,
            preload_content=False,
            timeout=urllib3.Timeout(connect=5, read=12, total=18),
        )
        try:
            if r.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise Failed("Server ignored identity encoding.")
            body = r.read(MAX_SIZE + 1, decode_content=False)
            if len(body) > MAX_SIZE:
                raise Manual("Document exceeds 8 MiB.")
            return Response(
                url, r.status, body, {k.lower(): v for k, v in r.headers.items()}
            )
        finally:
            r.close()
    finally:
        if isinstance(pool, urllib3.ProxyManager):
            pool.clear()
        else:
            pool.close()


class Reader:
    def __init__(self, cache, transport=request):
        self.cache, self.transport = cache, transport
        self.rules = {}
        self.trace = []
        self.offers = []
        self.kind = "Unknown"
        self.method = "HTTP"
        self.status = None
        self.warnings = []
        self.deadline = time.monotonic() + 120

    def hop(self, url, headers, delay=1):
        if time.monotonic() > self.deadline or len(self.trace) >= 50:
            raise Failed("Fetch budget exhausted.")
        if self.cache is not None:
            key = "fetch:gate:" + site(url)
            while not self.cache.set(
                key, "1", nx=True, px=max(1000, int(delay * 1000))
            ):
                if time.monotonic() > self.deadline:
                    raise Failed("Domain rate limit. Try later.")
                time.sleep(0.25)
        record = {"url": url, "status": None}
        self.trace.append(record)
        try:
            res = self.transport(url, headers)
            record["status"] = res.status
            return res
        except (OSError, urllib3.exceptions.HTTPError) as exc:
            record["error"] = type(exc).__name__
            raise Failed("Connection failed (" + type(exc).__name__ + ").") from exc

    def robots(self, url):
        origin = urljoin(url, "/robots.txt")
        if origin in self.rules:
            return self.rules[origin]
        path = origin
        for _ in range(5):
            r = self.hop(path, {})
            if r.status in (404, 410):
                text = ""
                break
            if r.status in (301, 302, 303, 307, 308):
                path = normalize(r.headers.get("location", ""), path)
                if site(origin) != site(path):
                    raise Manual("Cross-site robots redirect.")
                continue
            if r.status in (401, 403, 451):
                raise Manual("Access to robots.txt is restricted.")
            if r.status != 200:
                raise Failed("Cannot verify robots.txt (HTTP " + str(r.status) + ").")
            text = r.body.decode("utf-8-sig", "replace")
            if re.match(r"\s*<(?:!doctype|html)", text, re.I):
                raise Manual("Could not verify robots.txt.")
            break
        else:
            raise Failed("Too many robots redirects.")
        rules = Protego.parse(text)
        self.rules[origin] = rules
        return rules

    def get(self, url, headers=None, within=None):
        url = normalize(url)
        for _ in range(6):
            if within and site(url) != within:
                raise Manual("Off-site link skipped.")
            if site(url) == "linkedin.com" or site(url).endswith(".linkedin.com"):
                raise Manual("LinkedIn is manual only.")
            if re.search(
                r"/(?:log[-_]?in|sign[-_]?in|auth|subscribe)(?:/|$)",
                urlsplit(url).path,
                re.I,
            ):
                raise Manual("Authentication pages are excluded.")
            rules = self.robots(url)
            if not rules.can_fetch(url, "SignalIQBot"):
                raise Manual("Disallowed by robots.txt.")
            delay = rules.crawl_delay("SignalIQBot") or 1
            rate = rules.request_rate("SignalIQBot")
            if rate:
                delay = max(delay, rate.seconds / max(1, rate.requests))
            if delay > 120:
                raise Manual("Robots delay exceeds the automatic fetch window.")
            res = self.hop(url, headers or {}, delay)
            if res.status in (301, 302, 303, 307, 308):
                url = normalize(res.headers.get("location", ""), url)
                headers = {}
                continue
            if res.status in (401, 402, 403, 407, 451):
                raise Manual("Access restricted (HTTP " + str(res.status) + ").")
            if res.status not in (200, 304):
                raise Failed("HTTP " + str(res.status))
            return res
        raise Failed("Too many redirects.")

    def offer(self, href, base):
        try:
            url = normalize(href, base)
        except ValueError:
            return
        if site(url) == site(base) and url != base and url not in self.offers:
            self.offers.append(url)

    def read(self, url, etag=None, modified=None):
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if modified:
            headers["If-Modified-Since"] = modified
        r = self.get(url, headers)
        self.status = r.status
        if r.status == 304:
            return [], {}
        items = self.parse(r, True)
        items.sort(key=lambda x: x["published"] or "", reverse=True)
        # Changes on child pages or JS data need a fresh visit even if the outer document is unchanged.
        conditional = (
            self.kind not in ("Listing", "Sitemap") and self.method != "Browser"
        )
        validators = {
            "etag": r.headers.get("etag") if conditional else None,
            "modified": r.headers.get("last-modified") if conditional else None,
        }
        return items, validators

    def children(self, links, base):
        items = []
        for url in list(dict.fromkeys(links))[:LINK_LIMIT]:
            try:
                child = self.get(url, within=site(base))
                items.extend(self.parse(child, False))
            except (Manual, Failed, ValueError) as exc:
                self.warnings.append(str(exc))
        if not items and self.warnings:
            if all(
                "robots" in x or "restricted" in x or "excluded" in x
                for x in self.warnings
            ):
                raise Manual(self.warnings[0])
            raise Failed("No linked article readable. " + self.warnings[0])
        return items[:ITEM_LIMIT]

    def parse(self, r, root):
        data = r.body
        ct = r.headers.get("content-type", "").lower()
        url = r.url

        def mark(kind, method):
            if root:
                self.kind, self.method = kind, method

        if data.startswith(b"%PDF") or "application/pdf" in ct:
            mark("PDF", "PDF text")
            proc = subprocess.run(
                ["pdftotext", "-enc", "UTF-8", "-", "-"],
                input=data,
                timeout=18,
                capture_output=True,
            )
            if proc.returncode or not proc.stdout.strip():
                raise Manual("PDF has no accessible text layer.")
            body = proc.stdout.decode("utf8", "replace").strip()
            return [item(url, body.splitlines()[0], body)]
        if "json" in ct or data.strip().startswith((b"{", b"[")):
            mark("JSON", "JSON")
            return parse_json(data, url)
        if (
            "xml" in ct
            and "xhtml" not in ct
            or re.search(
                rb"<(?:rss|feed|rdf:RDF|urlset|sitemapindex)\b", data[:1024], re.I
            )
        ):
            tree = xml.fromstring(data)
            for n in tree.iter():
                n.tag = n.tag.rsplit("}", 1)[-1].lower()
            if tree.tag in ("urlset", "sitemapindex"):
                mark("Sitemap", "Sitemap")
                if not root:
                    return []
                links = []
                for n in tree.findall("./*/loc"):
                    try:
                        links.append(normalize(clean(n.text), url))
                    except ValueError:
                        continue
                if tree.tag == "sitemapindex":
                    # Limit sitemap indexes to one nested level and a shared article budget.
                    paths = []
                    for link in links[:3]:
                        doc = xml.fromstring(self.get(link, within=site(url)).body)
                        for loc in doc.findall("./{*}url/{*}loc"):
                            try:
                                paths.append(normalize(clean(loc.text), link))
                            except ValueError:
                                continue
                        if len(paths) >= LINK_LIMIT:
                            break
                    links = paths
                return self.children([u for u in links if site(u) == site(url)], url)
            if tree.tag not in ("rss", "feed", "rdf"):
                raise Failed("Unsupported XML format.")
            mark("Atom" if tree.tag == "feed" else "RSS", "Feed")
            return parse_feed(tree, url)
        if "text/plain" in ct:
            mark("Article", "HTTP")
            return [item(url, "", data.decode("utf8", "replace"))]
        mark("Article", "HTML")
        soup = BeautifulSoup(data, "html.parser")
        if restricted(soup):
            raise Manual("Page requires login or subscription.")
        rendered = False
        if needs_js(soup):
            mark("Article", "Browser")
            soup = BeautifulSoup(self.render(r), "html.parser")
            rendered = True
            if restricted(soup) or needs_js(soup):
                raise Manual("No public content after rendering.")
        if root and urlsplit(url).path == "/":
            for a in soup.select(
                'link[href][type*="rss"],link[href][type*="atom"],link[rel="sitemap"],a[href]'
            ):
                if a.name == "link" or re.search(
                    r"news|press|media.center|sitemap|/feed|\.rss",
                    a["href"] + " " + a.get_text(),
                    re.I,
                ):
                    self.offer(a["href"], url)
            for sm in self.robots(url).sitemaps:
                self.offer(sm, url)
            self.offer("/sitemap.xml", url)
        if root:
            links = article_links(soup, url)
            if links:
                mark("Listing", "Browser" if rendered else "HTML listing")
                return self.children(links, url)
        for n in soup.select("script,style,nav,footer,aside,noscript,form,template"):
            n.decompose()
        container = soup.find("article") or soup.find("main") or soup.body or soup
        title = soup.find("h1") or soup.title
        published = soup.select_one(
            'meta[property="article:published_time"],meta[name="date"],time[datetime]'
        )
        body = container.get_text(" ", strip=True)
        if not body:
            raise Manual("No public text available.")
        return [
            item(
                url,
                title.get_text(" ", strip=True) if title else "",
                body,
                (published.get("content") or published.get("datetime"))
                if published
                else None,
                soup.html.get("lang") if soup.html else None,
            )
        ]

    def render(self, r):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=shutil.which("chromium"),
                args=[
                    "--disable-dev-shm-usage",
                    "--disable-background-networking",
                    "--host-resolver-rules=MAP * ~NOTFOUND",
                ],
            )
            try:
                ctx = browser.new_context(
                    user_agent=AGENT, service_workers="block", accept_downloads=False
                )
                ctx.route_web_socket("**/*", lambda ws: ws.close())
                first = True

                def intercept(route):
                    nonlocal first
                    req = route.request
                    if first:
                        first = False
                        route.fulfill(
                            status=200,
                            body=r.body,
                            content_type="text/html; charset=utf-8",
                        )
                        return
                    if req.method != "GET" or req.resource_type not in (
                        "script",
                        "xhr",
                        "fetch",
                    ):
                        route.abort()
                        return
                    try:
                        sub = self.get(req.url, within=site(r.url))
                        route.fulfill(
                            status=200,
                            body=sub.body,
                            content_type=sub.headers.get(
                                "content-type", "application/octet-stream"
                            ),
                        )
                    except (Failed, Manual, ValueError):
                        route.abort()

                ctx.route("**/*", intercept)
                tab = ctx.new_page()
                tab.goto(r.url, wait_until="networkidle", timeout=30000)
                return tab.content()
            finally:
                browser.close()


def restricted(soup):
    return bool(
        soup.select_one(
            'input[type="password"],[data-paywall],.paywall,[itemprop="isAccessibleForFree"][content="false"]'
        )
        or re.search(
            r"(subscribe|sign in|log in) to (continue reading|read (the )?(full|this))|subscribers only",
            soup.get_text(" ", strip=True),
            re.I,
        )
        or re.search(r'"isAccessibleForFree"\s*:\s*"?false', str(soup), re.I)
    )


def needs_js(soup):
    content = soup.body or soup
    return bool(
        soup.script
        and len(clean(content.get_text(" ", strip=True))) < 80
        and not soup.select_one("article p,main p")
    )


def article_links(soup, url):
    if (
        soup.select_one('meta[property="article:published_time"]')
        or len(soup.select("article")) == 1
        and soup.select_one("article p")
    ):
        return []

    def collect(selector):
        out = []
        for a in soup.select(selector):
            href = a.get("href", "")
            if (
                not href
                or href.startswith("#")
                or a.find_parent(["nav", "footer", "aside", "header"])
            ):
                continue
            try:
                link = normalize(href, url)
            except ValueError:
                continue
            if (
                site(link) == site(url)
                and link != url
                and not re.search(
                    r"\.(css|png|jpg|gif|js|zip|svg)$", urlsplit(link).path, re.I
                )
            ):
                out.append(link)
        return list(dict.fromkeys(out))

    strong = collect(
        'article a[href],h2 a[href],h3 a[href],a[rel="bookmark"],.news a[href]'
    )
    if strong and (len(strong) > 1 or not soup.select_one("p")):
        return strong
    other = collect("a[href]")
    if len(other) >= 2 and (
        not soup.select_one("article") and len(soup.select("p")) < len(other)
    ):
        return other
    return []


def parse_feed(tree, url):
    records = []
    lang = tree.findtext("./channel/language") or tree.get(
        "{http://www.w3.org/XML/1998/namespace}lang"
    )
    for entry in (tree.findall(".//item") or tree.findall(".//entry"))[:ITEM_LIMIT]:

        def value(*names, node=entry):
            for name in names:
                found = node.find(name)
                if found is not None:
                    return "".join(found.itertext())
            return ""

        link = entry.find("link")
        try:
            href = (
                normalize((link.get("href") or link.text or "").strip(), url)
                if link is not None
                else url
            )
        except ValueError:
            href = url
        title = plain(value("title"))
        body = plain(value("encoded", "content", "description", "summary"))
        if title or body:
            records.append(
                item(
                    href,
                    title,
                    body,
                    value("pubdate", "published", "updated", "date"),
                    lang,
                )
            )
    return records


def parse_json(data, url):
    payload = json.loads(data)
    if isinstance(payload, dict):
        payload = next(
            (
                payload[k]
                for k in ("items", "articles", "results", "data", "entries")
                if isinstance(payload.get(k), list)
            ),
            [payload],
        )
    if not isinstance(payload, list):
        raise Failed("Expected JSON objects or an array.")
    records = []
    for row in payload[:ITEM_LIMIT]:
        if not isinstance(row, dict):
            continue
        title = row.get("title") or row.get("headline") or row.get("name")
        body = next(
            (
                row[k]
                for k in ("body", "text", "content", "description", "summary")
                if row.get(k)
            ),
            None,
        )
        if not body:
            body = json.dumps(row, ensure_ascii=False)
        try:
            href = normalize(str(row.get("url") or row.get("link") or url), url)
        except ValueError:
            href = url
        records.append(
            item(
                href,
                title,
                plain(body),
                row.get("published") or row.get("published_at") or row.get("date"),
                row.get("language"),
            )
        )
    return records
