"""Génère deliverables/Rapport_final_FraudLab.pdf et deliverables/One_pager_FraudLab.pdf
depuis docs/rapport_final.md et docs/one_pager.md (Markdown simple : titres, paragraphes, listes, tableaux).
Usage : python tools/build_final_deliverables.py   (dépendances : requirements-reports.txt)
"""
import re
from pathlib import Path
from xml.sax.saxutils import escape

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'deliverables'
FONTS = [('/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'),
         ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')]
regular, bold = next((a, b) for a, b in FONTS if Path(a).exists() and Path(b).exists())
pdfmetrics.registerFont(TTFont('Body', regular))
pdfmetrics.registerFont(TTFont('BodyB', bold))
pdfmetrics.registerFontFamily('Body', normal='Body', bold='BodyB', italic='Body', boldItalic='BodyB')
INK, BLUE, LIGHT, BORDER = (colors.HexColor(c) for c in ['#26354b', '#245fbd', '#edf3fb', '#d9e2ef'])


def styles(scale):
    s = lambda name, size, font='Body', color=INK, after=6: ParagraphStyle(
        name, fontName=font, fontSize=size * scale, leading=size * scale * 1.38, textColor=color, spaceAfter=after * scale)
    return {'h1': s('h1', 19, 'BodyB', colors.HexColor('#173a67'), 8), 'h2': s('h2', 13, 'BodyB', colors.HexColor('#1c4f91'), 5),
            'body': s('body', 9.6), 'small': s('small', 8.2, after=0), 'bullet': s('bullet', 9.6, after=3)}


def inline(text):
    text = escape(text.replace('₂', '2').replace('× 10⁻⁶', 'e-6').replace('⚠️', '').replace('—', '-').replace('–', '-'))
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'\*([^*]+)\*', r'<i>\1</i>', text)
    text = re.sub(r'`([^`]+)`', r'<font face="Body" color="#1c4f91">\1</font>', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    return text


def build(source, target, scale=1.0, margins=40, max_pages=None, footer_text=''):
    st = styles(scale)
    lines = (ROOT / source).read_text().splitlines()
    story, i = [], 0
    width = 595.28 - 2 * margins
    while i < len(lines):
        line = lines[i]
        if line.startswith('```'):
            i += 1
            while i < len(lines) and not lines[i].startswith('```'):
                story.append(Paragraph(f'<font face="Body" color="#1c4f91">{escape(lines[i])}</font>', st['small']))
                i += 1
        elif line.startswith('# '):
            story.append(Paragraph(inline(line[2:]), st['h1']))
        elif line.startswith('## '):
            story.append(Paragraph(inline(line[3:]), st['h2']))
        elif line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                cells = [c.strip() for c in lines[i].strip().strip('|').split('|')]
                if not all(set(c) <= set('-: ') for c in cells):
                    rows.append([Paragraph(inline(c), st['small']) for c in cells])
                i += 1
            i -= 1
            n = len(rows[0])
            t = Table(rows, colWidths=[width / n] * n, hAlign='LEFT', repeatRows=1)
            t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), LIGHT), ('LINEBELOW', (0, 0), (-1, 0), .8, BLUE),
                                   ('LINEBELOW', (0, 1), (-1, -1), .3, BORDER), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                   ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                                   ('TOPPADDING', (0, 0), (-1, -1), 2.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5)]))
            story += [t, Spacer(1, 6 * scale)]
        elif line.startswith('- '):
            story.append(Paragraph(inline(line[2:]), st['bullet'], bulletText='•'))
        elif line.strip():
            story.append(Paragraph(inline(line), st['body']))
        i += 1

    def footer(canvas, doc):
        canvas.setFont('Body', 7.5)
        canvas.setFillColor(colors.HexColor('#52657b'))
        canvas.drawString(margins, 22, footer_text)
        canvas.drawRightString(595.28 - margins, 22, str(doc.page))
    doc = SimpleDocTemplate(str(OUT / target), pagesize=(595.28, 841.89), leftMargin=margins, rightMargin=margins,
                            topMargin=margins - 6, bottomMargin=36, title=Path(target).stem, author='Groupe FraudLab')
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    pages = len(PdfReader(OUT / target).pages)
    print(target, pages, 'page(s)')
    if max_pages:
        assert pages <= max_pages, f'{target} : {pages} pages > {max_pages}'


if __name__ == '__main__':
    build('docs/rapport_final.md', 'Rapport_final_FraudLab.pdf', footer_text='FraudLab · ECE MSc2 IA · rapport final · 17 décembre 2026')
    build('docs/one_pager.md', 'One_pager_FraudLab.pdf', scale=1.12, margins=46, max_pages=1,
          footer_text='FraudLab · fiche de synthèse · 17 décembre 2026')
