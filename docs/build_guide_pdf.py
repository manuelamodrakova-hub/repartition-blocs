"""Produit docs/GUIDE_UTILISATEUR.pdf à partir de docs/GUIDE_UTILISATEUR.md.

Usage (depuis la racine du dépôt, reportlab n'est pas une dépendance du projet) :

    uv run --with reportlab python docs/build_guide_pdf.py

Le convertisseur couvre le sous-ensemble de Markdown utilisé par le guide : titres, paragraphes, listes à puces
et numérotées, tableaux, citations, filets horizontaux, gras / italique / code / liens. Polices : Arial et
Consolas si elles sont installées (Windows), sinon Helvetica / Courier (certains symboles manquent alors).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "GUIDE_UTILISATEUR.md"
OUT = ROOT / "docs" / "GUIDE_UTILISATEUR.pdf"
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "repartition" / "__init__.py").read_text("utf-8")).group(1)

BLUE = colors.HexColor("#1b64be")
INK = colors.HexColor("#191919")
GREY = colors.HexColor("#666666")
LIGHT = colors.HexColor("#eaf1fb")
BORDER = colors.HexColor("#d5dbe3")

# Caractères absents des polices usuelles : remplacés par un équivalent lisible.
SUBSTITUTIONS = {"✕": "×", "🔒 ": "Confidentialité — ", "🔒": "Confidentialité —"}


# ------------------------------------------------------------------------------------------ polices
def register_fonts() -> tuple[str, str, str, str]:
    """(normal, gras, italique, code) : Arial + Consolas si disponibles, sinon les polices de base."""
    fonts = Path(r"C:\Windows\Fonts")
    try:
        pdfmetrics.registerFont(TTFont("Arial", str(fonts / "arial.ttf")))
        pdfmetrics.registerFont(TTFont("Arial-Bold", str(fonts / "arialbd.ttf")))
        pdfmetrics.registerFont(TTFont("Arial-Italic", str(fonts / "ariali.ttf")))
        pdfmetrics.registerFont(TTFont("Arial-BoldItalic", str(fonts / "arialbi.ttf")))
        pdfmetrics.registerFont(TTFont("Consolas", str(fonts / "consola.ttf")))
        from reportlab.pdfbase.pdfmetrics import registerFontFamily
        registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic",
                           boldItalic="Arial-BoldItalic")
        return "Arial", "Arial-Bold", "Arial-Italic", "Consolas"
    except Exception:                                   # polices absentes (autre système)
        print("Arial/Consolas introuvables : polices de base (certains symboles peuvent manquer).")
        return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Courier"


NORMAL, BOLD, ITALIC, CODE = register_fonts()

S = {
    "title": ParagraphStyle("title", fontName=BOLD, fontSize=22, leading=27, textColor=INK, spaceAfter=4),
    "subtitle": ParagraphStyle("subtitle", fontName=NORMAL, fontSize=10.5, leading=14, textColor=GREY, spaceAfter=14),
    "h2": ParagraphStyle("h2", fontName=BOLD, fontSize=14.5, leading=18, textColor=BLUE, spaceBefore=16, spaceAfter=6),
    "h3": ParagraphStyle("h3", fontName=BOLD, fontSize=11.5, leading=15, textColor=INK, spaceBefore=10, spaceAfter=4),
    "body": ParagraphStyle("body", fontName=NORMAL, fontSize=10, leading=14, textColor=INK, spaceAfter=6,
                           alignment=TA_LEFT),
    "bullet": ParagraphStyle("bullet", fontName=NORMAL, fontSize=10, leading=14, textColor=INK, leftIndent=16,
                             bulletIndent=4, spaceAfter=3),
    "quote": ParagraphStyle("quote", fontName=ITALIC, fontSize=9.5, leading=13.5, textColor=GREY, leftIndent=12,
                            borderPadding=(4, 6, 4, 6), spaceBefore=2, spaceAfter=8),
    "cell": ParagraphStyle("cell", fontName=NORMAL, fontSize=9, leading=12, textColor=INK),
    "cellhead": ParagraphStyle("cellhead", fontName=BOLD, fontSize=9, leading=12, textColor=INK),
}


# ------------------------------------------------------------------------------------------ inline
def inline(text: str) -> str:
    """Markdown en ligne -> balises reportlab (<b>, <i>, <font>)."""
    for a, b in SUBSTITUTIONS.items():
        text = text.replace(a, b)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"`([^`]+)`", lambda m: f'<font face="{CODE}" size="8.5">{m.group(1)}</font>', text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"<i>\1</i>", text)            # liens : seul le texte est gardé
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    return text


# ------------------------------------------------------------------------------------------ blocs
def table_flowable(rows: list[list[str]], width: float):
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    # largeur des colonnes proportionnelle à la racine de leur contenu le plus long (bornée à 12 % minimum)
    longest = [max(len(r[j]) for r in rows) for j in range(ncol)]
    raw = [max(0.12, (n ** 0.5)) for n in longest]
    shares = [max(0.12, w / sum(raw)) for w in raw]
    shares = [s / sum(shares) for s in shares]
    data = [[Paragraph(inline(c), S["cellhead"]) for c in rows[0]]]
    data += [[Paragraph(inline(c), S["cell"]) for c in r] for r in rows[1:]]
    t = Table(data, colWidths=[width * s for s in shares], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def convert(md: str, width: float) -> list:
    lines = md.splitlines()
    story: list = []
    i = 0
    para: list[str] = []

    def flush_para():
        if para:
            story.append(Paragraph(inline(" ".join(s.strip() for s in para)), S["body"]))
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            flush_para()
            i += 1
            continue
        if stripped.startswith("# "):
            flush_para()
            story.append(Paragraph(inline(stripped[2:]), S["title"]))
            story.append(Paragraph(f"Version {VERSION} — document généré depuis <i>docs/GUIDE_UTILISATEUR.md</i>.",
                                   S["subtitle"]))
            i += 1
            continue
        if stripped.startswith("## "):
            flush_para()
            story.append(KeepTogether([Paragraph(inline(stripped[3:]), S["h2"]),
                                       HRFlowable(width="100%", thickness=0.6, color=BLUE, spaceAfter=6)]))
            i += 1
            continue
        if stripped.startswith("### "):
            flush_para()
            story.append(Paragraph(inline(stripped[4:]), S["h3"]))
            i += 1
            continue
        if stripped == "---":
            flush_para()
            story.append(Spacer(1, 4))
            i += 1
            continue
        if stripped.startswith("|"):
            flush_para()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            story.append(table_flowable(rows, width))
            story.append(Spacer(1, 8))
            continue
        if stripped.startswith(">"):
            flush_para()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip()[1:].strip())
                i += 1
            story.append(Paragraph(inline(" ".join(q for q in quote if q)), S["quote"]))
            continue
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if m:
            flush_para()
            while i < len(lines):
                m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", lines[i])
                if not m:
                    break
                text = [m.group(3)]
                marker = "•" if m.group(2) in "-*" else m.group(2)
                i += 1
                while i < len(lines) and lines[i].startswith("  ") and lines[i].strip() \
                        and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                    text.append(lines[i].strip())
                    i += 1
                story.append(Paragraph(inline(" ".join(text)), S["bullet"], bulletText=marker))
            story.append(Spacer(1, 3))
            continue
        para.append(line)
        i += 1
    flush_para()
    return story


# ------------------------------------------------------------------------------------------ page
def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(NORMAL, 8)
    canvas.setFillColor(GREY)
    canvas.drawString(2 * cm, 1.2 * cm, f"Répartition de blocs — Guide d'utilisation — v{VERSION}")
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> int:
    md = SRC.read_text(encoding="utf-8")
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                            bottomMargin=2 * cm, title="Répartition de blocs — Guide d'utilisation",
                            author="Répartition de blocs", subject=f"Guide d'utilisation, version {VERSION}")
    story = convert(md, A4[0] - 4 * cm)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(f"{OUT.relative_to(ROOT)} : {OUT.stat().st_size // 1024} Ko")
    return 0


if __name__ == "__main__":
    sys.exit(main())
