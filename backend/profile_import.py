"""Bounded local document extraction. No imported text is published by this worker."""

import io
import json
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from db import audit, connection, imr
from defusedxml import ElementTree as xml
from fetcher import Failed, Manual, Reader, clean, needs_js, restricted

FIELDS = json.loads(Path(__file__).with_name("profile_fields.json").read_text())


def web_text(soup, url):
    """Keep headings attached to service descriptions, dropping unrelated navigation."""
    from urllib.parse import urlsplit

    main = soup.main or soup
    page = urlsplit(url).path.strip("/")
    cards = []
    if page in ("services", "solutions", "our-services"):
        for card in main.select("article"):
            heading = card.select_one("h2,h3,h4")
            description = card.find("p")
            if heading and description:
                cards.append(
                    "Service: "
                    + clean(heading.get_text(" ", strip=True))
                    + " — "
                    + clean(description.get_text(" ", strip=True))
                )
        if cards:
            return "\n".join(cards)[:450000]
    if soup.main and page in ("", "our-company", "about-us"):
        paragraphs = []
        for para in main.select("p"):
            line = clean(para.get_text(" ", strip=True))
            if line.lower().startswith(
                ("discover ", "explore ", "subscribe ", "global fieldwork,")
            ):
                continue
            if len(line) < 80 or para.find_parent("article"):
                continue
            if any(
                word in line.casefold()
                for word in ["we ", "our ", "introspective market research", "imr "]
            ):
                paragraphs.append("Short description: " + line)
        if paragraphs:
            return "\n".join(paragraphs[:10])[:450000]
    return "\n".join(
        clean(n.get_text(" ", strip=True))
        for n in main.select("title,h1,h2,h3,h4,p,li,td,dt,dd,address")
        if n.get_text(strip=True)
    )[:450000]


def extract(title, body, url, gate):
    if url:
        reader = Reader(gate)
        response = reader.get(url)
        body = response.body
        if not body.startswith(b"%PDF"):
            soup = BeautifulSoup(body, "html.parser")
            if restricted(soup):
                raise Manual("Page is restricted.")
            if needs_js(soup):
                soup = BeautifulSoup(reader.render(response), "html.parser")
                if restricted(soup):
                    raise Manual("Page is restricted.")
            for tag in soup.select(
                "nav,header,footer,script,style,form,aside,template"
            ):
                tag.decompose()
            return web_text(soup, url)
    if body.startswith(b"%PDF"):
        p = subprocess.run(
            ["pdftotext", "-layout", "-", "-"],
            input=body,
            timeout=20,
            capture_output=True,
        )
        if p.returncode:
            raise ValueError("Unreadable PDF.")
        return p.stdout.decode(errors="replace")[:450000]
    with ZipFile(io.BytesIO(body)) as archive:
        if (
            len(archive.infolist()) > 3000
            or sum(x.file_size for x in archive.infolist()) > 40000000
        ):
            raise ValueError("Office file too large")
        names = [
            p
            for p in archive.namelist()
            if re.fullmatch(r"word/document.xml|ppt/slides/slide\d+.xml", p)
        ]
        lines = []
        for name in sorted(names, key=lambda k: (len(k), k)):
            doc = xml.fromstring(archive.read(name))
            for p in doc.iter():
                if p.tag.endswith("}p"):
                    lines.append(
                        "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
                    )
        return "\n".join(lines)[:450000]


def propose(text):
    labels = {
        field.casefold(): (sec, field)
        for sec, fields in FIELDS.items()
        for field in fields
    }
    labels.update(
        {
            "service": ("Services", "One-line description"),
            "services": ("Services", "One-line description"),
            "company": ("Identity", "Legal name"),
            "about us": ("About", "Short description"),
            "founded": ("Identity", "Founding year"),
        }
    )
    seen = set()
    heading = ""
    for raw in text.splitlines():
        line = clean(raw)
        if not line or line.casefold() in seen:
            continue
        if len(seen) >= 350:
            break
        seen.add(line.casefold())
        key, _, val = line.partition(":")
        k = key.strip().lower()
        if (
            k
            in (
                "our services",
                "services",
                "what we do",
                "our solutions",
                "capabilities",
                "about us",
                "industries",
            )
            and not val
        ):
            heading = k
            continue
        sec, field = labels.get(k, ("Documents", "Notes"))
        if sec == "Documents" and field == "Notes":
            if re.search(r"\b(founded|established) in \d{4}", line, re.I):
                sec, field = "Identity", "Founding year"
            elif re.search(
                r"\b(we provide|we offer|our service|consulting services|research services)\b",
                line,
                re.I,
            ) or heading in ("our services", "services", "what we do", "our solutions"):
                sec, field = "Services", "One-line description"
            elif heading == "industries":
                sec, field = "Industries", "Industry"
            elif heading == "about us" or len(line) > 90:
                sec, field = "About", "Short description"
            elif re.search(r"\b(pvt\.? ltd|private limited)\b", line, re.I):
                sec, field = "Identity", "Legal name"
            elif "@" in line:
                sec, field = "Identity", "Contact block"
        excerpt = val.strip() if k in labels and val.strip() else line
        yield sec, field, excerpt[:6000]


def process_source(db, gate):
    imr(db)
    r = db.execute(
        "SELECT * FROM tenant.profile_source WHERE status='Queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED"
    ).fetchone()
    if not r:
        return False
    audit(db, r["uploaded_by"] or "profile-seed", "Prepare profile proposals")
    try:
        text = extract(r["title"], r["payload"], r["url"], gate).replace(chr(0), "")
        items = list(propose(text))
        if not items:
            raise ValueError("No text")
    except Exception as e:
        msg = (
            str(e)[:250]
            if isinstance(e, (Manual, Failed))
            else "No readable text. Use a public page or a text-based PDF, DOCX or PPTX."
        )
        db.execute(
            "UPDATE tenant.profile_source SET status='Failed',problem=%s WHERE id=%s",
            (msg, r["id"]),
        )
        return True
    for section, field, excerpt in items:
        db.execute(
            "INSERT INTO tenant.profile_candidate(source_id,section,field,excerpt) VALUES(%s,%s,%s,%s)",
            (r["id"], section, field, excerpt),
        )
    db.execute(
        "UPDATE tenant.profile_source SET status='Ready',extracted=%s WHERE id=%s",
        (text, r["id"]),
    )
    return True


def work(gate):
    with connection() as db:
        process_source(db, gate)
