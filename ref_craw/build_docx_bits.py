"""
ref_craw/build_docx_bits.py
===========================
Mengonversi ref_craw/draf_artikel_bits.md beserta 6 gambar PNG (300 DPI) pada
ref_craw/figures/ menjadi dokumen Microsoft Word final:
ref_craw/artikel_crawling.docx

Skrip menggunakan ref_craw/Template BITS 2026 Indonesia.docx sebagai basis
untuk mempertahankan margin, ukuran A4 1 kolom, header, footer, dan gaya resmi
Jurnal BITS (SINTA 3), sambil memformat persamaan OMML (Cambria Math), tabel
akademik tanpa garis vertikal (tblHeader + cantSplit), gambar proporsional,
dan daftar pustaka IEEE dengan indentasi gantung (0 kebocoran Markdown).
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = BASE_DIR / "Template BITS 2026 Indonesia.docx"
DRAFT_MD_PATH = BASE_DIR / "draf_artikel_bits.md"
FIG_DIR = BASE_DIR / "figures"
OUT_DOCX_PATH = BASE_DIR / "artikel_crawling.docx"

PRINT_WIDTH_CM = 16.5  # A4 21.0 cm - 3.0 cm kiri - 1.5 cm kanan
MAX_IMG_WIDTH_RATIO = 0.84
MAX_IMG_WIDTH_CM = 13.8
MAX_IMG_HEIGHT_CM = 8.2

FIG_FILES: Dict[int, Path] = {
    1: FIG_DIR / "fig1_crisp_mlq.png",
    2: FIG_DIR / "fig2_arsitektur_etl_nlp.png",
    3: FIG_DIR / "fig3_audit_uim.png",
    4: FIG_DIR / "fig4_rule_refinement.png",
    5: FIG_DIR / "fig5_profiling_etl_fastapi.png",
    6: FIG_DIR / "fig6_generalisasi_4kampus.png",
}

TABLE_COL_WIDTHS_CM: Dict[int, List[float]] = {
    1: [0.8, 3.0, 2.3, 2.2, 8.2],
    2: [0.8, 5.4, 5.5, 4.8],
    3: [2.8, 5.5, 5.2, 3.0],
    4: [5.0, 3.8, 4.2, 3.5],
    5: [4.6, 3.4, 3.5, 5.0],
    6: [0.8, 4.7, 3.2, 6.2, 1.6],
    7: [3.7, 3.2, 3.2, 3.2, 3.2],
    8: [2.8, 5.1, 4.9, 3.7],
}

TABLE_FONT_PT: Dict[int, float] = {
    1: 8.2,
    2: 8.4,
    3: 8.0,
    4: 8.5,
    5: 8.5,
    6: 8.0,
    7: 8.0,
    8: 8.0,
}

# Daftar istilah inline math khusus yang dikonversi ke run Word asli
INLINE_MATH_HANDLERS = {
    r"^{1,*}": [("1,*", False, False, True, False)],
    r"^1": [("1", False, False, True, False)],
    r"T_1'": [("T", False, True, False, False), ("1", False, False, False, True), ("'", False, False, False, False)],
    r"T_2'": [("T", False, True, False, False), ("2", False, False, False, True), ("'", False, False, False, False)],
    r"d_{\text{Lev}}(T_1', T_2')": [
        ("d", False, True, False, False),
        ("Lev", False, False, False, True),
        ("(", False, False, False, False),
        ("T", False, True, False, False),
        ("1", False, False, False, True),
        ("', ", False, False, False, False),
        ("T", False, True, False, False),
        ("2", False, False, False, True),
        ("')", False, False, False, False),
    ],
    r"\text{S}_{\text{Lev}}(T_1', T_2')": [
        ("S", False, False, False, False),
        ("Lev", False, False, False, True),
        ("(", False, False, False, False),
        ("T", False, True, False, False),
        ("1", False, False, False, True),
        ("', ", False, False, False, False),
        ("T", False, True, False, False),
        ("2", False, False, False, True),
        ("')", False, False, False, False),
    ],
    r"\text{TP}": [("TP", False, False, False, False)],
    r"\text{FP}": [("FP", False, False, False, False)],
    r"\text{FN}": [("FN", False, False, False, False)],
}


def clear_template_body(doc: docx.Document) -> None:
    """Menghapus semua konten contoh bawaan template sambil mempertahankan sectPr (header/footer/margin)."""
    body = doc.element.body
    for child in list(body):
        if not child.tag.endswith("}sectPr"):
            body.remove(child)


def set_run_font(
    run,
    font_name: str = "Times New Roman",
    size_pt: float = 10.0,
    bold: Optional[bool] = None,
    italic: Optional[bool] = None,
    color_rgb: Optional[Tuple[int, int, int]] = None,
) -> None:
    """Mengatur font run Word termasuk w:rFonts ascii/hAnsi/cs agar konsisten."""
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color_rgb is not None:
        run.font.color.rgb = RGBColor(*color_rgb)
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:cs"), font_name)


def add_formatted_runs(
    paragraph,
    text: str,
    base_size: float = 10.0,
    base_bold: bool = False,
    base_italic: bool = False,
    code_font: str = "Consolas",
    code_size_delta: float = -0.5,
) -> None:
    """
    Mem-parse teks Markdown ringan (*italic*, **bold**, `code`, $inline_math$)
    menjadi run Microsoft Word asli tanpa menyisakan simbol Markdown atau LaTeX.
    """
    # Normalisasi tanda minus/panah atau karakter aman
    token_pattern = re.compile(
        r"(`[^`\n]+`|\*\*\*[^*\n]+\*\*\*|\*\*(?:(?!\*\*(?!\*)).)+?\*\*(?!\*)|\$[^$\n]+\$|\*[^*\n]+\*)"
    )
    pos = 0
    for m in token_pattern.finditer(text):
        if m.start() > pos:
            plain = text[pos:m.start()]
            r = paragraph.add_run(plain)
            set_run_font(r, "Times New Roman", base_size, bold=base_bold, italic=base_italic)

        tok = m.group(0)
        if tok.startswith("***") and tok.endswith("***"):
            inner = tok[3:-3]
            add_formatted_runs(
                paragraph,
                inner,
                base_size=base_size,
                base_bold=True,
                base_italic=True,
                code_font=code_font,
                code_size_delta=code_size_delta,
            )
        elif tok.startswith("**") and tok.endswith("**"):
            inner = tok[2:-2]
            add_formatted_runs(
                paragraph,
                inner,
                base_size=base_size,
                base_bold=True,
                base_italic=base_italic,
                code_font=code_font,
                code_size_delta=code_size_delta,
            )
        elif tok.startswith("*") and tok.endswith("*"):
            inner = tok[1:-1]
            add_formatted_runs(
                paragraph,
                inner,
                base_size=base_size,
                base_bold=base_bold,
                base_italic=True,
                code_font=code_font,
                code_size_delta=code_size_delta,
            )
        elif tok.startswith("`") and tok.endswith("`"):
            inner = tok[1:-1]
            r = paragraph.add_run(inner)
            set_run_font(
                r,
                code_font,
                max(7.5, base_size + code_size_delta),
                bold=base_bold,
                italic=False,
                color_rgb=(15, 23, 42),
            )
        elif tok.startswith("$") and tok.endswith("$"):
            inner = tok[1:-1].strip()
            specs = INLINE_MATH_HANDLERS.get(inner)
            if specs:
                for chunk, bld, itl, sup, sub in specs:
                    r = paragraph.add_run(chunk)
                    set_run_font(r, "Times New Roman", base_size, bold=base_bold or bld, italic=itl)
                    if sup:
                        r.font.superscript = True
                    if sub:
                        r.font.subscript = True
            else:
                r = paragraph.add_run(inner)
                set_run_font(r, "Times New Roman", base_size, bold=base_bold, italic=base_italic)
        pos = m.end()

    if pos < len(text):
        r = paragraph.add_run(text[pos:])
        set_run_font(r, "Times New Roman", base_size, bold=base_bold, italic=base_italic)


def add_styled_paragraph(
    doc: docx.Document,
    text: str,
    align=WD_ALIGN_PARAGRAPH.JUSTIFY,
    size_pt: float = 10.0,
    bold: bool = False,
    italic: bool = False,
    space_before: float = 0.0,
    space_after: float = 4.0,
    line_spacing: float = 1.0,
    keep_with_next: bool = False,
    left_indent_cm: Optional[float] = None,
    first_line_indent_cm: Optional[float] = None,
) -> docx.text.paragraph.Paragraph:
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing
    pf.keep_with_next = keep_with_next
    if left_indent_cm is not None:
        pf.left_indent = Cm(left_indent_cm)
    if first_line_indent_cm is not None:
        pf.first_line_indent = Cm(first_line_indent_cm)
    if text:
        add_formatted_runs(p, text, base_size=size_pt, base_bold=bold, base_italic=italic)
    return p


def build_omml_r(text: str, italic: bool = False, size_half_pt: int = 20) -> str:
    """Membuat elemen OMML <m:r> berfont Cambria Math."""
    sty = "" if italic else '<m:rPr><m:sty m:val="p"/></m:rPr>'
    return (
        f"<m:r>{sty}"
        f'<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math" w:cs="Times New Roman"/>'
        f'<w:sz w:val="{size_half_pt}"/><w:szCs w:val="{size_half_pt}"/></w:rPr>'
        f"<m:t>{text}</m:t></m:r>"
    )


def build_omml_sub(base_xml: str, sub_xml: str) -> str:
    return f"<m:sSub><m:e>{base_xml}</m:e><m:sub>{sub_xml}</m:sub></m:sSub>"


def build_omml_frac(num_xml: str, den_xml: str) -> str:
    return f"<m:f><m:num>{num_xml}</m:num><m:den>{den_xml}</m:den></m:f>"


def build_omml_delim(inner_xml: str, beg: str = "(", end: str = ")") -> str:
    return f'<m:d><m:dPr><m:begChr m:val="{beg}"/><m:endChr m:val="{end}"/></m:dPr><m:e>{inner_xml}</m:e></m:d>'


def get_equation_omml(eq_num: int) -> str:
    """Menghasilkan string XML <m:oMath> valid untuk Persamaan (1) sampai (4)."""
    ns = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    if eq_num == 1:
        t1 = build_omml_sub(build_omml_r("T", italic=True), build_omml_r("1")) + build_omml_r("'")
        t2 = build_omml_sub(build_omml_r("T", italic=True), build_omml_r("2")) + build_omml_r("'")
        args = build_omml_delim(t1 + build_omml_r(", ") + t2)
        lhs = build_omml_sub(build_omml_r("S"), build_omml_r("Lev")) + args
        num = build_omml_sub(build_omml_r("d", italic=True), build_omml_r("Lev")) + args
        abs_t1 = build_omml_delim(t1, "|", "|")
        abs_t2 = build_omml_delim(t2, "|", "|")
        den = build_omml_r("max") + build_omml_delim(abs_t1 + build_omml_r(", ") + abs_t2)
        paren = build_omml_delim(build_omml_r("1 − ") + build_omml_frac(num, den))
        rhs = paren + build_omml_r(" × 100%")
        inner = lhs + build_omml_r(" = ") + rhs
        return f"<m:oMath {ns}>{inner}</m:oMath>"

    if eq_num == 2:
        lhs = build_omml_r("Precision = ")
        frac = build_omml_frac(build_omml_r("TP"), build_omml_r("TP + FP"))
        return f"<m:oMath {ns}>{lhs}{frac}</m:oMath>"

    if eq_num == 3:
        lhs = build_omml_r("Recall = ")
        frac = build_omml_frac(build_omml_r("TP"), build_omml_r("TP + FN"))
        return f"<m:oMath {ns}>{lhs}{frac}</m:oMath>"

    if eq_num == 4:
        lhs = build_omml_r("F1-Score = ")
        frac = build_omml_frac(
            build_omml_r("2 × Precision × Recall"),
            build_omml_r("Precision + Recall"),
        )
        return f"<m:oMath {ns}>{lhs}{frac}</m:oMath>"

    raise ValueError(f"Nomor persamaan tidak dikenal: {eq_num}")


def add_equation_row(doc: docx.Document, eq_num: int) -> None:
    """Menyisipkan persamaan OMML Word di dalam tabel 2 kolom tanpa garis (kolom kanan nomor)."""
    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    # Hapus seluruh garis tabel persamaan
    tblPr = tbl._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:bottom w:val="none"/>'
        '<w:left w:val="none"/><w:right w:val="none"/>'
        '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)

    c_left, c_right = tbl.rows[0].cells
    c_left.width = Cm(14.8)
    c_right.width = Cm(1.7)
    c_left.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    c_right.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    p_left = c_left.paragraphs[0]
    p_left.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_left.paragraph_format.space_before = Pt(4)
    p_left.paragraph_format.space_after = Pt(4)
    p_left._p.append(parse_xml(get_equation_omml(eq_num)))

    p_right = c_right.paragraphs[0]
    p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_right.paragraph_format.space_before = Pt(4)
    p_right.paragraph_format.space_after = Pt(4)
    r_num = p_right.add_run(f"({eq_num})")
    set_run_font(r_num, "Times New Roman", 10.0)


def set_cell_shading(cell, fill_hex: str) -> None:
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top: int = 60, bottom: int = 60, left: int = 90, right: int = 90) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def add_academic_table(
    doc: docx.Document,
    table_num: int,
    headers: List[str],
    alignments: List[str],
    rows: List[List[str]],
) -> None:
    """Merender tabel akademik tanpa garis vertikal sesuai pedoman BITS."""
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    tblPr = tbl._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="8" w:space="0" w:color="1E3A8A"/>'
        '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="1E3A8A"/>'
        '<w:left w:val="none"/>'
        '<w:right w:val="none"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)

    col_widths = TABLE_COL_WIDTHS_CM.get(table_num, [PRINT_WIDTH_CM / len(headers)] * len(headers))
    font_pt = TABLE_FONT_PT.get(table_num, 8.5)

    def map_align(a: str):
        if a == "center":
            return WD_ALIGN_PARAGRAPH.CENTER
        if a == "right":
            return WD_ALIGN_PARAGRAPH.RIGHT
        return WD_ALIGN_PARAGRAPH.LEFT

    # Header row
    hdr_row = tbl.rows[0]
    trPr = hdr_row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
    for c_idx, h_text in enumerate(headers):
        cell = hdr_row.cells[c_idx]
        cell.width = Cm(col_widths[c_idx])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, "EFF6FF")
        set_cell_margins(cell, top=75, bottom=75, left=85, right=85)
        # Border bawah header lebih tegas
        tcBorders = parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="1E3A8A"/>'
            "</w:tcBorders>"
        )
        cell._tc.get_or_add_tcPr().append(tcBorders)

        p = cell.paragraphs[0]
        p.alignment = map_align(alignments[c_idx]) if c_idx < len(alignments) else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.05
        add_formatted_runs(p, h_text.strip(), base_size=font_pt, base_bold=True, code_size_delta=-0.5)

    # Data rows
    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        r_trPr = row._tr.get_or_add_trPr()
        r_trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        bg_hex = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx in range(len(headers)):
            cell = row.cells[c_idx]
            cell.width = Cm(col_widths[c_idx])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_shading(cell, bg_hex)
            set_cell_margins(cell, top=55, bottom=55, left=85, right=85)

            p = cell.paragraphs[0]
            p.alignment = map_align(alignments[c_idx]) if c_idx < len(alignments) else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.05
            val = row_vals[c_idx].strip() if c_idx < len(row_vals) else ""
            add_formatted_runs(p, val, base_size=font_pt, base_bold=False, code_size_delta=-0.5)

    # Spasi kecil setelah tabel
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)
    spacer.paragraph_format.line_spacing = 1.0


def parse_md_table(lines: List[str], start_idx: int) -> Tuple[List[str], List[str], List[List[str]], int]:
    """Mem-parse blok tabel Markdown menjadi headers, alignments, rows, dan indeks baris berikutnya."""
    raw_rows: List[List[str]] = []
    idx = start_idx
    while idx < len(lines) and lines[idx].strip().startswith("|"):
        parts = [c.strip() for c in lines[idx].strip().strip("|").split("|")]
        raw_rows.append(parts)
        idx += 1

    headers = raw_rows[0]
    sep_row = raw_rows[1] if len(raw_rows) > 1 else []
    alignments: List[str] = []
    for s in sep_row:
        s_clean = s.strip()
        if s_clean.startswith(":") and s_clean.endswith(":"):
            alignments.append("center")
        elif s_clean.endswith(":"):
            alignments.append("right")
        else:
            alignments.append("left")
    data_rows = raw_rows[2:] if len(raw_rows) > 2 else []
    return headers, alignments, data_rows, idx


def add_figure_block(doc: docx.Document, fig_num: int, caption_text: str) -> None:
    """Menyisipkan gambar PNG terpusat aman margin dengan rasio aspek asli & caption di bawahnya."""
    img_path = FIG_FILES[fig_num]
    if not img_path.exists():
        raise FileNotFoundError(f"Berkas gambar tidak ditemukan: {img_path}")

    sec = doc.sections[0]
    usable_width_cm = sec.page_width.cm - sec.left_margin.cm - sec.right_margin.cm
    max_w_cm = min(usable_width_cm * MAX_IMG_WIDTH_RATIO, MAX_IMG_WIDTH_CM)
    max_h_cm = MAX_IMG_HEIGHT_CM

    with Image.open(img_path) as im:
        orig_w, orig_h = im.size

    scale = min(max_w_cm / float(orig_w), max_h_cm / float(orig_h))
    target_w_cm = orig_w * scale
    target_h_cm = orig_h * scale

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf_img = p_img.paragraph_format
    pf_img.left_indent = Inches(0)
    pf_img.right_indent = Inches(0)
    pf_img.first_line_indent = Inches(0)
    pf_img.line_spacing_rule = WD_LINE_SPACING.SINGLE
    pf_img.space_before = Pt(6)
    pf_img.space_after = Pt(4)
    pf_img.keep_with_next = True
    run_img = p_img.add_run()
    run_img.add_picture(str(img_path), width=Cm(target_w_cm), height=Cm(target_h_cm))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf_cap = p_cap.paragraph_format
    pf_cap.left_indent = Inches(0)
    pf_cap.right_indent = Inches(0)
    pf_cap.first_line_indent = Inches(0)
    pf_cap.line_spacing_rule = WD_LINE_SPACING.SINGLE
    pf_cap.space_before = Pt(6)
    pf_cap.space_after = Pt(4)
    add_formatted_runs(p_cap, caption_text, base_size=9.5, base_bold=True, code_size_delta=-0.5)


def build_docx() -> Path:
    doc = docx.Document(str(TEMPLATE_PATH))
    clear_template_body(doc)

    # Pastikan geometri halaman sesuai BITS A4 1 kolom
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(3.0)
    sec.bottom_margin = Cm(1.5)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(1.5)

    md_text = DRAFT_MD_PATH.read_text(encoding="utf-8")
    lines = md_text.splitlines()

    # 1. Header Blok (baris 0 s.d. sebelum '## 1. PENDAHULUAN')
    i = 0
    in_mermaid = False
    while i < len(lines):
        raw_line = lines[i]
        s = raw_line.strip()

        # Skip blok mermaid
        if s.startswith("```mermaid"):
            in_mermaid = True
            i += 1
            continue
        if in_mermaid:
            if s.startswith("```"):
                in_mermaid = False
            i += 1
            continue

        # Skip horizontal rule dan catatan grafik blockquote
        if not s or s == "---" or s.startswith(">"):
            i += 1
            continue

        # Judul Indonesia
        if s.startswith("# ") and not s.startswith("## "):
            add_styled_paragraph(
                doc,
                s[2:].strip(),
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=15.0,
                bold=True,
                space_before=0.0,
                space_after=8.0,
                line_spacing=1.05,
            )
            i += 1
            continue

        # Judul Inggris (tepat di bawah judul ID)
        if s.startswith("## Scientific Publication Metadata"):
            add_styled_paragraph(
                doc,
                s[3:].strip(),
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=15.0,
                bold=True,
                space_before=4.0,
                space_after=10.0,
                line_spacing=1.05,
            )
            i += 1
            continue

        # Identitas Penulis, Afiliasi, Email, Korespondensi, Tanggal
        if s.startswith("**Nurul Hijroh"):
            add_styled_paragraph(
                doc,
                s,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=10.0,
                bold=False,
                space_before=4.0,
                space_after=2.0,
            )
            i += 1
            continue
        if s.startswith("$^1$Fakultas"):
            add_styled_paragraph(
                doc,
                s,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=9.0,
                space_before=0.0,
                space_after=1.0,
            )
            i += 1
            continue
        if s.startswith("Email:") or s.startswith("Email Penulis Korespondensi:"):
            add_styled_paragraph(
                doc,
                s,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=9.0,
                space_before=0.0,
                space_after=1.0,
            )
            i += 1
            continue
        if s.startswith("*Received:"):
            add_styled_paragraph(
                doc,
                s,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=9.0,
                space_before=3.0,
                space_after=6.0,
            )
            i += 1
            continue

        # Abstrak & Kata Kunci (ID + EN)
        if s.startswith("**Abstrak−**") or s.startswith("**Abstract−**"):
            add_styled_paragraph(
                doc,
                s,
                align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                size_pt=9.0,
                space_before=4.0,
                space_after=3.0,
                line_spacing=1.0,
            )
            i += 1
            continue
        if s.startswith("**Kata Kunci:**") or s.startswith("**Keywords:**"):
            add_styled_paragraph(
                doc,
                s,
                align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                size_pt=9.0,
                space_before=2.0,
                space_after=6.0,
                line_spacing=1.0,
            )
            i += 1
            continue

        # Heading Bab Utama (## 1., ## 2., ## 3., ## 4., ## DAFTAR PUSTAKA)
        if s.startswith("## "):
            heading_txt = s[3:].strip().upper()
            add_styled_paragraph(
                doc,
                heading_txt,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=13.0,
                bold=True,
                space_before=14.0,
                space_after=6.0,
                line_spacing=1.0,
                keep_with_next=True,
            )
            i += 1
            continue

        # Subbab (### 2.1 ..., ### 3.1 ...)
        if s.startswith("### "):
            sub_txt = s[4:].strip()
            add_styled_paragraph(
                doc,
                sub_txt,
                align=WD_ALIGN_PARAGRAPH.LEFT,
                size_pt=10.0,
                bold=True,
                space_before=8.0,
                space_after=4.0,
                line_spacing=1.0,
                keep_with_next=True,
            )
            i += 1
            continue

        # Gambar (**[Gambar X. ...]**)
        m_fig = re.match(r"^\*\*\[(Gambar\s+(\d+)\.\s+.+?)\]\*\*$", s)
        if m_fig:
            cap_full = m_fig.group(1)
            fig_num = int(m_fig.group(2))
            add_figure_block(doc, fig_num, cap_full)
            i += 1
            continue

        # Caption Tabel (**Tabel X. ...**) diikuti blok tabel Markdown
        m_tbl = re.match(r"^\*\*(Tabel\s+(\d+)\.\s+.+?)\*\*$", s)
        if m_tbl:
            tbl_cap = m_tbl.group(1)
            tbl_num = int(m_tbl.group(2))
            add_styled_paragraph(
                doc,
                tbl_cap,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                size_pt=9.5,
                bold=True,
                space_before=6.0,
                space_after=4.0,
                line_spacing=1.0,
                keep_with_next=True,
            )
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            if i < len(lines) and lines[i].strip().startswith("|"):
                headers, aligns, data_rows, next_i = parse_md_table(lines, i)
                add_academic_table(doc, tbl_num, headers, aligns, data_rows)
                i = next_i
            continue

        # Tabel tanpa caption langsung
        if s.startswith("|"):
            headers, aligns, data_rows, next_i = parse_md_table(lines, i)
            add_academic_table(doc, 0, headers, aligns, data_rows)
            i = next_i
            continue

        # Persamaan Display ($$... \text{(N)}$$)
        m_eq = re.match(r"^\$\$.*\\text\{\((\d+)\)\}\$\$$", s)
        if m_eq:
            eq_num = int(m_eq.group(1))
            add_equation_row(doc, eq_num)
            i += 1
            continue

        # Entri Daftar Pustaka ([1] ... [26])
        m_ref = re.match(r"^\[(\d+)\]\s+(.*)$", s)
        if m_ref:
            ref_num = m_ref.group(1)
            ref_body = m_ref.group(2)
            p_ref = doc.add_paragraph()
            p_ref.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf = p_ref.paragraph_format
            pf.space_before = Pt(0)
            pf.space_after = Pt(2.5)
            pf.line_spacing = 1.0
            pf.left_indent = Cm(0.75)
            pf.first_line_indent = Cm(-0.75)
            r_idx = p_ref.add_run(f"[{ref_num}]\t")
            set_run_font(r_idx, "Times New Roman", 9.0)
            add_formatted_runs(p_ref, ref_body, base_size=9.0, code_size_delta=-0.5)
            i += 1
            continue

        # Paragraf narasi biasa
        add_styled_paragraph(
            doc,
            s,
            align=WD_ALIGN_PARAGRAPH.JUSTIFY,
            size_pt=10.0,
            space_before=0.0,
            space_after=4.5,
            line_spacing=1.0,
        )
        i += 1

    doc.save(str(OUT_DOCX_PATH))
    return OUT_DOCX_PATH


def verify_output(docx_path: Path) -> None:
    """Memverifikasi kelengkapan elemen dan kebersihan 0 kebocoran Markdown/LaTeX."""
    doc = docx.Document(str(docx_path))

    # Hitung gambar tersemat lewat relasi & elemen blip
    blips = doc.element.body.xpath(".//a:blip")
    num_images = len(blips)

    # Pisahkan tabel data (memiliki border top single) vs tabel persamaan (tanpa border)
    data_tables = 0
    eq_tables = 0
    for tbl in doc.tables:
        b_xml = tbl._tbl.tblPr.xml
        if 'w:top w:val="single"' in b_xml:
            data_tables += 1
        else:
            eq_tables += 1

    # Hitung referensi [1]..[26]
    refs = [p.text.strip() for p in doc.paragraphs if re.match(r"^\[\d+\]\t", p.text.strip())]

    # Cek kebocoran token Markdown / LaTeX / placeholder pembimbing di seluruh teks
    all_texts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                all_texts.append(cell.text)
    joined = "\n".join(all_texts)

    forbidden = ["**", "`", "$$", "mermaid", "[Nama Pembimbing", "[email_pembimbing", "Catatan Sumber Grafik", "\\text{"]
    leaks = {tok: joined.count(tok) for tok in forbidden if tok in joined}

    # Cek stray single '*' di luar run Consolas (kode regex) & superskrip '1,*' penulis
    stray_asterisks = []
    for p in doc.paragraphs:
        for r in p.runs:
            if "*" in r.text and r.font.name != "Consolas" and r.text != "1,*":
                stray_asterisks.append((p.text[:60], r.text))
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for r in p.runs:
                        if "*" in r.text and r.font.name != "Consolas":
                            stray_asterisks.append((p.text[:60], r.text))
    if stray_asterisks:
        leaks["stray_*"] = len(stray_asterisks)

    # Estimasi jumlah halaman kasar berbasis jumlah kata + gambar + tabel pada layout A4 1 kolom BITS
    word_count = len(re.findall(r"\b\w+(?:[-’']\w+)*\b", joined))
    # Rata-rata ~650 kata per halaman teks A4 TNR 10 pt + ~0.28 hal per gambar + ~0.25 hal per tabel
    est_pages = word_count / 650.0 + num_images * 0.28 + data_tables * 0.24
    size_kb = docx_path.stat().st_size / 1024.0

    print("=== VERIFIKASI OTOMATIS artikel_crawling.docx ===")
    print(f"Path Berkas          : {docx_path}")
    print(f"Ukuran Berkas        : {size_kb:.2f} KB")
    print(f"Total Paragraf       : {len(doc.paragraphs)}")
    print(f"Gambar Tersemat      : {num_images} (Target: 6)")
    print(f"Tabel Data Akademik  : {data_tables} (Target: 8)")
    print(f"Tabel Persamaan OMML : {eq_tables} (Target: 4)")
    print(f"Entri Referensi IEEE : {len(refs)} (Target: 26)")
    print(f"Total Kata Dokumen   : {word_count}")
    print(f"Estimasi Halaman A4  : ~{math.ceil(est_pages)} halaman ({est_pages:.1f} hal. ekuivalen)")
    print(f"Kebocoran Markdown   : {leaks if leaks else '0 (BERSIH TOTAL)'}")

    print("\n--- VERIFIKASI GAMBAR 1..6 ---")
    img_idx = 0
    for pi, p in enumerate(doc.paragraphs):
        extents = p._p.xpath(".//wp:extent")
        if extents:
            img_idx += 1
            cx_cm = int(extents[0].get("cx")) / 360000.0
            cy_cm = int(extents[0].get("cy")) / 360000.0
            with Image.open(FIG_FILES[img_idx]) as im:
                pw, ph = im.size
            pf = p.paragraph_format
            cap_p = doc.paragraphs[pi + 1] if pi + 1 < len(doc.paragraphs) else None
            cap_pf = cap_p.paragraph_format if cap_p else None
            print(
                f"Gambar {img_idx} ({FIG_FILES[img_idx].name}): "
                f"PNG={pw}x{ph} px | Word={cx_cm:.2f}x{cy_cm:.2f} cm | "
                f"align={p.alignment.name}, L={pf.left_indent}, FL={pf.first_line_indent}, "
                f"LS={pf.line_spacing_rule.name}, keep={pf.keep_with_next} | "
                f"Cap align={cap_p.alignment.name if cap_p else None}, "
                f"Cap L={cap_pf.left_indent if cap_pf else None}, "
                f"Cap FL={cap_pf.first_line_indent if cap_pf else None}"
            )


if __name__ == "__main__":
    out_path = build_docx()
    verify_output(out_path)
