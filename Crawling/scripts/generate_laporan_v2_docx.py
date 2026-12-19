"""
scripts/generate_laporan_v2_docx.py
===================================
Membuat laporan resmi hasil uji performa sistem v2.0 dalam format Microsoft Word (.docx)
di output/Laporan_Uji_Performa_v2.docx berdasarkan angka pengujian aktual terbaru.
"""

from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn


ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DOCX = ROOT_DIR / "output" / "Laporan_Uji_Performa_v2.docx"


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, border_color="CBD5E1") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def add_styled_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    run.font.name = "Calibri"
    if level == 1:
        run.font.size = Pt(13.5)
        run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)  # Academic Deep Navy
        pBdr = parse_xml(
            f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="0284C7"/></w:pBdr>'
        )
        p._p.get_or_add_pPr().append(pBdr)
    else:
        run.font.size = Pt(11.5)
        run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)


def add_body_paragraph(doc: Document, text: str, bold_prefix: str = "", space_after: int = 6) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.18
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.name = "Calibri"
        r_pre.font.size = Pt(10.5)
        r_pre.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)


def add_bullet(doc: Document, text: str, bold_prefix: str = "") -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.name = "Calibri"
        r_pre.font.size = Pt(10.5)
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)


def build_styled_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float] | None = None,
    status_col_idx: int | None = None,
) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)

    # Header row
    hdr_cells = table.rows[0].cells
    trPr = table.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for i, title in enumerate(headers):
        cell = hdr_cells[i]
        set_cell_shading(cell, "1E3A8A")
        set_cell_margins(cell, top=90, bottom=90, left=110, right=110)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if (status_col_idx == i) else WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(title)
        run.bold = True
        run.font.name = "Calibri"
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        if col_widths and i < len(col_widths):
            cell.width = Inches(col_widths[i])

    # Data rows
    for r_idx, row_data in enumerate(rows):
        row_cells = table.rows[r_idx + 1].cells
        bg_hex = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row_data):
            cell = row_cells[c_idx]
            set_cell_shading(cell, bg_hex)
            set_cell_margins(cell, top=75, bottom=75, left=110, right=110)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.12
            run = p.add_run(str(val))
            run.font.name = "Calibri"
            run.font.size = Pt(9.5)
            if status_col_idx is not None and c_idx == status_col_idx:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run.bold = True
                if str(val).strip().upper() == "PASS":
                    set_cell_shading(cell, "DCFCE7")
                    run.font.color.rgb = RGBColor(0x15, 0x80, 0x3D)
                elif str(val).strip().upper() == "FAIL":
                    set_cell_shading(cell, "FEE2E2")
                    run.font.color.rgb = RGBColor(0xB9, 0x1C, 0x1C)
            else:
                run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
                if c_idx == 0:
                    run.bold = True
            if col_widths and c_idx < len(col_widths):
                cell.width = Inches(col_widths[c_idx])


def generate_docx_report() -> Path:
    doc = Document()

    # Pengaturan Margin Halaman (A4-friendly)
    for section in doc.sections:
        section.top_margin = Inches(0.85)
        section.bottom_margin = Inches(0.85)
        section.left_margin = Inches(0.9)
        section.right_margin = Inches(0.9)

    # Judul Dokumen Utama
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_after = Pt(4)
    r_title = title_p.add_run("LAPORAN HASIL UJI PERFORMA DAN EVALUASI MUTU SISTEM v2.0")
    r_title.bold = True
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(15.5)
    r_title.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_p.paragraph_format.space_after = Pt(12)
    r_sub = sub_p.add_run(
        "Sistem Standalone ETL & Rule-Based NLP Ekstraksi Metadata Publikasi Ilmiah\n"
        "Afiliasi Target: Universitas Islam Madura (UIM) | Kerangka Mutu: CRISP-ML(Q)"
    )
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(10.5)
    r_sub.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # -------------------------------------------------------------------------
    # BAGIAN 1: IDENTITAS & LINGKUNGAN PENGUJIAN
    # -------------------------------------------------------------------------
    add_styled_heading(doc, "1. Identitas & Lingkungan Pengujian", level=1)
    add_body_paragraph(
        doc,
        "Pengujian performa komprehensif dilakukan pada Sistem Standalone ETL–Rule-Based NLP v2.0 "
        "untuk memastikan akurasi modul pemrosesan teks ilmiah, kelengkapan kontrak skema katalogisasi "
        "perpustakaan, efisiensi waktu serta alokasi memori pada eksekusi End-to-End, dan responsivitas "
        "antarmuka web dashboard berbasis FastAPI.",
    )
    build_styled_table(
        doc,
        headers=["Komponen Lingkungan", "Spesifikasi Sistem Aktual"],
        rows=[
            ["Nama & Versi Sistem", "Sistem Standalone ETL–Rule-Based NLP Data Harvester UIM v2.0"],
            ["Skema Data Output", "Pydantic v2 — 18 Atribut (12 Katalogisasi Perpustakaan + 6 Teknis/Indeks), bebas atribut legacy 'status'"],
            ["Sumber Data Eksternal", "OpenAlex REST API & Crossref REST API (Polite Pool, rate limit 5,0 req/s)"],
            ["Modul Inti NLP & Transform", "AuthorNormalizer (Regex Leksikal + spaCy), DataCleaner (HTML/Mojibake), MetadataNormalizer, SemanticDeduplicator (2 Lapis)"],
            ["Server Dashboard & Bahasa", "Python 3.14.6, FastAPI, Pydantic v2, Bootstrap 5, HTML5/JavaScript"],
            ["Alat Profiling & Pengujian", "time.perf_counter(), tracemalloc (Heap RAM), fastapi.testclient.TestClient, pytest 9.2.0"],
            ["Tanggal & Waktu Pengujian", "15 Desember 2026, Pukul 13:48:56 WIB (Log: output/hasil_uji_performa_v2.txt)"],
        ],
        col_widths=[2.2, 4.5],
    )

    # -------------------------------------------------------------------------
    # BAGIAN 2: TABEL RINGKASAN EVALUASI KPI BERSTANDAR CRISP-ML(Q)
    # -------------------------------------------------------------------------
    add_styled_heading(doc, "2. Tabel Ringkasan Evaluasi KPI Berstandar CRISP-ML(Q)", level=1)
    add_body_paragraph(
        doc,
        "Evaluasi dilakukan terhadap 6 aspek inti (14 indikator KPI terukur) termasuk 5 pengujian kasus tepi "
        "(edge cases) pada modul normalisasi nama penulis. Seluruh 14 indikator memperoleh status PASS dengan "
        "0 kasus gagal.",
    )
    build_styled_table(
        doc,
        headers=["No & Indikator KPI Pengujian", "Target Standar", "Hasil Pengujian Aktual", "Status"],
        rows=[
            ["1. Akurasi & F1-Score AuthorNormalizer (30 Korpus)", "F1 >= 0.90", "Prec: 1.0000 | Rec: 1.0000 | F1: 1.0000 (30/30)", "PASS"],
            ["1a. Edge Case: Gelar Vokasi Terapan (S.Tr.Keb.)", "Siti Aminah", "Siti Aminah", "PASS"],
            ["1b. Edge Case: Superskrip Unicode (Aristya¹)", "Ganies Riza Aristya", "Ganies Riza Aristya", "PASS"],
            ["1c. Edge Case: Awalan NIM Mahasiswa", "Farah Bilqis Kansa", "Farah Bilqis Kansa", "PASS"],
            ["1d. Edge Case: Tanda Hubung Berspasi (Widia - Setiawan)", "Widia Setiawan", "Widia Setiawan", "PASS"],
            ["1e. Edge Case: Nama Bermarga Hubung Rapat (Utuh)", "Kartika Widayati Taroeno-Hariadi", "Kartika Widayati Taroeno-Hariadi", "PASS"],
            ["2. DataCleaner & MetadataNormalizer (15 Pengecekan)", "15/15 PASS", "15/15 PASS (HTML/\\xa0, hlm. tunggal, bahasa, fokus)", "PASS"],
            ["3. SemanticDeduplicator (2 Lapis: DOI & Fuzzy >= 88%)", "100% & 0 FP", "100.0% (4/4 pasangan) | False Positives: 0", "PASS"],
            ["4a. E2E Pipeline UIM (2020–2026) Data Unik Final", "> 0 dokumen", "339 dokumen unik (dari 383 rekod mentah)", "PASS"],
            ["4b. Kepatuhan Skema Pydantic v2 (18 Atribut)", "100.0%", "100.0% (339/339 dokumen valid lengkap)", "PASS"],
            ["4c. Isolasi Atribut Legacy 'status' pada Ekspor", "0 rekod", "0 rekod (100% bersih)", "PASS"],
            ["4d. Kecepatan Transformasi & Peak Heap RAM", "< 50 ms/dok & < 100 MB", "4.438 ms/dokumen | Peak RAM: 34.65 MB", "PASS"],
            ["5a. Dashboard FastAPI GET / (10 Iterasi)", "HTTP 200", "HTTP 200 (10/10) | Mean: 18.32 ms | P95: 22.70 ms", "PASS"],
            ["5b. Dashboard FastAPI GET /download-json (10 Iterasi)", "HTTP 200", "HTTP 200 (10/10) | Mean: 17.36 ms | P95: 21.88 ms", "PASS"],
        ],
        col_widths=[2.55, 1.15, 2.25, 0.75],
        status_col_idx=3,
    )

    # -------------------------------------------------------------------------
    # BAGIAN 3: ANALISIS SIKLUS PERBAIKAN CRISP-ML(Q)
    # -------------------------------------------------------------------------
    add_styled_heading(doc, "3. Analisis Siklus Perbaikan CRISP-ML(Q)", level=1)
    add_body_paragraph(
        doc,
        "Sesuai siklus iteratif Quality Assurance pada metodologi CRISP-ML(Q) (tahap Evaluation -> Model/Rule Refinement -> Re-Evaluation), "
        "pengujian awal mendeteksi satu celah leksikal pada gelar pendidikan tinggi vokasi terapan Indonesia "
        "(kasus uji: 'Bdn. Siti Aminah, S.Tr.Keb.'). Sebelum pembaruan, akhiran 'S.Tr.Keb.' tidak tercakup dalam kamus "
        "BACK_TITLES sehingga ikut tersisa sebagai 'Siti Aminah S.Tr.Keb'.",
    )
    add_body_paragraph(
        doc,
        "Tindakan perbaikan dilakukan secara terarah pada modul src/transform/ner_author.py dengan menambahkan daftar "
        "gelar vokasi terapan (S.Tr.Keb., S.Tr.Kep., S.Tr.Kom., S.Tr.T., S.Tr.Ak., S.Tr.Gz., S.Tr.Farm., S.Tr.Kes., M.Tr.Kom., dll.) "
        "serta pola ekspresi reguler umum ^(?:s|m|dr)\\.tr\\.[a-z0-9\\-]+(?:\\([a-z0-9\\-]+\\))?\\.?$ pada fungsi _is_back_title(). "
        "Pendekatan Rule-Based Lexical + Regex NER memungkinkan peningkatan kualitas secara deterministik dan instan "
        "tanpa memerlukan pelatihan ulang (retraining) bobot neural network maupun akselerasi GPU.",
    )
    build_styled_table(
        doc,
        headers=["Metrik Evaluasi AuthorNormalizer", "Sebelum Pembaruan (v2.0 Awal)", "Sesudah Pembaruan Kamus Vokasi", "Delta Peningkatan"],
        rows=[
            ["Jumlah Kasus Uji Korpus", "30 sampel", "30 sampel", "Konsisten"],
            ["Kecocokan Sempurna (Exact Match)", "29 / 30 sampel", "30 / 30 sampel", "+1 kasus valid"],
            ["Precision / Recall / F1-Score", "0.9667 (96,67%)", "1.0000 (100,00%)", "+0.0333 (+3,33%)"],
            ["Hasil Uji 'Bdn. Siti Aminah, S.Tr.Keb.'", "FAIL ('Siti Aminah S.Tr.Keb')", "PASS ('Siti Aminah')", "Terselesaikan 100%"],
            ["Kebutuhan Retraining & GPU", "Tidak Diperlukan (Rule-Based)", "Tidak Diperlukan (Rule-Based)", "Zero Training Cost"],
        ],
        col_widths=[2.1, 1.6, 1.7, 1.3],
    )

    # -------------------------------------------------------------------------
    # BAGIAN 4: RINCIAN PROFILING END-TO-END PIPELINE (UIM 2020-2026)
    # -------------------------------------------------------------------------
    add_styled_heading(doc, "4. Rincian Profiling End-to-End Pipeline (Studi Kasus: UIM 2020–2026)", level=1)
    add_body_paragraph(
        doc,
        "Pengujian alur lengkap Extract–Transform–Load dijalankan menggunakan kueri target 'Universitas Islam Madura' "
        "pada rentang tahun terbit 2020–2026 dengan batas maksimal 300 rekod per sumber pangkalan data ilmiah.",
    )

    add_styled_heading(doc, "4.1. Ringkasan Volume Data, Deduplikasi, & Cakupan Atribut Katalogisasi", level=2)
    build_styled_table(
        doc,
        headers=["Parameter Audit Pipeline", "Kuantitas / Nilai Aktual", "Keterangan Teknis"],
        rows=[
            ["Total Data Mentah Diserap", "383 rekod", "OpenAlex: 300 rekod | Crossref: 83 rekod"],
            ["Lolos DataCleaner & Filter Tahun 2020–2026", "358 rekod", "25 rekod di luar rentang tahun / tidak lolos filter disaring"],
            ["Total Duplikat Dieliminasi (2 Lapis)", "19 rekod (5,31%)", "Lapis 1 (DOI Normalisasi): 18 | Lapis 2 (Fuzzy >= 88%): 1"],
            ["Total Data Unik Final Diekspor", "339 rekod", "100% lolos validasi kontrak Pydantic v2"],
            ["Distribusi per document_type", "Jurnal: 310 | Prosiding: 29", "Jurnal (91,45%) | Prosiding (8,55%)"],
            ["Cakupan Field: publisher", "316 / 339 rekod (93,22%)", "Crossref publisher & OpenAlex host_organization_name"],
            ["Cakupan Field: physical_description", "288 / 339 rekod (84,96%)", "Format 'hlm. X-Y' dan halaman tunggal 'hlm. X'"],
            ["Cakupan Field: language", "287 / 339 rekod (84,66%)", "Normalisasi kode ISO ke Bahasa Indonesia"],
            ["Cakupan Field: journal_focus", "276 / 339 rekod (81,42%)", "Pemetaan primary_topic/concepts/subject ke label Indonesia"],
            ["Kepatuhan Skema 18 Atribut & Status", "100.0% (339/339) | Status: 0", "Seluruh 12 atribut katalogisasi + 6 teknis terpenuhi"],
        ],
        col_widths=[2.3, 1.9, 2.5],
    )

    add_styled_heading(doc, "4.2. Breakdown Waktu Eksekusi per Fase & Penggunaan Memori (RAM)", level=2)
    build_styled_table(
        doc,
        headers=["Fase Pemrosesan Pipeline", "Durasi Aktual (Detik)", "Proporsi Waktu", "Metrik Efisiensi"],
        rows=[
            ["1. Extract (OpenAlex + Crossref API)", "38.7901 s", "95,85%", "Network I/O Bound (Polite Pool 5,0 req/s)"],
            ["2. Transform (Cleaner, NER, 18 Atribut, Dedup)", "1.5888 s", "3,93%", "Kecepatan rata-rata: 4.438 ms / dokumen"],
            ["3. Load (Validasi 18 Atribut & Ekspor JSON)", "0.0902 s", "0,22%", "Serialisasi & penulisan berkas disk instan"],
            ["TOTAL END-TO-END & PEAK RAM", "40.4692 s", "100,00%", "Puncak Alokasi Memori (Heap): 34.65 MB"],
        ],
        col_widths=[2.3, 1.35, 1.05, 2.0],
    )

    # -------------------------------------------------------------------------
    # BAGIAN 5: EVALUASI RESPONS DASHBOARD LOKAL FASTAPI
    # -------------------------------------------------------------------------
    add_styled_heading(doc, "5. Evaluasi Respons Dashboard Lokal FastAPI", level=1)
    add_body_paragraph(
        doc,
        "Pengujian responsivitas server web dilakukan secara terkontrol menggunakan fastapi.testclient.TestClient "
        "sebanyak 10 iterasi berturut-turut untuk memvalidasi performa rendering tabel katalogisasi interaktif "
        "serta streaming berkas unduhan JSON.",
    )
    build_styled_table(
        doc,
        headers=["Endpoint Target", "Status HTTP (10x)", "Mean (ms)", "P95 (ms)", "Keterangan / Payload"],
        rows=[
            ["GET / (Web Dashboard)", "200 OK (10/10)", "18.32 ms", "22.70 ms", "Min 13.40 – Max 23.39 ms (HTML5 + Tabel + Modal)"],
            ["GET /download-json", "200 OK (10/10)", "17.36 ms", "21.88 ms", "Ukuran Berkas JSON Aktif: 156.84 KB"],
        ],
        col_widths=[1.55, 1.15, 0.85, 0.85, 2.3],
    )

    # -------------------------------------------------------------------------
    # BAGIAN 6: KESIMPULAN KELAYAKAN SISTEM & LAMPIRAN
    # -------------------------------------------------------------------------
    add_styled_heading(doc, "6. Kesimpulan Kelayakan Sistem", level=1)
    add_bullet(
        doc,
        "Seluruh 14 indikator KPI pengujian performa dan audit mutu sistem v2.0 berstatus PASS dengan 0 kasus gagal.",
        bold_prefix="Kelulusan Penuh KPI: ",
    )
    add_bullet(
        doc,
        "AuthorNormalizer mencapai Precision 1.0000, Recall 1.0000, dan F1-Score 1.0000 (30/30 kasus uji) serta berhasil menangani seluruh 5 kasus tepi tanpa merusak nama bermarga bertanda hubung rapat.",
        bold_prefix="Kualitas Ekstraksi Entitas Optimal: ",
    )
    add_bullet(
        doc,
        "Pipeline mampu menyerap 383 rekod mentah dan mengekspor 339 dokumen unik berstandar penuh 18 atribut (100% patuh skema Pydantic v2, 0 atribut legacy 'status') dengan kecepatan transformasi 4.438 ms/dokumen dan puncak penggunaan memori hanya 34.65 MB.",
        bold_prefix="Efisiensi Memori & Komputasi: ",
    )
    add_bullet(
        doc,
        "Antarmuka dashboard FastAPI terbukti ultra-responsif (< 23 ms pada persentil ke-95) sehingga dinyatakan LAYAK PRODUKSI (Production Ready) untuk mendukung kegiatan panen dan kurasi metadata perpustakaan digital UIM.",
        bold_prefix="Siap Operasional: ",
    )

    # Bagian Kosong untuk Lampiran Screenshot Manual
    add_styled_heading(doc, "[Lampiran: Tangkapan Layar Uji Manual Dashboard FastAPI — Opsi B]", level=1)
    lampiran_box = doc.add_table(rows=1, cols=1)
    lampiran_box.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(lampiran_box, border_color="94A3B8")
    cell = lampiran_box.rows[0].cells[0]
    cell.width = Inches(6.7)
    set_cell_shading(cell, "F8FAFC")
    set_cell_margins(cell, top=360, bottom=360, left=200, right=200)
    p_lamp = cell.paragraphs[0]
    p_lamp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_lamp.paragraph_format.space_before = Pt(30)
    p_lamp.paragraph_format.space_after = Pt(30)
    r_lamp = p_lamp.add_run(
        "[Area Kosong — Tempelkan Tangkapan Layar (Screenshot) Pengujian Manual Dashboard FastAPI / Panel Detail Katalog di Sini]"
    )
    r_lamp.italic = True
    r_lamp.font.name = "Calibri"
    r_lamp.font.size = Pt(10)
    r_lamp.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    return OUT_DOCX


if __name__ == "__main__":
    path = generate_docx_report()
    print(f"[BERHASIL] Laporan Word dibuat di: {path}")
