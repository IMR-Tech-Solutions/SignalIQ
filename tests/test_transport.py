"""Exercise the protocol boundary with local substitutes. No external accounts."""

import smtplib
from email.message import EmailMessage
from urllib.parse import parse_qs, urlsplit

import mail_transport as transport
import pytest

ADDRESS = "user@example.com"
SERVERS = {
    "smtp": "smtp.example.com",
    "port": 587,
    "imap": "imap.example.com",
    "password": "fixture",
}


def test_microsoft(monkeypatch):
    monkeypatch.setenv("MICROSOFT_MAIL_CLIENT_ID", "example-client-id")
    monkeypatch.setenv("MICROSOFT_MAIL_CLIENT_SECRET", "example-client-secret")
    monkeypatch.setenv("MAIL_ORIGIN", "https://example.com")
    url = transport.authorization("Microsoft", ADDRESS, "state", "verifier")
    parsed = urlsplit(url)
    assert (
        parsed.hostname == "login.microsoftonline.com"
        and "example-client-secret" not in url
    )
    q = parse_qs(parsed.query)
    assert "SMTP.Send" in q["scope"][0] and "IMAP.AccessAsUser.All" in q["scope"][0]
    assert q["redirect_uri"] == ["https://example.com/api/mail/callback"]

    def token(provider, **kw):
        assert provider == "Microsoft"
        return {
            "access_token": "access",
            "refresh_token": "second"
            if kw["grant_type"] == "refresh_token"
            else "first",
        }

    monkeypatch.setattr(transport, "tokens", token)
    cfg, access = transport.authorize("Microsoft", "example", "verifier")
    assert cfg["refresh"] == "first" and cfg["imap"] == "outlook.office365.com"
    assert transport.access("Microsoft", cfg) == access and cfg["refresh"] == "second"


def test_submission(monkeypatch):
    calls = []

    class Client:
        def __init__(self, host, port, timeout):
            assert host == SERVERS["smtp"] and port == 587

        def starttls(self, context):
            assert context.check_hostname
            calls.append("tls")

        def ehlo(self):
            calls.append("ehlo")

        def auth(self, kind, callback):
            assert kind == "XOAUTH2" and callback() == transport.proof(
                ADDRESS, "access"
            )
            calls.append("auth")

        def send_message(self, msg):
            calls.append("sent")
            assert (
                msg["In-Reply-To"] == "<2@example.com>"
                and msg["References"] == "<1@example.com> <2@example.com>"
            )

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(transport, "Submission", Client)
    msg = transport.mail(
        ADDRESS,
        ADDRESS,
        "contact@example.org",
        "<3@example.com>",
        "Re: Subject",
        "Body",
        ["<1@example.com>", "<2@example.com>"],
    )
    assert transport.submit(ADDRESS, SERVERS, "access", msg) == "Sent"
    assert calls == ["tls", "ehlo", "auth", "sent", "closed"]

    def fail(*_):
        raise smtplib.SMTPRecipientsRefused(
            {"contact@example.org": (550, b"5.1.1 No such user")}
        )

    monkeypatch.setattr(Client, "send_message", fail)
    assert transport.submit(ADDRESS, SERVERS, "access", msg) == "Bounced"


def test_inbox(monkeypatch):
    raw = EmailMessage()
    raw["From"] = "contact@example.org"
    raw["In-Reply-To"] = "<2@example.com>"
    raw.set_content("Please remove me from your list")
    fetched = []

    class Client:
        def __init__(self, host, port, ssl_context, timeout):
            assert (
                host == SERVERS["imap"] and port == 993 and ssl_context.check_hostname
            )

        def login(self, address, password):
            assert address == ADDRESS and password == "fixture"

        def select(self, name, readonly):
            assert name == "INBOX" and readonly
            return ("OK", [])

        def response(self, name):
            return name, [b"18" if name == "UIDVALIDITY" else b"10"]

        def uid(self, action, *args):
            if action == "search":
                assert args == (None, "UID", "8:9")
                return "OK", [b"8 9"]
            uid, query = args
            assert "BODY.PEEK" in query
            if "HEADER.FIELDS" in query:
                return "OK", [
                    (None, b"In-Reply-To: <2@example.com>" if uid == "9" else b"")
                ]
            fetched.append(uid)
            return "OK", [(None, raw.as_bytes())]

        def logout(self):
            pass

    monkeypatch.setattr(transport, "Inbox", Client)
    threads = {"<2@example.com>": {"id": "one", "recipient": "contact@example.org"}}
    events, cursor, caught = transport.scan(ADDRESS, SERVERS, None, 18, 7, threads)
    assert caught and cursor == 9 and fetched == ["9"]
    assert events[0]["kind"] == "Opted out" and events[0]["uid"] == "18:9"
    with pytest.raises(transport.MailError):
        transport.scan(ADDRESS, SERVERS, None, 17, 7, threads)
