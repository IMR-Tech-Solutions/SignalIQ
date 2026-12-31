"""Render only the approved, client-facing projection."""

from base64 import b64decode
from decimal import Decimal
from html import escape
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROPOSAL = [
    "Executive Summary",
    "Understanding of Client Requirement",
    "Research Objectives",
    "Scope",
    "Methodology",
    "Evaluation Framework",
    "Survey Design and Sampling Plan",
    "Key Deliverables",
    "Project Execution Plan",
    "Quality Assurance and Ethics",
    "Commercials and Payment Terms",
    "Why IMR",
    "Assumptions, Exclusions and Limitations",
    "Next Steps and Acceptance",
    "Contact Information",
]
PLAN = ["Understanding", "Proposed approach", "Deliverables", "Timeline", "Next step"]
DEFAULT = {
    "Proposal": PROPOSAL,
    "Plan": PLAN,
    "navy": "#1F3152",
    "blue": "#1C6495",
    "accent": "#2084BC",
    "tint": "#EEF3F8",
    "header": "IMR   /   RESEARCH & CONSULTING",
    "footer": "Confidential",
    "signatory": "Akshay Patil, CEO",
    "prepared": "Introspective Market Research",
    "format": "IMR/PROP/{year}/{client}/{study}-{number}",
    "guidance": {},
    "validity": 30,
}


def public(r):
    c = r["content"]
    t = c["theme"]
    sections = []
    for name in t[r["kind"]]:
        text = c["sections"][name]
        if name == "Commercials and Payment Terms" or (
            r["kind"] == "Plan" and name == "Next step" and c["fee"]
        ):
            if c.get("scope") and c["scope"] != text:
                text += "\nIncluded scope\n" + c["scope"]
            text += "\nTotal fee  INR " + c["fee"] + "\n"
            if c["gst"]:
                text += (
                    "GST  "
                    + c["gst"]
                    + "%   INR "
                    + str(round(Decimal(c["fee"]) * Decimal(c["gst"]) / 100, 2))
                    + "\n"
                )
            text += (
                "Payment milestones  "
                + " / ".join(x + "%" for x in c["schedule"].split(","))
                + f"\nValid for {t['validity']} days."
            )
            for opt in c["options"]:
                text += "\n" + opt["scope"] + "   INR " + opt["fee"]
        if (
            name in ("Assumptions, Exclusions and Limitations", "Next step")
            and c["questions"]
        ):
            text += "\nOpen questions\n" + c["questions"]
        if name == "Next Steps and Acceptance":
            text += "\n\nAccepted by _____________________    Date ______________"
        sections.append([name, text])
    if c.get("annex"):
        sections.append(["Annexure", c["annex"]])
    return {
        "title": c["title"],
        "company": c["company"],
        "letter": c["letter"],
        "theme": {
            k: t[k]
            for k in (
                "header",
                "footer",
                "navy",
                "tint",
                "blue",
                "accent",
                "prepared",
                "signatory",
                "logo",
            )
            if k in t
        },
        "sections": sections,
        "ref": r["ref"] + "   /   v" + str(r["version"]),
        "signature": c.get("signature") if r["approved_by"] else None,
        "kind": r["kind"],
        "timeline": c["timeline"],
        "figures": c["figures"],
        "options": c["options"],
    }


def picture(s):
    return BytesIO(b64decode(s.split(",")[-1]))


def export(r, fmt):
    x = public(r)
    t = x["theme"]
    out = BytesIO()
    if fmt == "word":
        doc = Document()

        def shade(parent, colour):
            fill = OxmlElement("w:shd")
            fill.set(qn("w:fill"), colour.lstrip("#"))
            parent.append(fill)

        header = doc.sections[0].header.paragraphs[0]
        shade(header._p.get_or_add_pPr(), t["navy"])
        h = header.add_run("  " + t["header"])
        h.font.color.rgb = RGBColor.from_string("FFFFFF")
        h.bold = True
        header.paragraph_format.line_spacing = Pt(22)
        doc.sections[0].footer.paragraphs[0].text = x["ref"] + "   " + t["footer"]
        footer = doc.sections[0].footer.paragraphs[0]
        footer.add_run("     /     ")
        page = OxmlElement("w:fldSimple")
        page.set(qn("w:instr"), "PAGE")
        footer._p.append(page)
        doc.styles["Heading 1"].font.color.rgb = RGBColor.from_string(t["navy"][1:])
        if t.get("logo"):
            doc.add_picture(picture(t["logo"]), width=Inches(1.6))
        doc.add_heading(x["title"], 0)
        doc.add_paragraph(
            "Prepared for "
            + x["company"]
            + "\nPrepared by "
            + t["prepared"]
            + "\n"
            + x["ref"]
            + "\nConfidential"
        )
        if x["kind"] == "Proposal":
            doc.add_page_break()
            doc.add_paragraph(x["letter"])
            if x["signature"]:
                doc.add_picture(picture(x["signature"]), width=Inches(1.4))
            doc.add_paragraph(t["signatory"])
            doc.add_page_break()
            doc.add_heading("Contents", 1)
            for i, (name, _) in enumerate(x["sections"], 1):
                doc.add_paragraph(str(i) + "   " + name)
        doc.add_page_break()
        for i, (name, body) in enumerate(x["sections"], 1):
            if name == "Commercials and Payment Terms":
                doc.add_page_break()
            doc.add_heading(str(i) + "   " + name, 1)
            doc.add_paragraph(body)
            if name == "Executive Summary":
                table = doc.add_table(rows=0, cols=2)
                for line in x["figures"].splitlines():
                    left, _, right = line.partition("|")
                    cells = table.add_row().cells
                    for cell, value in zip(cells, [left, right], strict=True):
                        cell.text = value.strip()
                        shade(cell._tc.get_or_add_tcPr(), t["tint"])
            if name == "Project Execution Plan":
                phases = [line.split("|") for line in x["timeline"].splitlines()]
                end = max(int(v[2]) for v in phases)
                width = min(end, 16)
                table = doc.add_table(rows=0, cols=width)
                for phase, start, stop in phases:
                    label = table.add_row().cells
                    title = label[0].merge(label[-1]) if width > 1 else label[0]
                    title.text = f"{phase.strip()}    /    Week {start.strip()} to {stop.strip()}"
                    cells = table.add_row().cells
                    for col, cell in enumerate(cells):
                        active = (int(start) - 1) * width < (col + 1) * end and int(
                            stop
                        ) * width > col * end
                        shade(
                            cell._tc.get_or_add_tcPr(),
                            t["accent"] if active else t["tint"],
                        )
                        cell.paragraphs[0].paragraph_format.line_spacing = Pt(7)
            if name == "Next Steps and Acceptance" and x["signature"]:
                doc.add_picture(picture(x["signature"]), width=Inches(1.4))
        doc.save(out)
        return out.getvalue()
    navy, blue, accent, tint = [
        colors.HexColor(t[k]) for k in ("navy", "blue", "accent", "tint")
    ]

    def para(s, size=11, color=navy, bold=False):
        return Paragraph(
            escape(s).replace("\n", "<br/>"),
            ParagraphStyle(
                "body",
                fontName="Helvetica-Bold" if bold else "Helvetica",
                fontSize=size,
                leading=size * 1.42,
                textColor=color,
                spaceAfter=12,
                keepWithNext=bold and size == 16,
            ),
        )

    def frame(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(navy)
        if doc.page == 1:
            canvas.rect(0, 0, *A4, fill=1, stroke=0)
            canvas.setFillColor(accent)
            canvas.rect(0, 0, 16, A4[1], fill=1, stroke=0)
        else:
            canvas.rect(0, 787, 596, 55, fill=1, stroke=0)
            canvas.setFillColor(colors.white)
            canvas.drawString(54, 808, t["header"])
            canvas.setFillColor(navy)
            canvas.setFont("Helvetica", 9)
            canvas.drawString(54, 32, x["ref"] + "    " + t["footer"])
            canvas.drawRightString(540, 32, str(doc.page))
        canvas.restoreState()

    def pic(v):
        return Image(
            picture(v), width=135, height=58, kind="proportional", hAlign="LEFT"
        )

    story = [Spacer(1, 48)]
    if t.get("logo"):
        story.append(pic(t["logo"]))
    story.extend(
        [
            para(x["kind"].upper(), 13, colors.white, True),
            Spacer(1, 62),
            para(x["title"], 30, colors.white, True),
            Spacer(1, 35),
            para(
                "Prepared for   "
                + x["company"]
                + "\nPrepared by   "
                + t["prepared"]
                + "\nReference   "
                + x["ref"],
                13,
                tint,
            ),
            para("Private and confidential", 10, colors.white),
            PageBreak(),
        ]
    )
    if x["kind"] == "Proposal":
        story.extend([para(x["company"], 19, blue, True), para(x["letter"])])
        if x["signature"]:
            story.append(pic(x["signature"]))
        story.extend(
            [para(t["signatory"]), PageBreak(), para("Contents", 25, navy, True)]
        )
        for i, (name, _) in enumerate(x["sections"], 1):
            story.append(para(f"{i:02}     {name}", 12, blue))
        story.append(PageBreak())
    for i, (name, body) in enumerate(x["sections"], 1):
        if name == "Commercials and Payment Terms":
            story.append(PageBreak())
        story.extend([para(f"{i:02}   {name}", 16, blue, True), para(body)])
        if name == "Executive Summary" and x["figures"]:
            rows = [
                [para(k, 10, blue, True), para(v, 10)]
                for line in x["figures"].splitlines()
                for k, _, v in [line.partition("|")]
            ]
            story.append(
                Table(
                    rows,
                    colWidths=[150, 310],
                    style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), tint)]),
                )
            )
        if name == "Project Execution Plan" and x["timeline"]:
            phases = [s.split("|") for s in x["timeline"].splitlines()]
            end = max(int(row[2]) for row in phases)
            for label, start, stop in phases:
                style = TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), tint),
                        ("BACKGROUND", (int(start) - 1, 0), (int(stop) - 1, 0), accent),
                    ]
                )
                story.extend(
                    [
                        para(f"{label}    /    Week {start} to {stop}", 10),
                        Table(
                            [[""] * end],
                            colWidths=[460 / end] * end,
                            rowHeights=10,
                            style=style,
                        ),
                        Spacer(1, 10),
                    ]
                )
        if name == "Next Steps and Acceptance" and x["signature"]:
            story.extend([pic(x["signature"]), para(t["signatory"])])
        story.append(Spacer(1, 10))
    SimpleDocTemplate(
        out, pagesize=A4, leftMargin=54, rightMargin=54, topMargin=82, bottomMargin=60
    ).build(story, onFirstPage=frame, onLaterPages=frame)
    return out.getvalue()
