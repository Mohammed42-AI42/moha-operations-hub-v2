#!/usr/bin/env python3
"""Build a reviewable SAIP source-code PDF from a clean MOHA Git checkout.

Usage:
  pip install reportlab
  python tools/export_saip_source_pdf.py

The script includes first-party Python and JavaScript source files only.
It deliberately excludes HTML, CSS, databases, secrets, caches, vendored code,
and runtime data. Confirm with SAIP whether JavaScript belongs in the same
software filing as the Python backend before submitting.
"""
from pathlib import Path
import subprocess
from datetime import date
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Preformatted
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "MOHA_Source_Code_for_SAIP_REVIEW.pdf"
OWNER = "Mohammed Ayed Alharthi (محمد عايض الحارثي)"
BRANCH = "feature/multi-assignee-release"
ALLOWED = {".py", ".js"}
EXCLUDED_PARTS = {"tests", "__pycache__", ".venv", "venv", "node_modules", "vendor", "dist", "build"}

def tracked_files():
    try:
        raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        paths = [ROOT / x.decode("utf-8") for x in raw.split(b"\\0") if x]
    except Exception:
        paths = [p for p in ROOT.rglob("*") if p.is_file()]
    selected = []
    for p in paths:
        rel = p.relative_to(ROOT)
        if p.suffix.lower() not in ALLOWED or any(part in EXCLUDED_PARTS for part in rel.parts):
            continue
        if any(part.startswith(".") for part in rel.parts):
            continue
        selected.append(p)
    return sorted(selected)

def main():
    files = tracked_files()
    if not files:
        raise SystemExit("No tracked Python/JavaScript source files found.")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Cover", parent=styles["Title"], alignment=TA_CENTER, fontSize=18, leading=24, spaceAfter=12))
    styles.add(ParagraphStyle(name="Meta", parent=styles["Normal"], alignment=TA_CENTER, fontSize=9, leading=14))
    styles.add(ParagraphStyle(name="File", parent=styles["Heading2"], fontSize=10, leading=13, spaceBefore=8, spaceAfter=5))
    styles.add(ParagraphStyle(name="CodeSmall", fontName="Courier", fontSize=6.2, leading=7.3, leftIndent=0, rightIndent=0))
    story = [
        Paragraph("MOHA — Source Code Deposit Copy", styles["Cover"]),
        Paragraph("SAIP REVIEW COPY — NOT A REGISTRATION CERTIFICATE", styles["Meta"]),
        Spacer(1, 8),
        Paragraph("Claimant / project owner as declared: " + escape(OWNER), styles["Meta"]),
        Paragraph("Branch: " + escape(BRANCH), styles["Meta"]),
        Paragraph("Generated: " + date.today().isoformat(), styles["Meta"]),
        Spacer(1, 10),
        Paragraph("This PDF contains tracked first-party Python and JavaScript source files selected from the repository. HTML/CSS, database contents, secrets, runtime files, tests and third-party/vendor code are excluded. Confirm the appropriate filing classification and source-language scope with SAIP before submission.", styles["BodyText"]),
        PageBreak(),
        Paragraph("Source file index", styles["Heading1"])
    ]
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        story.append(Paragraph(escape(rel), styles["BodyText"]))
    story.append(PageBreak())
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        story.append(Paragraph(escape(rel), styles["File"]))
        try:
            src = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            src = p.read_text(encoding="utf-8-sig", errors="replace")
        # Escape source as literal preformatted text; preserve line breaks.
        story.append(Preformatted(src, styles["CodeSmall"], maxLineLength=120))
        story.append(Spacer(1, 4))
    SimpleDocTemplate(str(OUT), pagesize=A4, rightMargin=14*mm, leftMargin=14*mm, topMargin=13*mm, bottomMargin=13*mm).build(story)
    print(f"Created: {OUT}")
    print(f"Included source files: {len(files)}")

if __name__ == "__main__":
    main()
