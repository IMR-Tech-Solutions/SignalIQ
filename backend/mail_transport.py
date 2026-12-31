"""Mail provider boundary. All connections require authenticated TLS."""

import base64
import hashlib
import imaplib
import ipaddress
import json
import os
import re
import smtplib
import socket
import ssl
from contextlib import contextmanager
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formatdate, parseaddr
from urllib.parse import urlencode, urlsplit

import dns.resolver
import urllib3
from bs4 import BeautifulSoup

OAUTH = {
    "Gmail": (
        "GOOGLE",
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://mail.google.com/",
        "smtp.gmail.com",
        "imap.gmail.com",
    ),
    "Microsoft": (
        "MICROSOFT",
        "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "offline_access https://outlook.office.com/IMAP.AccessAsUser.All https://outlook.office.com/SMTP.Send",
        "smtp.office365.com",
        "outlook.office365.com",
    ),
}


class MailError(Exception):
    pass


def oauth_config(provider):
    prefix, auth, token, scopes, smtp, imap = OAUTH[provider]
    base = os.getenv("MAIL_ORIGIN", "").rstrip("/")
    p = urlsplit(base)
    client = os.getenv(prefix + "_MAIL_CLIENT_ID")
    secret = os.getenv(prefix + "_MAIL_CLIENT_SECRET")
    if (
        not client
        or not secret
        or not (
            p.scheme == "https"
            or (p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1"))
        )
        or not p.hostname
        or p.username
        or p.password
        or p.query
        or p.fragment
        or p.path
    ):
        return None
    return {
        "client_id": client,
        "client_secret": secret,
        "redirect_uri": base + "/api/mail/callback",
    }


def authorization(provider, email, state, verifier):
    config = oauth_config(provider)
    if not config:
        raise MailError
    params = {
        "client_id": config["client_id"],
        "redirect_uri": config["redirect_uri"],
        "response_type": "code",
        "scope": OAUTH[provider][3],
        "state": state,
        "login_hint": email,
        "prompt": "consent",
        "code_challenge_method": "S256",
        "code_challenge": base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()
        )
        .decode()
        .rstrip("="),
    }
    if provider == "Gmail":
        params["access_type"] = "offline"
    return OAUTH[provider][1] + "?" + urlencode(params)


def tokens(provider, **fields):
    cfg = oauth_config(provider)
    if not cfg:
        raise MailError
    pool = urllib3.PoolManager()
    try:
        r = pool.request(
            "POST",
            OAUTH[provider][2],
            body=urlencode({**cfg, **fields}),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            redirect=False,
            retries=False,
            timeout=12,
        )
        if r.status != 200:
            raise MailError
        data = json.loads(r.data)
        if not data.get("access_token"):
            raise MailError
        return data
    finally:
        pool.clear()


def authorize(provider, code, verifier):
    result = tokens(
        provider, grant_type="authorization_code", code=code, code_verifier=verifier
    )
    if not result.get("refresh_token"):
        raise MailError
    return {
        "smtp": OAUTH[provider][4],
        "imap": OAUTH[provider][5],
        "port": 587,
        "refresh": result["refresh_token"],
    }, result["access_token"]


def access(provider, config):
    if provider == "SMTP":
        return None
    data = tokens(provider, grant_type="refresh_token", refresh_token=config["refresh"])
    config["refresh"] = data.get("refresh_token") or config["refresh"]
    return data["access_token"]


def public_socket(host, port, timeout):
    records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for _, _, _, _, addr in records:
        ip = ipaddress.ip_address(addr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise MailError
    for _, _, _, _, addr in records:
        try:
            return socket.create_connection((addr[0], port), timeout)
        except OSError:
            continue
    raise MailError


class Submission(smtplib.SMTP):
    def _get_socket(self, host, port, timeout):
        raw = public_socket(host, port, timeout)
        if port == 465:
            return ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        return raw


class Inbox(imaplib.IMAP4_SSL):
    def _create_socket(self, timeout):
        return self.ssl_context.wrap_socket(
            public_socket(self.host, self.port, timeout), server_hostname=self.host
        )


def proof(address, token):
    return f"user={address}\x01auth=Bearer {token}\x01\x01"


@contextmanager
def outgoing(address, cfg, token):
    client = Submission(cfg["smtp"], cfg["port"], timeout=15)
    try:
        if cfg["port"] == 587:
            client.starttls(context=ssl.create_default_context())
        client.ehlo()
        if token:
            client.auth(
                "XOAUTH2",
                lambda challenge=None: (
                    proof(address, token) if challenge is None else ""
                ),
            )
        else:
            client.login(address, cfg["password"])
        yield client
    finally:
        client.close()


@contextmanager
def incoming(address, cfg, token):
    client = Inbox(
        cfg["imap"], 993, ssl_context=ssl.create_default_context(), timeout=15
    )
    try:
        if token:
            client.authenticate(
                "XOAUTH2",
                lambda challenge: b"" if challenge else proof(address, token).encode(),
            )
        else:
            client.login(address, cfg["password"])
        if client.select("INBOX", readonly=True)[0] != "OK":
            raise MailError
        validity = int(client.response("UIDVALIDITY")[1][0])
        cursor = int(client.response("UIDNEXT")[1][0]) - 1
        yield client, validity, cursor
    finally:
        try:
            client.logout()
        except Exception:
            pass


def verify(address, cfg, token):
    with (
        outgoing(address, cfg, token),
        incoming(address, cfg, token) as (_, valid, cursor),
    ):
        return valid, cursor


def records(address, selector):
    domain = address.split("@")[1]

    def txt(name):
        try:
            return [
                b"".join(x.strings).decode("ascii").lower().strip()
                for x in dns.resolver.resolve(name, "TXT", lifetime=4)
            ]
        except Exception:
            return []

    spf = [v for v in txt(domain) if v.startswith("v=spf1 ")]
    dkim = txt(selector + "._domainkey." + domain)
    dmarc = txt("_dmarc." + domain)
    return {
        "SPF": len(spf) == 1 and not re.search(r"(?:^|\s)\+?all(?:\s|$)", spf[0]),
        "DKIM": any(re.search(r"(?:^|;)\s*p\s*=\s*[a-z0-9+/]+", v) for v in dkim),
        "DMARC": any(
            v.startswith("v=dmarc1;")
            and re.search(r";\s*p\s*=\s*(none|quarantine|reject)(;|$)", v)
            for v in dmarc
        ),
    }


def mail(address, reply_to, to, mid, subject, body, prior):
    m = EmailMessage(policy=policy.SMTP)
    m["From"] = address
    m["To"] = to
    m["Reply-To"] = reply_to
    m["Subject"] = subject
    m["Date"] = formatdate(localtime=False)
    m["Message-ID"] = mid
    if prior:
        m["In-Reply-To"] = prior[-1]
        m["References"] = " ".join(prior)
    m.set_content(body, charset="utf-8")
    return m


def submit(address, cfg, token, msg):
    try:
        with outgoing(address, cfg, token) as client:
            client.send_message(msg)
        return "Sent"
    except smtplib.SMTPRecipientsRefused as exc:
        code, reason = next(iter(exc.recipients.values()))
        if code in (550, 551, 553) and (
            b"5.1." in reason or b"unknown" in reason.lower()
        ):
            return "Bounced"
        return "Rejected"
    except (smtplib.SMTPResponseException, smtplib.SMTPNotSupportedError):
        return "Rejected"
    except Exception:
        # The server may already have accepted DATA. Never retry an uncertain send.
        return "Unknown"


def excerpt(msg):
    part = msg.get_body(preferencelist=("plain", "html"))
    if not part:
        return ""
    body = part.get_content()
    if part.get_content_type() == "text/html":
        soup = BeautifulSoup(body, "html.parser")
        for el in soup.select("blockquote,.gmail_quote,.yahoo_quoted,#divRplyFwdMsg"):
            el.decompose()
        body = soup.get_text("\n")
    body = re.split(
        r"(?im)^\s*(?:>|on .+wrote:|from:\s|-----original message-----)",
        body,
        maxsplit=1,
    )[0]
    return body.replace("\x00", "").strip()[:100000]


def classify(raw, threads):
    """Match by RFC message identifiers, including the original in delivery reports."""
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    sender = parseaddr(str(msg.get("From", "")))[1].lower()
    refs = " ".join(str(msg.get(k, "")) for k in ("References", "In-Reply-To"))
    report = (
        msg.get_content_type() == "multipart/report"
        and msg.get_param("report-type") == "delivery-status"
    )
    if report:
        refs += " " + " ".join(
            str(p.get(k, ""))
            for p in msg.walk()
            for k in ("Message-ID", "Original-Message-ID")
        )
        refs += " " + " ".join(
            re.findall(
                r"(?im)^Message-ID:\s*(<[^>\r\n]+>)", raw.decode("ascii", "ignore")
            )
        )
    match = next(
        (
            threads[key]
            for key in reversed(re.findall(r"<[^<>\s]+>", refs))
            if key in threads
        ),
        None,
    )
    if not match:
        return None
    kind = "Reply"
    text = excerpt(msg)
    if report:
        kind = "Delivery notice"
        for part in msg.walk():
            recipient = (
                str(part.get("Final-Recipient", "")).split(";")[-1].strip().lower()
            )
            if (
                recipient == match["recipient"]
                and str(part.get("Action", "")).lower() == "failed"
                and str(part.get("Status", "")).startswith("5.")
            ):
                kind = "Bounced"
    elif sender == match["recipient"] and re.search(
        r"\b(unsubscribe|opt[ -]?out|remove me|stop (?:emailing|contacting|sending)|do not (?:contact|email)|don['’]t (?:contact|email)|no (?:more|further) emails)\b|^stop[.!\s]*$",
        text,
        re.I,
    ):
        kind = "Opted out"
    return {"id": match["id"], "kind": kind, "address": sender, "text": text}


def scan(address, cfg, token, validity, cursor, threads):
    with incoming(address, cfg, token) as (client, valid, end):
        if valid != validity or end < cursor:
            raise MailError
        if end == cursor:
            return [], cursor, True
        ok, ids = client.uid("search", None, "UID", f"{cursor + 1}:{end}")
        if ok != "OK":
            raise MailError
        ids = [int(i) for i in ids[0].split() if cursor < int(i) <= end]
        events = []
        # Fetch headers first. Read bounded content only for linked mail or delivery reports.
        for uid in ids[:50]:

            def fetch(part, uid=uid):
                status, items = client.uid("fetch", str(uid), part)
                if status != "OK":
                    raise MailError
                return next(item[1] for item in items if isinstance(item, tuple))

            headers = fetch(
                "(BODY.PEEK[HEADER.FIELDS (REFERENCES IN-REPLY-TO CONTENT-TYPE)])"
            )
            if b"delivery-status" not in headers.lower() and not any(
                mid.decode() in threads for mid in re.findall(rb"<[^<>\s]+>", headers)
            ):
                continue
            raw = fetch("(BODY.PEEK[]<0.524288>)")
            hit = classify(raw, threads)
            if hit:
                events.append({**hit, "uid": f"{valid}:{uid}"})
        return events, ids[49] if len(ids) > 50 else end, len(ids) <= 50
