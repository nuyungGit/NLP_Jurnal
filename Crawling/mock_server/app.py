"""
mock_server/app.py
==================
Server tiruan (Mock Server) berbasis FastAPI yang mensimulasikan endpoint
API Web Utama Laravel UIM: POST /api/crawling/import.

Dilengkapi dengan Web GUI Dashboard (GET /) berbasis Bootstrap CSS untuk
memvisualisasikan data hasil panen (harvester) secara langsung di peramban web.
"""

import os
import json
import html
from collections import Counter
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import uuid
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from src.load.schema import BatchImportPayload
from pipeline import _async_run_pipeline

# Muat variabel lingkungan dari .env jika tersedia
load_dotenv()

EXPECTED_TOKEN = os.getenv("LARAVEL_API_TOKEN", "mock_secret_token_uim_2026")
# Daftar token yang diizinkan (termasuk token pengujian test_token_123)
ALLOWED_TOKENS = {EXPECTED_TOKEN, "test_token_123", "mock_secret_token_uim_2026"}

# Lokasi berkas output file JSON hasil ekspor mandiri (standalone)
BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_FILE = OUTPUT_DIR / "metadata_uim.json"

# Variabel global untuk melacak berkas ekspor aktif terbaru
current_export_file: Optional[Path] = None


def get_latest_export_file() -> Path:
    """
    Melacak berkas JSON terbaru yang dihasilkan.
    Prioritas:
    1. current_export_file (jika disetel dari hasil pipeline dan berkas ada).
    2. Berkas di OUTPUT_FILE jika OUTPUT_FILE di-override keluar dari OUTPUT_DIR (misal monkeypatch pytest).
    3. Berkas metadata_*.json di folder output/ dengan waktu modifikasi terbaru.
    4. Fallback ke OUTPUT_FILE default (metadata_uim.json).
    """
    global current_export_file
    if current_export_file and current_export_file.exists():
        return current_export_file

    # Dukungan monkeypatch pengujian (misal saat OUTPUT_FILE diarahkan ke tmp_path)
    if OUTPUT_FILE.parent != OUTPUT_DIR:
        return OUTPUT_FILE

    if OUTPUT_DIR.exists():
        candidates = [
            f for f in OUTPUT_DIR.glob("metadata_*.json")
            if f.is_file() and f.stat().st_size > 0
        ]
        if candidates:
            candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return candidates[0]

    return OUTPUT_FILE


class CrawlRequestPayload(BaseModel):
    query: str = Field(default="Universitas Islam Madura", description="Kata kunci pencarian institusi atau afiliasi")
    tahun_awal: int = Field(default=2000, description="Tahun awal publikasi")
    tahun_akhir: int = Field(default=2026, description="Tahun akhir publikasi")
    max_records: int = Field(default=300, ge=1, le=1000, description="Batas penarikan rekod maksimal")


DOCUMENT_TYPE_CANONICAL: Dict[str, str] = {
    "jurnal": "Jurnal",
    "journal": "Jurnal",
    "journal-article": "Jurnal",
    "prosiding": "Prosiding",
    "proceedings": "Prosiding",
    "proceedings-article": "Prosiding",
    "conference": "Prosiding",
    "buku": "Buku",
    "book": "Buku",
    "book-chapter": "Buku",
    "monograph": "Buku",
    "skripsi": "Skripsi",
    "thesis": "Skripsi",
    "dissertation": "Disertasi",
    "laporan": "Laporan",
    "report": "Laporan",
    "paten": "Paten",
    "patent": "Paten",
}


def format_document_type(raw_type: Optional[str]) -> str:
    """
    Menormalkan dan merapikan kapitalisasi nilai document_type.
    Contoh: 'jurnal' -> 'Jurnal', 'proceedings-article' -> 'Prosiding', 'buku' -> 'Buku'.
    """
    if not raw_type or not str(raw_type).strip():
        return "Lainnya"
    cleaned = str(raw_type).strip().lower().replace("_", "-")
    if cleaned in DOCUMENT_TYPE_CANONICAL:
        return DOCUMENT_TYPE_CANONICAL[cleaned]
    # Fallback kapitalisasi rapi untuk kategori kustom apa pun yang muncul di dataset
    return cleaned.replace("-", " ").title()


def get_doc_type_theme(label: str) -> Dict[str, str]:
    """
    Menentukan ikon Bootstrap Icons dan kelas warna badge pastel
    berdasarkan label jenis dokumen.
    """
    lbl_lower = label.lower()
    if "jurnal" in lbl_lower:
        return {"icon": "bi-journal-text", "badge_class": "badge-type-sky", "filter_key": "jurnal"}
    elif "prosiding" in lbl_lower or "proceedings" in lbl_lower:
        return {"icon": "bi-file-earmark-slides", "badge_class": "badge-type-purple", "filter_key": "prosiding"}
    elif "buku" in lbl_lower or "book" in lbl_lower:
        return {"icon": "bi-book", "badge_class": "badge-type-amber", "filter_key": "buku"}
    elif "skripsi" in lbl_lower or "thesis" in lbl_lower:
        return {"icon": "bi-mortarboard", "badge_class": "badge-type-emerald", "filter_key": "skripsi"}
    elif "laporan" in lbl_lower or "report" in lbl_lower:
        return {"icon": "bi-file-earmark-ruled", "badge_class": "badge-type-indigo", "filter_key": "laporan"}
    elif "paten" in lbl_lower or "patent" in lbl_lower:
        return {"icon": "bi-award", "badge_class": "badge-type-rose", "filter_key": "paten"}
    else:
        return {"icon": "bi-file-earmark-text", "badge_class": "badge-type-slate", "filter_key": lbl_lower}


app = FastAPI(
    title="Laravel Web UIM - Mock API Server & Dashboard",
    description="Simulasi endpoint API Laravel dan GUI Dashboard untuk visualisasi hasil crawling metadata publikasi.",
    version="1.2.0"
)

# Mount folder static untuk melayani aset publik seperti logo_uim.png
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# 1. Variabel list in-memory untuk menyimpan sementara seluruh data hasil panen (fallback/kompatibilitas)
imported_data: List[Dict[str, Any]] = []
# Alias untuk kompatibilitas pengujian
RECEIVED_DATABASE = imported_data


def load_records_from_storage() -> List[Dict[str, Any]]:
    """
    Membaca data metadata publikasi langsung dari berkas lokal metadata_*.json aktif.
    Jika berkas belum ada, fallback ke variabel memori imported_data (kompatibilitas pengujian).
    """
    active_file = get_latest_export_file()
    if active_file.exists():
        try:
            with open(active_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
                elif isinstance(data, dict) and "items" in data:
                    return data["items"]
        except Exception as err:
            print(f"[Warning] Gagal membaca berkas {active_file}: {err}")
    return imported_data


@app.get("/", response_class=HTMLResponse)
def dashboard_view():
    """
    Endpoint GET / yang mengembalikan HTMLResponse berisi Dashboard GUI
    bertema modern minimalis aesthetic: latar Muted Lavender Gray (#F4F3F6),
    font Plus Jakarta Sans, kontrol crawling di urutan pertama, kartu ringkasan ramping,
    serta tabel interaktif dengan live search dan filter kategori client-side.
    """
    active_file = get_latest_export_file()
    active_filename = active_file.name
    records = load_records_from_storage()
    total_records = len(records)

    # Hitung rentang tahun publikasi dari data yang tersedia
    years = [
        int(item["year"]) for item in records
        if item.get("year") and str(item.get("year")).isdigit() and int(item["year"]) > 0
    ]
    if years:
        min_year = min(years)
        max_year = max(years)
        year_range_display = f"{min_year} – {max_year}" if min_year != max_year else str(min_year)
        year_subtext = f"Sumber: OpenAlex &amp; Crossref ({len(years)} publikasi)"
    else:
        year_range_display = "-"
        year_subtext = "Belum ada data publikasi"

    # Hitung akumulasi jumlah per jenis dokumen secara dinamis menggunakan collections.Counter
    doc_type_counter = Counter()
    for item in records:
        raw_dt = item.get("document_type")
        label = format_document_type(raw_dt)
        doc_type_counter[label] += 1

    # Pastikan kategori utama (Jurnal, Prosiding, Buku) tetap tertangani rapi
    MAIN_CATEGORIES = ["Jurnal", "Prosiding", "Buku"]
    for cat in MAIN_CATEGORIES:
        if cat not in doc_type_counter:
            doc_type_counter[cat] = 0

    # Urutkan dari jumlah terbanyak (most_common()); jika jumlah sama, urutkan berdasarkan abjad
    sorted_doc_types = sorted(doc_type_counter.items(), key=lambda x: (-x[1], x[0]))

    # Bangun barisan kartu ringkasan kecil / badge modern akumulasi jenis dokumen
    doc_type_badges_html = ""
    for label, count in sorted_doc_types:
        theme = get_doc_type_theme(label)
        doc_type_badges_html += f"""
        <div class="doc-type-pill {theme['badge_class']}" onclick="filterByDocType('{theme['filter_key']}')" title="Klik untuk memfilter {html.escape(label)} di tabel" role="button">
            <i class="bi {theme['icon']} me-1"></i>
            <span class="doc-type-label">{html.escape(label)}:</span>
            <span class="doc-type-count">{count}</span>
        </div>
        """

    # Bangun baris tabel HTML dinamis dengan data attributes untuk live search & filter
    table_rows = ""
    catalog_items_payload: List[Dict[str, Any]] = []
    if total_records == 0:
        table_rows = f"""
        <tr>
            <td colspan="5" class="text-center py-5">
                <div class="empty-state-wrapper py-4">
                    <div class="icon-circle-lg icon-circle-sky mx-auto mb-3" style="width: 72px; height: 72px; font-size: 1.8rem;">
                        <i class="bi bi-inbox-fill"></i>
                    </div>
                    <h5 class="fw-semibold text-slate-800 mb-2">Belum Ada Data Hasil Panen</h5>
                    <p class="text-slate-500 small mb-3" style="max-width: 480px; margin: 0 auto; line-height: 1.6;">
                        Berkas <code>output/{active_filename}</code> belum tersedia. Silakan jalankan pipeline ETL di terminal untuk mengekspor metadata:
                    </p>
                    <div class="d-inline-block">
                        <code class="code-pill">python pipeline.py</code>
                    </div>
                </div>
            </td>
        </tr>
        """
    else:
        for idx, item in enumerate(records, 1):
            raw_title = str(item.get("title", "-"))
            title = html.escape(raw_title)
            authors_list = item.get("authors", [])
            if isinstance(authors_list, list):
                authors_clean = html.escape(", ".join(authors_list))
            else:
                authors_clean = html.escape(str(authors_list))

            year = item.get("year", "-")
            raw_type = str(item.get("document_type", "jurnal")).lower()
            doc_type = html.escape(raw_type)
            source = html.escape(str(item.get("source", "Crossref")))
            url = item.get("url", "#")
            doi = item.get("doi")

            # Atribut katalogisasi perpustakaan (safe & optional)
            edition = item.get("edition")
            journal_focus = item.get("journal_focus")
            isbn = item.get("isbn")
            publisher = item.get("publisher")
            publish_place = item.get("publish_place")
            physical_description = item.get("physical_description")
            language = item.get("language")
            subjects_list = item.get("subjects") or item.get("keywords") or []
            if not isinstance(subjects_list, list):
                subjects_list = [str(subjects_list)]
            affiliations_list = item.get("affiliations") or []
            if not isinstance(affiliations_list, list):
                affiliations_list = [str(affiliations_list)]
            abstract_text = item.get("abstract")

            catalog_items_payload.append({
                "title": raw_title,
                "authors": ", ".join(authors_list) if isinstance(authors_list, list) else str(authors_list),
                "edition": edition,
                "journal_focus": journal_focus,
                "isbn": isbn,
                "publisher": publisher,
                "year": year,
                "publish_place": publish_place,
                "physical_description": physical_description,
                "subjects": [str(s) for s in subjects_list if s],
                "language": language,
                "abstract": abstract_text,
                "doi": doi,
                "url": url,
                "source": item.get("source", "Crossref"),
                "document_type": format_document_type(raw_type),
                "affiliations": [str(a) for a in affiliations_list if a],
            })

            # Soft pastel badge styling untuk tipe dokumen
            badge_class = "badge-pastel-sky"
            if raw_type == "prosiding":
                badge_class = "badge-pastel-purple"
            elif raw_type == "buku":
                badge_class = "badge-pastel-amber"
            elif raw_type == "skripsi":
                badge_class = "badge-pastel-slate"

            # Badge tautan DOI kecil yang bisa diklik langsung ke https://doi.org/...
            if doi:
                doi_str = str(doi).strip()
                clean_doi_url = doi_str if doi_str.startswith("http") else f"https://doi.org/{doi_str}"
                doi_badge = f'<a href="{html.escape(clean_doi_url)}" target="_blank" rel="noopener noreferrer" class="badge-doi-link text-decoration-none me-2" title="Buka Digital Object Identifier (DOI)"><i class="bi bi-fingerprint me-1"></i>DOI: {html.escape(doi_str)}</a>'
            else:
                doi_badge = ''

            url_link = f'<a href="{html.escape(str(url))}" target="_blank" rel="noopener noreferrer" class="link-sky"><i class="bi bi-box-arrow-up-right me-1"></i>Buka Tautan</a>' if url and url != "#" else ''

            # Ringkasan visual atribut katalogisasi (Fokus Jurnal, Penerbit, ISBN, Bahasa, Deskripsi Fisik)
            catalog_badges = []
            if journal_focus:
                catalog_badges.append(
                    f'<span class="badge-catalog badge-cat-focus" title="Fokus Jurnal / Bidang Ilmu">'
                    f'<i class="bi bi-compass me-1"></i>{html.escape(str(journal_focus))}</span>'
                )
            if publisher:
                catalog_badges.append(
                    f'<span class="badge-catalog badge-cat-publisher" title="Penerbit">'
                    f'<i class="bi bi-building me-1"></i>{html.escape(str(publisher))}</span>'
                )
            if isbn:
                catalog_badges.append(
                    f'<span class="badge-catalog badge-cat-isbn" title="ISBN">'
                    f'<i class="bi bi-upc-scan me-1"></i>ISBN: {html.escape(str(isbn))}</span>'
                )
            if language:
                catalog_badges.append(
                    f'<span class="badge-catalog badge-cat-lang" title="Bahasa Publikasi">'
                    f'<i class="bi bi-translate me-1"></i>{html.escape(str(language))}</span>'
                )
            if physical_description:
                catalog_badges.append(
                    f'<span class="badge-catalog badge-cat-phys" title="Deskripsi Fisik">'
                    f'<i class="bi bi-file-earmark-ruled me-1"></i>{html.escape(str(physical_description))}</span>'
                )

            catalog_badges_html = ""
            if catalog_badges:
                catalog_badges_html = f'<div class="d-flex align-items-center flex-wrap gap-1 pt-2">{"".join(catalog_badges)}</div>'

            detail_btn = (
                f'<button type="button" class="btn-catalog-detail" '
                f'onclick="openCatalogDetail({idx - 1})" title="Lihat seluruh 12 atribut katalogisasi">'
                f'<i class="bi bi-card-list me-1"></i>Detail Katalog</button>'
            )

            title_search = html.escape(raw_title.lower())
            authors_search = html.escape(authors_clean.lower())
            meta_search_parts = [
                str(journal_focus or ""),
                str(publisher or ""),
                str(isbn or ""),
                str(language or ""),
                str(physical_description or ""),
            ]
            meta_search = html.escape(" ".join(meta_search_parts).lower())

            table_rows += f"""
            <tr class="publication-row" data-title="{title_search}" data-authors="{authors_search}" data-meta="{meta_search}" data-type="{raw_type}">
                <td class="text-center">
                    <span class="index-pill">{idx}</span>
                </td>
                <td>
                    <div class="item-title mb-1">{title}</div>
                    <div class="d-flex align-items-center flex-wrap gap-2 pt-1">
                        <span class="badge-source">{source}</span>
                        {doi_badge}
                        {url_link}
                        {detail_btn}
                    </div>
                    {catalog_badges_html}
                </td>
                <td>
                    <div class="d-flex align-items-center gap-2">
                        <div class="icon-circle-xs">
                            <i class="bi bi-person-fill"></i>
                        </div>
                        <span class="author-text">{authors_clean}</span>
                    </div>
                </td>
                <td class="text-center">
                    <span class="year-badge">{year}</span>
                </td>
                <td class="text-center">
                    <span class="badge-pill {badge_class}">{doc_type}</span>
                </td>
            </tr>
            """

    catalog_items_json = json.dumps(catalog_items_payload, ensure_ascii=False).replace("</", "<\\/")

    html_content = f"""
    <!DOCTYPE html>
    <html lang="id">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Dashboard Data Harvester UIM</title>
        <!-- Google Fonts: Plus Jakarta Sans (400, 500, 600, 700) & JetBrains Mono (400, 500), Fallback: Poppins -->
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
        <!-- Bootstrap 5.3.3 CSS -->
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <!-- Bootstrap Icons CDN -->
        <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css">
        <style>
            :root {{
                --bg-canvas: #F4F3F6; /* Soft Muted Lavender Gray (#F4F3F6), fallback: #F8FAFC */
                --bg-surface: #FFFFFF;
                --border-subtle: #E6E4EC;
                --border-light: #F1F0F5;
                --sky-soft: #F0F9FF;
                --sky-light: #E0F2FE;
                --sky-border: #BAE6FD;
                --sky-accent: #38BDF8;
                --sky-primary: #0EA5E9;
                --sky-dark: #0284C7;
                --text-main: #0F172A;
                --text-muted: #64748B;
                --text-subtle: #94A3B8;
                --card-shadow: 0 4px 20px rgba(15, 23, 42, 0.04);
                --card-shadow-hover: 0 8px 30px rgba(15, 23, 42, 0.07);
            }}

            *, body, input, button, select, textarea, table, th, td {{
                font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
                box-sizing: border-box;
            }}

            body {{
                background: linear-gradient(135deg, #EEF2FF 0%, #F8FAFC 50%, #E0F2FE 100%);
                background-attachment: fixed;
                color: var(--text-main);
                font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
                min-height: 100vh;
                -webkit-font-smoothing: antialiased;
            }}

            input, button, select, textarea {{
                font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            }}

            table, th, td {{
                font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            }}

            /* Modern Minimalist Card */
            .card-modern {{
                background: var(--bg-surface);
                border: 1px solid var(--border-subtle);
                border-radius: 16px;
                box-shadow: var(--card-shadow);
                transition: transform 0.2s ease, box-shadow 0.2s ease;
            }}

            .card-modern:hover {{
                box-shadow: var(--card-shadow-hover);
            }}

            /* Top Bar Header Modern Bergradasi */
            .navbar-header-gradient {{
                background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 55%, #0284C7 100%);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 18px;
                padding: 22px 28px;
                box-shadow: 0 10px 30px rgba(15, 23, 42, 0.16);
                color: #FFFFFF;
            }}

            .logo-circle-container {{
                width: 56px;
                height: 56px;
                border-radius: 50%;
                background-color: #FFFFFF;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                box-shadow: 0 4px 14px rgba(0, 0, 0, 0.18);
                flex-shrink: 0;
                overflow: hidden;
                padding: 4px;
            }}

            .uim-logo-img {{
                width: 48px;
                height: 48px;
                object-fit: contain;
                border-radius: 50%;
            }}

            .btn-header-refresh {{
                width: 42px;
                height: 42px;
                border-radius: 12px;
                background: rgba(255, 255, 255, 0.12);
                border: 1px solid rgba(255, 255, 255, 0.22);
                color: #FFFFFF;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                text-decoration: none;
                font-size: 1.15rem;
                transition: all 0.2s ease;
                backdrop-filter: blur(8px);
            }}

            .btn-header-refresh:hover {{
                background: rgba(255, 255, 255, 0.25);
                color: #FFFFFF;
                transform: rotate(45deg);
            }}

            /* Wadah Ikon */
            .icon-circle-lg {{
                width: 48px;
                height: 48px;
                border-radius: 14px;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                font-size: 1.35rem;
                flex-shrink: 0;
            }}

            .icon-circle-xs {{
                width: 24px;
                height: 24px;
                border-radius: 50%;
                background-color: var(--sky-light);
                color: var(--sky-primary);
                display: inline-flex;
                align-items: center;
                justify-content: center;
                font-size: 0.75rem;
                flex-shrink: 0;
            }}

            .icon-circle-sky {{
                background-color: var(--sky-light);
                color: var(--sky-dark);
            }}

            .icon-circle-yellow {{
                background-color: #FEF3C7;
                color: #92400E;
            }}

            .icon-circle-purple {{
                background-color: #EDE9FE;
                color: #6D28D9;
            }}

            /* Table Container Card */
            .table-card-header {{
                background: #FFFFFF;
                border-bottom: 1px solid var(--border-light);
            }}

            .table-card-footer {{
                background: #FFFFFF;
                border-top: 1px solid var(--border-light);
                font-size: 0.82rem;
                color: var(--text-subtle);
                display: flex;
                justify-content: space-between;
                align-items: center;
            }}

            .custom-table {{
                margin-bottom: 0;
                width: 100%;
                border-collapse: separate;
                border-spacing: 0;
            }}

            .custom-table thead th {{
                background-color: #FAF9FC;
                color: var(--text-muted);
                font-weight: 600;
                font-size: 0.72rem;
                text-transform: uppercase;
                letter-spacing: 0.06em;
                padding: 13px 20px;
                border-top: none;
                border-bottom: 1px solid var(--border-subtle);
            }}

            .custom-table tbody td {{
                padding: 16px 20px;
                vertical-align: middle;
                border-top: none;
                border-bottom: 1px solid var(--border-light);
                font-size: 0.88rem;
            }}

            .custom-table tbody tr {{
                transition: background-color 0.15s ease;
            }}

            .custom-table tbody tr:hover {{
                background-color: #F8FAFC;
            }}

            .custom-table tbody tr:last-child td {{
                border-bottom: none;
            }}

            /* Index Number Pill */
            .index-pill {{
                width: 30px;
                height: 30px;
                border-radius: 8px;
                background-color: #F1F0F5;
                color: var(--text-muted);
                font-weight: 600;
                font-size: 0.78rem;
                display: inline-flex;
                align-items: center;
                justify-content: center;
            }}

            /* Typography & Details */
            .item-title {{
                color: var(--text-main);
                font-weight: 600;
                font-size: 0.92rem;
                line-height: 1.45;
            }}

            .author-text {{
                color: #334155;
                font-weight: 500;
                font-size: 0.86rem;
            }}

            .year-badge {{
                font-weight: 600;
                color: var(--text-main);
                font-size: 0.9rem;
            }}

            .badge-doi-link {{
                display: inline-flex;
                align-items: center;
                background-color: #F1F5F9;
                color: #475569;
                font-family: 'JetBrains Mono', monospace;
                font-size: 0.72rem;
                font-weight: 500;
                padding: 3px 8px;
                border-radius: 6px;
                transition: all 0.15s ease;
            }}

            .badge-doi-link:hover {{
                background-color: var(--sky-light);
                color: var(--sky-primary);
                transform: translateY(-1px);
            }}

            .link-sky {{
                color: var(--sky-primary);
                font-weight: 500;
                font-size: 0.76rem;
                text-decoration: none;
                transition: color 0.15s ease;
            }}

            .link-sky:hover {{
                color: var(--sky-dark);
                text-decoration: underline;
            }}

            /* Badges & Pills Soft Pastel */
            .badge-pill {{
                display: inline-flex;
                align-items: center;
                padding: 5px 12px;
                border-radius: 9999px;
                font-size: 0.74rem;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.04em;
                border: none;
            }}

            .badge-pastel-sky {{
                background-color: var(--sky-light);
                color: var(--sky-dark);
            }}

            .badge-pastel-purple {{
                background-color: #EDE9FE;
                color: #6D28D9;
            }}

            .badge-pastel-amber {{
                background-color: #FEF3C7;
                color: #92400E;
            }}

            .badge-pastel-slate {{
                background-color: #F1F0F5;
                color: #475569;
            }}

            .badge-pastel-green {{
                background-color: #DCFCE7;
                color: #15803D;
            }}

            .badge-source {{
                background-color: #F1F0F5;
                color: #475569;
                font-size: 0.7rem;
                font-weight: 500;
                border-radius: 6px;
                padding: 2px 7px;
            }}

            /* Filter Category Pills */
            .filter-pill {{
                background-color: #FFFFFF;
                color: #64748B;
                border: 1px solid var(--border-subtle);
                border-radius: 9999px;
                padding: 5px 14px;
                font-size: 0.78rem;
                font-weight: 600;
                cursor: pointer;
                transition: all 0.2s ease;
            }}

            .filter-pill:hover {{
                background-color: #F8FAFC;
                color: var(--sky-primary);
                border-color: #BAE6FD;
            }}

            .filter-pill.active {{
                background-color: #E0F2FE;
                color: #0284C7;
                border-color: #38BDF8;
                box-shadow: 0 2px 8px rgba(56, 189, 248, 0.2);
            }}

            /* Tombol Aksi */
            .btn-pastel-sky {{
                background: linear-gradient(135deg, #E0F2FE 0%, #BAE6FD 100%);
                color: #0369A1;
                border: 1px solid #BAE6FD;
                border-radius: 12px;
                font-weight: 600;
                font-size: 0.85rem;
                padding: 9px 18px;
                text-decoration: none;
                display: inline-flex;
                align-items: center;
                gap: 6px;
                box-shadow: 0 2px 8px rgba(56, 189, 248, 0.15);
                transition: all 0.2s ease;
            }}

            .btn-pastel-sky:hover {{
                background: linear-gradient(135deg, #BAE6FD 0%, #7DD3FC 100%);
                color: #0284C7;
                transform: translateY(-1px);
                box-shadow: 0 4px 12px rgba(56, 189, 248, 0.25);
            }}

            .btn-pastel-icon {{
                width: 40px;
                height: 40px;
                border-radius: 12px;
                background-color: #FFFFFF;
                border: 1px solid var(--border-subtle);
                color: #64748B;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                text-decoration: none;
                transition: all 0.2s ease;
            }}

            .btn-pastel-icon:hover {{
                background-color: var(--sky-light);
                color: var(--sky-primary);
                border-color: var(--sky-border);
                transform: rotate(45deg);
            }}

            /* Form Controls */
            .custom-input {{
                background-color: #FAF9FC;
                border: 1px solid var(--border-subtle);
                border-radius: 12px;
                padding: 10px 16px;
                font-size: 0.88rem;
                font-weight: 500;
                color: #0F172A;
                transition: all 0.2s ease;
            }}

            .custom-input::placeholder {{
                color: #94A3B8;
                opacity: 1;
            }}

            .custom-input:focus {{
                background-color: #FFFFFF;
                border-color: #38BDF8;
                box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.15);
                outline: none;
            }}

            /* Indeterminate Progress Bar (Tinggi 3px, Aksen #0EA5E9) */
            .crawl-progress-bar {{
                position: absolute;
                top: 0;
                left: 0;
                right: 0;
                height: 3px;
                background-color: rgba(14, 165, 233, 0.12);
                overflow: hidden;
                display: none;
                border-top-left-radius: 16px;
                border-top-right-radius: 16px;
                z-index: 10;
            }}

            .crawl-progress-bar.active {{
                display: block;
            }}

            .crawl-progress-bar::after {{
                content: '';
                position: absolute;
                top: 0;
                left: -40%;
                width: 40%;
                height: 100%;
                background: #0EA5E9;
                box-shadow: 0 0 8px rgba(14, 165, 233, 0.6);
                border-radius: 3px;
                animation: crawlIndeterminate 1.4s cubic-bezier(0.4, 0, 0.2, 1) infinite;
            }}

            @keyframes crawlIndeterminate {{
                0% {{
                    left: -40%;
                }}
                100% {{
                    left: 100%;
                }}
            }}

            /* Floating Toast Notification (Pojok Kanan Bawah) */
            .floating-toast {{
                position: fixed;
                bottom: 24px;
                right: 24px;
                background: #FFFFFF;
                border: 1px solid var(--border-subtle);
                border-radius: 14px;
                box-shadow: 0 10px 25px -5px rgba(15, 23, 42, 0.12), 0 8px 10px -6px rgba(15, 23, 42, 0.08);
                padding: 12px 18px;
                display: flex;
                align-items: center;
                gap: 12px;
                z-index: 1080;
                transform: translateY(30px);
                opacity: 0;
                visibility: hidden;
                transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
                max-width: 400px;
            }}

            .floating-toast.show {{
                transform: translateY(0);
                opacity: 1;
                visibility: visible;
            }}

            .toast-icon-box {{
                width: 36px;
                height: 36px;
                border-radius: 10px;
                background: #DCFCE7;
                color: #16A34A;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                font-size: 1.15rem;
                flex-shrink: 0;
            }}

            .toast-icon-box.error {{
                background: #FEE2E2;
                color: #DC2626;
            }}

            .toast-content {{
                display: flex;
                flex-direction: column;
            }}

            .toast-title {{
                font-size: 0.88rem;
                font-weight: 600;
                color: #0F172A;
                line-height: 1.3;
            }}

            .toast-subtext {{
                font-size: 0.78rem;
                color: #64748B;
                margin-top: 2px;
            }}

            .custom-input-addon {{
                background-color: #F1F0F5;
                border: 1px solid var(--border-subtle);
                border-right: none;
                border-radius: 12px 0 0 12px;
                font-size: 0.9rem;
            }}

            .btn-pastel-crawl {{
                background: linear-gradient(135deg, #0284C7 0%, #2563EB 100%);
                color: #FFFFFF;
                border: none;
                border-radius: 12px;
                font-weight: 600;
                font-size: 0.88rem;
                padding: 11px 22px;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                gap: 8px;
                box-shadow: 0 4px 14px rgba(37, 99, 235, 0.28);
                transition: all 0.2s ease;
                cursor: pointer;
            }}

            .btn-pastel-crawl:hover:not(:disabled) {{
                background: linear-gradient(135deg, #0369A1 0%, #1D4ED8 100%);
                transform: translateY(-1px);
                box-shadow: 0 6px 18px rgba(37, 99, 235, 0.38);
            }}

            .btn-pastel-crawl:disabled {{
                opacity: 0.75;
                cursor: not-allowed;
                transform: none;
            }}

            /* Kartu Ringkasan Berdimensi dengan Aksen Pastel */
            .card-summary {{
                position: relative;
                overflow: hidden;
                transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.25s ease;
                background: #FFFFFF;
                border: 1px solid var(--border-subtle);
                border-radius: 16px;
                box-shadow: 0 4px 20px rgba(15, 23, 42, 0.04);
            }}

            .card-summary:hover {{
                transform: translateY(-2px);
                box-shadow: 0 10px 25px rgba(15, 23, 42, 0.08);
            }}

            .card-summary-sky {{
                border-top: 3.5px solid #0EA5E9;
                background: linear-gradient(180deg, rgba(240, 249, 255, 0.85) 0%, #FFFFFF 40%);
            }}

            .card-summary-indigo {{
                border-top: 3.5px solid #6366F1;
                background: linear-gradient(180deg, rgba(238, 242, 255, 0.85) 0%, #FFFFFF 40%);
            }}

            .card-summary-emerald {{
                border-top: 3.5px solid #10B981;
                background: linear-gradient(180deg, rgba(236, 253, 245, 0.85) 0%, #FFFFFF 40%);
            }}

            .icon-circle-indigo {{
                background-color: #E0E7FF;
                color: #4338CA;
            }}

            .icon-circle-emerald {{
                background-color: #D1FAE5;
                color: #047857;
            }}

            .btn-emerald-download {{
                background: linear-gradient(135deg, #059669 0%, #0D9488 100%);
                color: #FFFFFF;
                border: none;
                border-radius: 10px;
                font-weight: 600;
                font-size: 0.82rem;
                padding: 7px 16px;
                text-decoration: none;
                display: inline-flex;
                align-items: center;
                gap: 6px;
                box-shadow: 0 3px 10px rgba(13, 148, 136, 0.25);
                transition: all 0.2s ease;
            }}

            .btn-emerald-download:hover {{
                background: linear-gradient(135deg, #047857 0%, #0F766E 100%);
                color: #FFFFFF;
                transform: translateY(-1px);
                box-shadow: 0 5px 14px rgba(13, 148, 136, 0.35);
            }}

            .code-pill {{
                background-color: #F1F0F5;
                color: var(--sky-primary);
                padding: 5px 14px;
                border-radius: 9999px;
                font-size: 0.82rem;
                font-family: 'JetBrains Mono', monospace;
                font-weight: 500;
            }}

            /* Khusus tampilan nama file .json dan kode DOI */
            code, pre, .code-pill, .badge-doi-link, #exportFileNameDisplay, #footerExportFileName {{
                font-family: 'JetBrains Mono', monospace !important;
            }}

            .pulse-dot {{
                width: 7px;
                height: 7px;
                border-radius: 50%;
                background-color: #10B981;
                display: inline-block;
                box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.2);
            }}

            .text-slate-800 {{ color: #1E293B; }}
            .text-slate-500 {{ color: #64748B; }}
            .text-slate-400 {{ color: #94A3B8; }}

            /* Styling Akumulasi Jumlah Data per Jenis Dokumen */
            .doc-type-summary-card {{
                background: #FFFFFF;
                border: 1px solid var(--border-subtle);
                border-radius: 16px;
                box-shadow: 0 4px 20px rgba(15, 23, 42, 0.04);
            }}

            .doc-type-pill {{
                display: inline-flex;
                align-items: center;
                padding: 6px 14px;
                border-radius: 9999px;
                font-size: 0.82rem;
                font-weight: 500;
                transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
                cursor: pointer;
                user-select: none;
                box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03);
            }}

            .doc-type-pill:hover {{
                transform: translateY(-2px);
                box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08);
            }}

            .doc-type-pill .doc-type-label {{
                margin-right: 4px;
                font-weight: 600;
            }}

            .doc-type-pill .doc-type-count {{
                display: inline-flex;
                align-items: center;
                justify-content: center;
                min-width: 22px;
                padding: 1px 8px;
                border-radius: 9999px;
                font-weight: 700;
                font-size: 0.78rem;
                background: rgba(255, 255, 255, 0.9);
                box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
            }}

            .badge-type-sky {{
                background-color: #E0F2FE;
                color: #0369A1;
                border: 1px solid #BAE6FD;
            }}
            .badge-type-sky:hover {{
                background-color: #BAE6FD;
                color: #0284C7;
            }}

            .badge-type-purple {{
                background-color: #EDE9FE;
                color: #6D28D9;
                border: 1px solid #DDD6FE;
            }}
            .badge-type-purple:hover {{
                background-color: #DDD6FE;
                color: #5B21B6;
            }}

            .badge-type-amber {{
                background-color: #FEF3C7;
                color: #B45309;
                border: 1px solid #FDE68A;
            }}
            .badge-type-amber:hover {{
                background-color: #FDE68A;
                color: #92400E;
            }}

            .badge-type-emerald {{
                background-color: #DCFCE7;
                color: #15803D;
                border: 1px solid #BBF7D0;
            }}
            .badge-type-emerald:hover {{
                background-color: #BBF7D0;
                color: #166534;
            }}

            .badge-type-indigo {{
                background-color: #E0E7FF;
                color: #4338CA;
                border: 1px solid #C7D2FE;
            }}
            .badge-type-indigo:hover {{
                background-color: #C7D2FE;
                color: #3730A3;
            }}

            .badge-type-rose {{
                background-color: #FFE4E6;
                color: #BE123C;
                border: 1px solid #FECDD3;
            }}
            .badge-type-rose:hover {{
                background-color: #FECDD3;
                color: #9F1239;
            }}

            .badge-type-slate {{
                background-color: #F1F5F9;
                color: #475569;
                border: 1px solid #E2E8F0;
            }}
            .badge-type-slate:hover {{
                background-color: #E2E8F0;
                color: #334155;
            }}

            /* Badge Atribut Katalogisasi Perpustakaan di Baris Tabel */
            .badge-catalog {{
                display: inline-flex;
                align-items: center;
                padding: 2px 8px;
                border-radius: 6px;
                font-size: 0.71rem;
                font-weight: 500;
                line-height: 1.4;
            }}

            .badge-cat-focus {{
                background-color: #EFF6FF;
                color: #1D4ED8;
                border: 1px solid #DBEAFE;
            }}

            .badge-cat-publisher {{
                background-color: #F5F3FF;
                color: #6D28D9;
                border: 1px solid #EDE9FE;
            }}

            .badge-cat-isbn {{
                background-color: #FFFBEB;
                color: #B45309;
                border: 1px solid #FEF3C7;
                font-family: 'JetBrains Mono', monospace;
            }}

            .badge-cat-lang {{
                background-color: #ECFDF5;
                color: #047857;
                border: 1px solid #D1FAE5;
            }}

            .badge-cat-phys {{
                background-color: #F8FAFC;
                color: #475569;
                border: 1px solid #E2E8F0;
            }}

            .btn-catalog-detail {{
                background-color: #F8FAFC;
                color: #334155;
                border: 1px solid #E2E8F0;
                border-radius: 6px;
                font-size: 0.71rem;
                font-weight: 600;
                padding: 2px 8px;
                cursor: pointer;
                transition: all 0.15s ease;
            }}

            .btn-catalog-detail:hover {{
                background-color: #E0F2FE;
                color: #0369A1;
                border-color: #BAE6FD;
            }}

            .catalog-modal-label {{
                font-size: 0.75rem;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.04em;
                color: #64748B;
            }}

            .catalog-modal-value {{
                font-size: 0.9rem;
                color: #1E293B;
                word-break: break-word;
            }}
        </style>
    </head>
    <body>
        <div class="container-fluid px-4 py-4" style="max-width: 1400px; margin: 0 auto;">
            <!-- Header Modern Bergradasi + Logo UIM -->
            <header class="navbar-header-gradient mb-4 d-flex flex-wrap justify-content-between align-items-center gap-3">
                <div class="d-flex align-items-center gap-3">
                    <div class="logo-circle-container">
                        <img src="/static/logo_uim.png" alt="Logo UIM" class="uim-logo-img" onerror="this.onerror=null; this.src='data:image/svg+xml;utf8,<svg xmlns=\'http://www.w3.org/2000/svg\' width=\'48\' height=\'48\' viewBox=\'0 0 24 24\' fill=\'%230284C7\'><path d=\'M12 3L1 9L12 15L21 10.09V17H23V9M5 13.18V17.18L12 21L19 17.18V13.18L12 17L5 13.18Z\'/></svg>';">
                    </div>
                    <div>
                        <h4 class="fw-bold mb-1 text-white" style="letter-spacing: -0.02em;">Dashboard Data Harvester UIM</h4>
                        <div style="color: #BAE6FD; font-size: 0.88rem; font-weight: 500;">Sistem Ekstraksi & Kurasi Metadata Publikasi Akademik</div>
                    </div>
                </div>
                <div class="d-flex align-items-center gap-2">
                    <a href="/" class="btn-header-refresh" title="Segarkan Data">
                        <i class="bi bi-arrow-clockwise"></i>
                    </a>
                </div>
            </header>

            <!-- 1. Panel Kontrol Parameter Crawling & ETL (Urutan Pertama) -->
            <div class="card-modern p-4 mb-4 position-relative overflow-hidden" id="crawlCard">
                <!-- Indeterminate Progress Bar (Tepi Atas Kartu) -->
                <div id="crawlProgressBar" class="crawl-progress-bar"></div>

                <div class="d-flex align-items-center mb-3 pb-2 border-bottom">
                    <div class="d-flex align-items-center gap-2">
                        <div class="icon-circle-xs icon-circle-sky">
                            <i class="bi bi-sliders"></i>
                        </div>
                        <h6 class="fw-bold mb-0 text-slate-800">Kontrol Parameter Crawling &amp; ETL</h6>
                    </div>
                </div>
                <form id="crawlForm" class="row g-3 align-items-end" onsubmit="event.preventDefault(); triggerCrawl();">
                    <div class="col-lg-5 col-md-12">
                        <label for="crawlQuery" class="form-label text-slate-500 small fw-semibold mb-1">Kata Kunci Afiliasi / Institusi</label>
                        <div class="input-group">
                            <span class="input-group-text custom-input-addon"><i class="bi bi-search text-slate-400"></i></span>
                            <input type="text" class="form-control custom-input" id="crawlQuery" name="query" placeholder="Universitas Islam Madura" required>
                        </div>
                    </div>
                    <div class="col-lg-2 col-md-4 col-6">
                        <label for="crawlTahunAwal" class="form-label text-slate-500 small fw-semibold mb-1">Tahun Awal</label>
                        <input type="number" class="form-control custom-input text-center" id="crawlTahunAwal" name="tahun_awal" value="2000" min="1900" max="2100" required>
                    </div>
                    <div class="col-lg-2 col-md-4 col-6">
                        <label for="crawlTahunAkhir" class="form-label text-slate-500 small fw-semibold mb-1">Tahun Akhir</label>
                        <input type="number" class="form-control custom-input text-center" id="crawlTahunAkhir" name="tahun_akhir" value="2026" min="1900" max="2100" required>
                    </div>
                    <div class="col-lg-3 col-md-4 col-12">
                        <button type="submit" id="btnCrawl" class="btn-pastel-crawl w-100">
                            <i class="bi bi-play-circle-fill fs-6" id="btnCrawlIcon"></i>
                            <span id="btnCrawlText">Mulai Crawling</span>
                        </button>
                    </div>
                </form>
            </div>

            <!-- 2. Kartu Statistik Ramping (Urutan Kedua) -->
            <div class="row g-3 mb-4">
                <!-- (a) Total Publikasi Bersih -->
                <div class="col-md-4">
                    <div class="card-modern card-summary card-summary-sky p-3 h-100 d-flex align-items-center justify-content-between">
                        <div>
                            <div class="text-slate-400 small fw-semibold text-uppercase" style="letter-spacing: 0.05em; font-size: 0.72rem;">Total Publikasi Bersih</div>
                            <div class="fs-3 fw-bold text-slate-800 my-1">{total_records}</div>
                            <div class="text-slate-500 small">Publikasi unik tersimpan dalam file JSON</div>
                        </div>
                        <div class="icon-circle-lg icon-circle-sky">
                            <i class="bi bi-database-check"></i>
                        </div>
                    </div>
                </div>

                <!-- (b) Rentang Tahun Terbit -->
                <div class="col-md-4">
                    <div class="card-modern card-summary card-summary-indigo p-3 h-100 d-flex align-items-center justify-content-between">
                        <div>
                            <div class="text-slate-400 small fw-semibold text-uppercase" style="letter-spacing: 0.05em; font-size: 0.72rem;">Rentang Tahun Terbit</div>
                            <div class="fs-3 fw-bold text-slate-800 my-1">{year_range_display}</div>
                            <div class="text-slate-500 small">{year_subtext}</div>
                        </div>
                        <div class="icon-circle-lg icon-circle-indigo">
                            <i class="bi bi-calendar-range"></i>
                        </div>
                    </div>
                </div>

                <!-- (c) File Ekspor Aktif -->
                <div class="col-md-4">
                    <div class="card-modern card-summary card-summary-emerald p-3 h-100 d-flex flex-column justify-content-between">
                        <div>
                            <div class="d-flex align-items-center justify-content-between mb-1">
                                <div class="text-slate-400 small fw-semibold text-uppercase" style="letter-spacing: 0.05em; font-size: 0.72rem;">File Ekspor Aktif &bull; Format Ekspor</div>
                                <div class="icon-circle-lg icon-circle-emerald">
                                    <i class="bi bi-file-earmark-code"></i>
                                </div>
                            </div>
                            <div class="fs-6 fw-bold text-slate-800 mb-1">JSON Siap Impor</div>
                            <div class="text-slate-500 small mb-2">
                                <code class="code-pill px-2 py-1" id="exportFileNameDisplay">{active_filename}</code>
                            </div>
                        </div>
                        <div class="pt-1">
                            <a href="/download-json" class="btn-emerald-download" id="btnDownloadCard" title="Unduh {active_filename}">
                                <i class="bi bi-download"></i> Download JSON
                            </a>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Akumulasi Jumlah Data per Jenis Dokumen (Di bawah Kartu Statistik Utama & Di atas Tabel Publikasi) -->
            <div class="card-modern doc-type-summary-card p-3 mb-4">
                <div class="d-flex flex-column flex-md-row align-items-md-center justify-content-between gap-3">
                    <div class="d-flex align-items-center gap-2">
                        <div class="icon-circle-xs icon-circle-sky">
                            <i class="bi bi-pie-chart-fill"></i>
                        </div>
                        <div>
                            <div class="text-slate-400 small fw-semibold text-uppercase" style="letter-spacing: 0.05em; font-size: 0.72rem;">Akumulasi Jenis Dokumen</div>
                            <div class="text-slate-700 small fw-bold">Distribusi Publikasi Berdasarkan Tipe Dokumen</div>
                        </div>
                    </div>
                    <div class="d-flex flex-wrap align-items-center gap-2" id="docTypeStatsContainer">
                        {doc_type_badges_html}
                    </div>
                </div>
            </div>

            <!-- 3. Tabel Publikasi Modern & Interaktif (Urutan Ketiga) -->
            <div class="card-modern overflow-hidden">
                <div class="table-card-header p-4 pb-3">
                    <div class="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-3">
                        <div>
                            <h5 class="fw-bold mb-0 text-slate-800">Daftar Publikasi Ilmiah Terpanen</h5>
                        </div>
                        <div class="d-flex align-items-center gap-2">
                            <span class="badge-pill badge-pastel-sky">
                                <i class="bi bi-cpu-fill me-1"></i>Auto-Harvested ETL
                            </span>
                            <span id="filteredCountBadge" class="badge-pill badge-pastel-slate">
                                Menampilkan {total_records} data
                            </span>
                        </div>
                    </div>

                    <!-- Bilah Filter Interaktif (Search Input + Category Pills) -->
                    <div class="row g-3 align-items-center pt-1">
                        <div class="col-md-5">
                            <div class="position-relative">
                                <div class="input-group">
                                    <span class="input-group-text custom-input-addon" style="border-radius: 12px 0 0 12px;">
                                        <i class="bi bi-search text-slate-400"></i>
                                    </span>
                                    <input type="text" id="tableSearchInput" class="form-control custom-input" style="border-radius: 0 12px 12px 0; padding-right: 36px;" placeholder="Cari judul atau nama penulis..." oninput="filterTable();">
                                </div>
                                <button type="button" class="btn btn-sm btn-link text-slate-400 position-absolute end-0 top-50 translate-middle-y me-2 p-0 border-0" style="z-index: 5; text-decoration: none;" onclick="clearSearch();" id="btnClearSearch" title="Hapus pencarian">
                                    <i class="bi bi-x-circle-fill"></i>
                                </button>
                            </div>
                        </div>
                        <div class="col-md-7">
                            <div class="d-flex align-items-center flex-wrap gap-2 justify-content-md-end" id="categoryPillContainer">
                                <span class="text-slate-400 small me-1"><i class="bi bi-funnel me-1"></i>Kategori:</span>
                                <button type="button" class="filter-pill active" data-type="all" onclick="setCategoryFilter('all', this)">Semua</button>
                                <button type="button" class="filter-pill" data-type="jurnal" onclick="setCategoryFilter('jurnal', this)">Jurnal</button>
                                <button type="button" class="filter-pill" data-type="prosiding" onclick="setCategoryFilter('prosiding', this)">Prosiding</button>
                                <button type="button" class="filter-pill" data-type="buku" onclick="setCategoryFilter('buku', this)">Buku</button>
                                <button type="button" class="filter-pill" data-type="skripsi" onclick="setCategoryFilter('skripsi', this)">Skripsi</button>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Tabel Publikasi -->
                <div class="table-responsive">
                    <table class="custom-table align-middle" id="publicationTable">
                        <thead>
                            <tr>
                                <th class="text-center" style="width: 60px;">No</th>
                                <th>Judul Publikasi</th>
                                <th style="min-width: 220px;">Penulis Bersih</th>
                                <th class="text-center" style="width: 100px;">Tahun</th>
                                <th class="text-center" style="width: 140px;">Tipe Dokumen</th>
                            </tr>
                        </thead>
                        <tbody id="tableBody">
                            {table_rows}
                            <tr id="noMatchRow" class="d-none">
                                <td colspan="5" class="text-center py-5">
                                    <div class="py-3">
                                        <div class="icon-circle-lg icon-circle-sky mx-auto mb-2" style="width: 52px; height: 52px; font-size: 1.3rem;">
                                            <i class="bi bi-search"></i>
                                        </div>
                                        <h6 class="fw-semibold text-slate-800 mb-1">Tidak Ada Publikasi yang Cocok</h6>
                                        <p class="text-slate-500 small mb-3">Coba gunakan kata kunci pencarian lain atau pilih kategori 'Semua'.</p>
                                        <button type="button" class="btn btn-sm btn-pastel-sky" onclick="resetAllFilters();">
                                            <i class="bi bi-arrow-counterclockwise"></i> Reset Filter
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>

                <div class="table-card-footer px-4 py-3">
                    <span>Portal Perpustakaan Digital UIM &bull; Fokus 2: Data Harvester &amp; Engineering</span>
                    <span>Format Ekspor: JSON Standalone (indent=2) &bull; Berkas: <code id="footerExportFileName">output/{active_filename}</code></span>
                </div>
            </div>
        </div>

        <!-- Modal Detail Katalogisasi Perpustakaan -->
        <div class="modal fade" id="catalogDetailModal" tabindex="-1" aria-labelledby="catalogDetailModalLabel" aria-hidden="true">
            <div class="modal-dialog modal-lg modal-dialog-centered modal-dialog-scrollable">
                <div class="modal-content" style="border-radius: 16px; border: 1px solid var(--border-subtle); box-shadow: 0 20px 50px rgba(15, 23, 42, 0.15);">
                    <div class="modal-header border-bottom px-4 py-3" style="background: linear-gradient(135deg, #F8FAFC 0%, #EFF6FF 100%); border-radius: 16px 16px 0 0;">
                        <div>
                            <div class="text-uppercase fw-semibold text-primary" style="font-size: 0.72rem; letter-spacing: 0.06em;">Panel Detail Katalogisasi</div>
                            <h5 class="modal-title fw-bold text-slate-800 mb-0" id="catalogDetailModalLabel">Metadata Lengkap Publikasi</h5>
                        </div>
                        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Tutup"></button>
                    </div>
                    <div class="modal-body px-4 py-3" id="catalogDetailModalBody">
                        <!-- Diisi dinamis oleh JavaScript -->
                    </div>
                    <div class="modal-footer border-top px-4 py-2 bg-light" style="border-radius: 0 0 16px 16px;">
                        <button type="button" class="btn btn-sm btn-secondary rounded-pill px-3" data-bs-dismiss="modal">Tutup</button>
                    </div>
                </div>
            </div>
        </div>

        <!-- Floating Toast Notification (Pojok Kanan Bawah) -->
        <div id="floatingToast" class="floating-toast">
            <div class="toast-icon-box" id="toastIconBox">
                <i class="bi bi-check2-circle" id="toastIcon"></i>
            </div>
            <div class="toast-content">
                <div class="toast-title" id="toastTitle">Metadata Berhasil Diperbarui</div>
                <div class="toast-subtext" id="toastSubtext">Memuat data terbaru ke tabel...</div>
            </div>
        </div>

        <!-- Bootstrap 5.3.3 JS Bundle -->
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>

        <!-- JavaScript Interaktif Crawl Trigger & Client-Side Filtering -->
        <script>
            const CATALOG_ITEMS = {catalog_items_json};
            let currentCategory = 'all';

            function escapeHtml(text) {{
                if (text === null || text === undefined) return '';
                return String(text)
                    .replace(/&/g, '&amp;')
                    .replace(/</g, '&lt;')
                    .replace(/>/g, '&gt;')
                    .replace(/"/g, '&quot;')
                    .replace(/'/g, '&#39;');
            }}

            function openCatalogDetail(index) {{
                const item = CATALOG_ITEMS[index];
                if (!item) return;
                const modalBody = document.getElementById('catalogDetailModalBody');
                if (!modalBody) return;

                const fmtVal = (v) => (v !== null && v !== undefined && String(v).trim() !== '')
                    ? escapeHtml(v)
                    : '<span class="text-slate-400 fst-italic">Belum tersedia</span>';

                const subjectsHtml = (Array.isArray(item.subjects) && item.subjects.length > 0)
                    ? item.subjects.map(s => `<span class="badge bg-light text-dark border me-1 mb-1">${{escapeHtml(s)}}</span>`).join('')
                    : '<span class="text-slate-400 fst-italic">Belum tersedia</span>';

                const affsHtml = (Array.isArray(item.affiliations) && item.affiliations.length > 0)
                    ? item.affiliations.map(a => `<div class="small text-slate-700">&bull; ${{escapeHtml(a)}}</div>`).join('')
                    : '<span class="text-slate-400 fst-italic">Belum tersedia</span>';

                const doiHtml = item.doi
                    ? `<a href="https://doi.org/${{encodeURIComponent(item.doi)}}" target="_blank" rel="noopener noreferrer" class="text-decoration-none font-monospace">${{escapeHtml(item.doi)}}</a>`
                    : '<span class="text-slate-400 fst-italic">Tidak ada</span>';

                const urlHtml = (item.url && item.url !== '#')
                    ? `<a href="${{escapeHtml(item.url)}}" target="_blank" rel="noopener noreferrer" class="text-decoration-none">${{escapeHtml(item.url)}}</a>`
                    : '<span class="text-slate-400 fst-italic">Tidak ada</span>';

                modalBody.innerHTML = `
                    <div class="mb-3 pb-2 border-bottom">
                        <div class="catalog-modal-label mb-1">Judul Publikasi</div>
                        <div class="fw-bold fs-6 text-slate-800">${{fmtVal(item.title)}}</div>
                    </div>
                    <div class="row g-3 mb-3">
                        <div class="col-md-6">
                            <div class="catalog-modal-label">Pengarang (Author NER)</div>
                            <div class="catalog-modal-value">${{fmtVal(item.authors)}}</div>
                        </div>
                        <div class="col-md-3 col-6">
                            <div class="catalog-modal-label">Tahun Terbit</div>
                            <div class="catalog-modal-value">${{fmtVal(item.year)}}</div>
                        </div>
                        <div class="col-md-3 col-6">
                            <div class="catalog-modal-label">Jenis Dokumen</div>
                            <div class="catalog-modal-value">${{fmtVal(item.document_type)}}</div>
                        </div>
                        <div class="col-md-4 col-6">
                            <div class="catalog-modal-label">Fokus Jurnal / Bidang</div>
                            <div class="catalog-modal-value">${{fmtVal(item.journal_focus)}}</div>
                        </div>
                        <div class="col-md-4 col-6">
                            <div class="catalog-modal-label">Bahasa</div>
                            <div class="catalog-modal-value">${{fmtVal(item.language)}}</div>
                        </div>
                        <div class="col-md-4 col-6">
                            <div class="catalog-modal-label">Deskripsi Fisik</div>
                            <div class="catalog-modal-value">${{fmtVal(item.physical_description)}}</div>
                        </div>
                        <div class="col-md-4 col-6">
                            <div class="catalog-modal-label">Penerbit</div>
                            <div class="catalog-modal-value">${{fmtVal(item.publisher)}}</div>
                        </div>
                        <div class="col-md-4 col-6">
                            <div class="catalog-modal-label">Tempat Terbit</div>
                            <div class="catalog-modal-value">${{fmtVal(item.publish_place)}}</div>
                        </div>
                        <div class="col-md-4 col-6">
                            <div class="catalog-modal-label">Edisi / ISBN</div>
                            <div class="catalog-modal-value">${{item.edition ? 'Ed. ' + escapeHtml(item.edition) : '-'}} / ${{item.isbn ? escapeHtml(item.isbn) : '-'}}</div>
                        </div>
                        <div class="col-md-6">
                            <div class="catalog-modal-label">Sumber &amp; DOI</div>
                            <div class="catalog-modal-value">${{fmtVal(item.source)}} &bull; ${{doiHtml}}</div>
                        </div>
                        <div class="col-md-6">
                            <div class="catalog-modal-label">Tautan URL</div>
                            <div class="catalog-modal-value small">${{urlHtml}}</div>
                        </div>
                    </div>
                    <div class="mb-3">
                        <div class="catalog-modal-label mb-1">Subjek / Kata Kunci</div>
                        <div>${{subjectsHtml}}</div>
                    </div>
                    <div class="mb-3">
                        <div class="catalog-modal-label mb-1">Afiliasi</div>
                        <div>${{affsHtml}}</div>
                    </div>
                    <div>
                        <div class="catalog-modal-label mb-1">Abstrak</div>
                        <div class="catalog-modal-value small bg-light p-3 rounded-3 border" style="line-height: 1.6;">${{fmtVal(item.abstract)}}</div>
                    </div>
                `;

                const modalEl = document.getElementById('catalogDetailModal');
                if (modalEl && window.bootstrap) {{
                    const modalInstance = bootstrap.Modal.getOrCreateInstance(modalEl);
                    modalInstance.show();
                }}
            }}

            function setCategoryFilter(category, btnElement) {{
                currentCategory = category;
                document.querySelectorAll('.filter-pill').forEach(btn => btn.classList.remove('active'));
                if (btnElement) btnElement.classList.add('active');
                filterTable();
            }}

            function filterByDocType(category) {{
                const targetPill = document.querySelector(`.filter-pill[data-type="${{category}}"]`);
                if (targetPill) {{
                    setCategoryFilter(category, targetPill);
                }} else {{
                    currentCategory = category;
                    document.querySelectorAll('.filter-pill').forEach(btn => btn.classList.remove('active'));
                    filterTable();
                }}
                const tableCard = document.querySelector('.table-card-header');
                if (tableCard) {{
                    tableCard.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
                }}
            }}

            function clearSearch() {{
                const searchInput = document.getElementById('tableSearchInput');
                if (searchInput) {{
                    searchInput.value = '';
                    filterTable();
                }}
            }}

            function resetAllFilters() {{
                const searchInput = document.getElementById('tableSearchInput');
                if (searchInput) searchInput.value = '';
                const allPill = document.querySelector('.filter-pill[data-type="all"]');
                setCategoryFilter('all', allPill);
            }}

            function filterTable() {{
                const searchInput = document.getElementById('tableSearchInput');
                const query = (searchInput ? searchInput.value : '').toLowerCase().trim();
                const rows = document.querySelectorAll('.publication-row');
                const noMatchRow = document.getElementById('noMatchRow');
                const countBadge = document.getElementById('filteredCountBadge');

                let visibleCount = 0;

                rows.forEach(row => {{
                    const title = (row.getAttribute('data-title') || '').toLowerCase();
                    const authors = (row.getAttribute('data-authors') || '').toLowerCase();
                    const meta = (row.getAttribute('data-meta') || '').toLowerCase();
                    const docType = (row.getAttribute('data-type') || '').toLowerCase();

                    const matchesSearch = !query || title.includes(query) || authors.includes(query) || meta.includes(query);
                    const matchesCategory = currentCategory === 'all' || docType === currentCategory;

                    if (matchesSearch && matchesCategory) {{
                        row.classList.remove('d-none');
                        visibleCount++;
                    }} else {{
                        row.classList.add('d-none');
                    }}
                }});

                if (noMatchRow) {{
                    if (visibleCount === 0 && rows.length > 0) {{
                        noMatchRow.classList.remove('d-none');
                    }} else {{
                        noMatchRow.classList.add('d-none');
                    }}
                }}

                if (countBadge) {{
                    countBadge.innerText = 'Menampilkan ' + visibleCount + ' data';
                }}
            }}

            function showToast(title, subtext, isError = false) {{
                const toast = document.getElementById('floatingToast');
                const toastTitle = document.getElementById('toastTitle');
                const toastSubtext = document.getElementById('toastSubtext');
                const toastIconBox = document.getElementById('toastIconBox');
                const toastIcon = document.getElementById('toastIcon');

                if (!toast) return;

                toastTitle.innerText = title;
                toastSubtext.innerText = subtext;

                if (isError) {{
                    toastIconBox.className = 'toast-icon-box error';
                    toastIcon.className = 'bi bi-exclamation-triangle-fill';
                }} else {{
                    toastIconBox.className = 'toast-icon-box';
                    toastIcon.className = 'bi bi-check2-circle';
                }}

                toast.classList.add('show');
            }}

            async function triggerCrawl() {{
                const btn = document.getElementById('btnCrawl');
                const btnText = document.getElementById('btnCrawlText');
                const btnIcon = document.getElementById('btnCrawlIcon');
                const progressBar = document.getElementById('crawlProgressBar');
                const queryInput = document.getElementById('crawlQuery');

                const query = queryInput.value.trim();
                const tahunAwal = parseInt(document.getElementById('crawlTahunAwal').value, 10);
                const tahunAkhir = parseInt(document.getElementById('crawlTahunAkhir').value, 10);

                if (!query) {{
                    queryInput.focus();
                    queryInput.reportValidity();
                    return;
                }}

                if (tahunAwal > tahunAkhir) {{
                    showToast('Validasi Gagal', 'Tahun awal tidak boleh lebih besar dari tahun akhir.', true);
                    return;
                }}

                // Nonaktifkan tombol, tampilkan animasi CSS spinner kecil di dalam tombol, dan ubah teks menjadi "Memanen data..."
                btn.disabled = true;
                btnIcon.className = 'spinner-border spinner-border-sm me-2';
                btnText.innerText = 'Memanen data...';

                // Tampilkan garis indeterminate progress bar tipis (tinggi 3px, #0EA5E9) di tepi atas kartu kontrol
                if (progressBar) {{
                    progressBar.classList.add('active');
                }}

                try {{
                    const response = await fetch('/api/crawl', {{
                        method: 'POST',
                        headers: {{
                            'Content-Type': 'application/json'
                        }},
                        body: JSON.stringify({{
                            query: query,
                            tahun_awal: tahunAwal,
                            tahun_akhir: tahunAkhir,
                            max_records: 300
                        }})
                    }});

                    const resData = await response.json();

                    if (response.ok && resData.success) {{
                        if (progressBar) {{
                            progressBar.classList.remove('active');
                        }}

                        if (resData.filename) {{
                            const exportEl = document.getElementById('exportFileNameDisplay');
                            if (exportEl) exportEl.innerText = resData.filename;
                            const footerEl = document.getElementById('footerExportFileName');
                            if (footerEl) footerEl.innerText = 'output/' + resData.filename;
                        }}

                        // Tampilkan floating toast notification estetik selama 3 detik sebelum me-refresh halaman
                        showToast('Metadata berhasil diperbarui', resData.message || 'Memuat data terbaru ke tabel...');

                        setTimeout(() => {{
                            window.location.reload();
                        }}, 3000);
                    }} else {{
                        throw new Error(resData.detail || resData.message || 'Gagal menjalankan proses crawling.');
                    }}
                }} catch (err) {{
                    if (progressBar) {{
                        progressBar.classList.remove('active');
                    }}
                    showToast('Gagal Memanen Data', err.message, true);
                    btn.disabled = false;
                    btnIcon.className = 'bi bi-play-circle-fill fs-6';
                    btnText.innerText = 'Mulai Crawling';
                }}
            }}
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content, status_code=200)


@app.post("/api/crawl", status_code=status.HTTP_200_OK)
async def trigger_crawling(payload: CrawlRequestPayload = CrawlRequestPayload()):
    """
    Endpoint untuk memicu proses ETL penarikan metadata publikasi ilmiah
    secara langsung dari web dashboard.
    Menggunakan async def dan await _async_run_pipeline agar tidak mengganggu event loop FastAPI.
    """
    try:
        summary = await _async_run_pipeline(
            query=payload.query,
            tahun_awal=payload.tahun_awal,
            tahun_akhir=payload.tahun_akhir,
            max_records=payload.max_records
        )
        output_file_str = summary.get("output_file")
        if output_file_str:
            global current_export_file
            current_export_file = Path(output_file_str)

        active_file = get_latest_export_file()

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "success": True,
                "message": f"Crawling & Cleaning berhasil! {summary.get('total_records', 0)} rekod unik tersimpan ke {active_file.name}.",
                "filename": active_file.name,
                "output_file": str(active_file),
                "summary": summary
            }
        )
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Terjadi kesalahan saat proses crawling: {str(err)}"
        )


@app.get("/download-json")
def download_json():
    """
    Endpoint GET /download-json yang memungkinkan pengguna mengunduh berkas
    JSON aktif terbaru menggunakan FileResponse dengan parameter filename dinamis.
    """
    active_file = get_latest_export_file()
    if not active_file.exists():
        # Fallback: jika ada data di imported_data tapi berkas belum ditulis ke disk, tuliskan
        if imported_data:
            active_file.parent.mkdir(parents=True, exist_ok=True)
            clean_export = [
                {k: v for k, v in item.items() if k != "status" and not k.startswith("_")}
                for item in imported_data
            ]
            with open(active_file, "w", encoding="utf-8") as f:
                json.dump(clean_export, f, indent=2, ensure_ascii=False)
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Berkas {active_file.name} belum tersedia. Silakan jalankan pipeline terlebih dahulu."
            )

    return FileResponse(
        path=str(active_file),
        filename=active_file.name,
        media_type="application/json"
    )


@app.get("/health")
def health_check():
    active_file = get_latest_export_file()
    records = load_records_from_storage()
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_stored": len(records),
        "file_exists": active_file.exists(),
        "file_path": str(active_file),
        "filename": active_file.name
    }


@app.post("/api/crawling/import", status_code=status.HTTP_200_OK)
def import_publications(
    payload: BatchImportPayload,
    authorization: str = Header(None)
):
    """
    2. Endpoint penerima batch publikasi dari Harvester ETL.
    Memeriksa Bearer Token, memvalidasi skema payload, dan menambahkan data
    ke list in-memory 'imported_data'.
    """
    # 1. Validasi Autentikasi Bearer Token
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header 'Authorization' dengan format Bearer Token wajib disertakan."
        )

    parts = authorization.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Format header Authorization harus berupa 'Bearer <token>'."
        )

    token = parts[1]
    if token not in ALLOWED_TOKENS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak valid atau tidak cocok."
        )

    # 2. Proses Batch Data Publikasi dan Tambahkan ke imported_data
    items = payload.items
    total_count = len(items)
    batch_id = f"batch_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    now_iso = datetime.now(timezone.utc).isoformat()

    for item in items:
        item_data = item.model_dump()
        item_data["_batch_id"] = batch_id
        item_data["_received_at"] = now_iso
        # Tambahkan ke variabel list in-memory imported_data
        imported_data.append(item_data)

    # 3. Kembalikan Respon HTTP 200 OK
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "success": True,
            "message": f"Berhasil menerima {total_count} data metadata publikasi dengan status pending.",
            "total_imported": total_count,
            "status": "pending",
            "batch_id": batch_id,
            "timestamp": now_iso
        }
    )


@app.get("/api/crawling/recent")
def get_recent_items(limit: int = 10):
    """
    Endpoint utilitas untuk melihat daftar publikasi yang baru saja diimpor ke mock server.
    """
    records = imported_data if imported_data else load_records_from_storage()
    normalized_recent = []
    for rec in records[-limit:]:
        item_copy = dict(rec)
        if "status" not in item_copy:
            item_copy["status"] = "pending"
        normalized_recent.append(item_copy)

    return {
        "total_count": len(records),
        "recent_items": normalized_recent
    }


@app.delete("/api/crawling/clear")
def clear_items():
    """
    Membersihkan database in-memory dan berkas penyimpanan untuk reset pengujian.
    """
    global current_export_file
    imported_data.clear()
    current_export_file = None
    if OUTPUT_FILE.exists():
        try:
            OUTPUT_FILE.unlink()
        except Exception:
            pass
    return {"message": "Database dan berkas penyimpanan berhasil dibersihkan."}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("mock_server.app:app", host="127.0.0.1", port=8000, reload=True)
