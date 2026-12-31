"""Read bounded, non-executable project rows from text and Excel workbooks."""

import base64
import csv
import io
import posixpath
import re
from zipfile import BadZipFile, ZipFile

from defusedxml import ElementTree as xml
from fastapi import HTTPException

PERMISSIONS = ("Name the client", "Anonymise", "Do not reference")
HEADERS = {
    "title": ("title", "project title", "project", "study title"),
    "client": ("client", "client name", "company", "company name"),
    "country": ("country", "client country"),
    "year": ("year", "project year"),
    "service_id": ("service id",),
    "service_type": (
        "service",
        "service type",
        "service name",
        "service id or service type",
    ),
    "permission": ("permission", "naming permission", "client naming permission"),
}
ALIASES = {v: k for k, names in HEADERS.items() for v in names}


def permission(value):
    v = value.strip().lower()
    if v in ("name the client", "name client", "named", "name"):
        return PERMISSIONS[0]
    if v in ("anonymise", "anonymize", "anonymous", "anonymised", "anonymized"):
        return PERMISSIONS[1]
    if v in ("do not reference", "never", "no reference"):
        return PERMISSIONS[2]
    raise ValueError("Unknown naming permission")


def xlsx(data, selected=0, names=False):
    with ZipFile(io.BytesIO(data)) as z:
        if (
            len(z.infolist()) > 2500
            or sum(x.file_size for x in z.infolist()) > 32_000_000
        ):
            raise ValueError

        def read(name):
            return xml.fromstring(z.read(name))

        sheets = read("xl/workbook.xml").findall("./{*}sheets/{*}sheet")
        visible = [x for x in sheets if x.get("state", "visible") == "visible"]
        if names:
            yield from (x.get("name") for x in visible)
            return
        sheet = visible[selected]
        rid = next(v for k, v in sheet.attrib.items() if k.endswith("}id"))
        rel = next(x for x in read("xl/_rels/workbook.xml.rels") if x.get("Id") == rid)
        path = posixpath.normpath(posixpath.join("xl", rel.get("Target", ""))).lstrip(
            "/"
        )
        if not path.startswith("xl/worksheets/") or rel.get("TargetMode") == "External":
            raise ValueError

        def texts(x):
            return "".join(t.text or "" for t in x.iterfind(".//{*}t"))

        strings = (
            [texts(x) for x in read("xl/sharedStrings.xml")]
            if "xl/sharedStrings.xml" in z.namelist()
            else []
        )
        for n, row in enumerate(read(path).findall("./{*}sheetData/{*}row"), 1):
            values = []
            for c in row.findall("./{*}c"):
                ref = c.get("r", "")
                idx = 0
                for letter in re.match("[A-Z]*", ref).group():
                    idx = idx * 26 + ord(letter) - 64
                idx = idx or len(values) + 1
                if idx > 128:
                    raise ValueError
                if c.find("./{*}f") is not None:
                    raise HTTPException(
                        422, "Use values only. The worksheet contains a formula."
                    )
                typ = c.get("t")
                val = c.findtext("./{*}v") or ""
                if typ == "s":
                    if not val.isdigit():
                        raise ValueError
                    val = strings[int(val)]
                elif typ == "inlineStr":
                    val = texts(c)
                elif typ == "e":
                    raise ValueError
                values.extend([""] * (idx - len(values)))
                values[idx - 1] = val
            yield int(row.get("r", n)), values


def records(d):
    try:
        if bool(d.content) == bool(d.text):
            raise ValueError
        if d.content:
            data = base64.b64decode(d.content, validate=True)
            if len(data) > 8388608:
                raise ValueError
            if d.filename.lower().endswith(".xlsx"):
                rows = xlsx(data)
            elif d.filename.lower().endswith(".csv"):
                rows = textrows(data.decode("utf-8-sig"))
            else:
                raise ValueError
        else:
            rows = textrows(d.text.lstrip("\ufeff"))
        cols = None
        result = []
        for n, row in rows:
            values = [v.strip() for v in row]
            if not any(values):
                continue
            if cols is None:
                mapped = [ALIASES.get(re.sub(r"[_-]+", " ", v.lower())) for v in values]
                if sum(k in mapped for k in ("title", "client", "country")) >= 2:
                    if not all(
                        k in mapped for k in ("title", "client", "country")
                    ) or any(mapped.count(k) > 1 for k in HEADERS):
                        raise HTTPException(
                            422,
                            "Include one project title, client name and client country column.",
                        )
                    cols = mapped
                    continue
                cols = [
                    "title",
                    "client",
                    "country",
                    "year",
                    "service_type",
                    "permission",
                ]
            if len(result) >= 2000:
                raise HTTPException(
                    422, "Split this file into batches of up to 2,000 projects."
                )
            values += [""] * max(0, len(cols) - len(values))
            data = {k: v for k, v in zip(cols, values, strict=False) if k}
            if any(v for k, v in zip(cols, values, strict=False) if not k):
                data["error"] = "Unrecognized column. Check the header before import."
            if any(values[len(cols) :]):
                data["error"] = "Extra columns. Check the header."
            if any(len(v) > 800 or "\x00" in v for v in values):
                data = {"error": "Invalid or oversized cell."}
            result.append({"row": n, **data})
        if not result:
            raise HTTPException(422, "No project rows found.")
        return result
    except HTTPException:
        raise
    except (
        BadZipFile,
        ValueError,
        StopIteration,
        IndexError,
        KeyError,
        TypeError,
        csv.Error,
        xml.ParseError,
        RuntimeError,
        OverflowError,
    ):
        raise HTTPException(
            422, "Choose a readable .xlsx or UTF-8 CSV file, or paste delimited lines."
        ) from None


def textrows(text):
    first = next((x for x in text.splitlines() if x.strip()), "")
    delimiter = next((x for x in ("\t", "|", ";", ",") if first.count(x) >= 2), ",")
    reader = csv.reader(
        io.StringIO(text), delimiter=delimiter, strict=True, skipinitialspace=True
    )
    for row in reader:
        yield reader.line_num, row
