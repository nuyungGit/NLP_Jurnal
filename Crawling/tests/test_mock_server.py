"""
tests/test_mock_server.py
=========================
Pengujian unit untuk Mock API Server Laravel (mock_server/app.py).
Memverifikasi otentikasi Bearer Token dan penerimaan payload BatchImportPayload.
"""

import pytest
from fastapi.testclient import TestClient
from mock_server.app import app, EXPECTED_TOKEN

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_db(monkeypatch, tmp_path):
    # Isolasi pengujian ke berkas sementara agar tidak menghapus berkas produksi output/metadata_uim.json
    test_file = tmp_path / "metadata_uim.json"
    monkeypatch.setattr("mock_server.app.OUTPUT_FILE", test_file)
    client.delete("/api/crawling/clear")
    yield


def test_import_unauthorized_without_header():
    """
    Skenario: Request tanpa header Authorization harus ditolak (HTTP 401).
    """
    payload = {
        "items": [
            {
                "title": "Analisis Data Mining",
                "authors": ["Budi"],
                "year": 2026,
                "source": "Crossref",
                "url": "https://doi.org/10.123/456",
                "status": "pending"
            }
        ]
    }
    response = client.post("/api/crawling/import", json=payload)
    assert response.status_code == 401
    assert "Authorization" in response.json()["detail"]


def test_import_unauthorized_with_wrong_token():
    """
    Skenario: Request dengan token salah harus ditolak (HTTP 401).
    """
    payload = {
        "items": [
            {
                "title": "Analisis Data Mining",
                "authors": ["Budi"],
                "year": 2026,
                "source": "Crossref",
                "url": "https://doi.org/10.123/456",
                "status": "pending"
            }
        ]
    }
    headers = {"Authorization": "Bearer token_salah_123"}
    response = client.post("/api/crawling/import", json=payload, headers=headers)
    assert response.status_code == 401
    assert "tidak valid" in response.json()["detail"]


def test_import_success_with_valid_bearer_token():
    """
    Skenario: Request dengan Bearer token yang benar dan payload valid harus diterima (HTTP 200).
    """
    payload = {
        "items": [
            {
                "title": "Pemanfaatan Artificial Intelligence dalam Pendidikan Tinggi",
                "authors": ["Andi Wijaya", "Budi Susilo"],
                "year": 2026,
                "abstract": "Penelitian ini membahas tentang penerapan model bahasa besar (LLM)...",
                "doi": "10.1234/ai.2026.001",
                "source": "Crossref",
                "url": "https://doi.org/10.1234/ai.2026.001",
                "document_type": "jurnal",
                "keywords": ["Artificial Intelligence", "Pendidikan", "LLM"],
                "status": "pending"
            }
        ]
    }
    headers = {"Authorization": f"Bearer {EXPECTED_TOKEN}"}
    response = client.post("/api/crawling/import", json=payload, headers=headers)

    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert res_data["total_imported"] == 1
    assert res_data["status"] == "pending"
    assert "Berhasil menerima 1 data" in res_data["message"]


def test_dashboard_view_empty():
    """
    Skenario: Membuka dashboard saat belum ada data harus menampilkan empty state
    dengan styling modern soft pastel, font Poppins, dan aksen sky-blue.
    """
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    html_text = response.text
    assert "Dashboard Data Harvester UIM" in html_text
    assert "Poppins" in html_text
    assert "#F8FAFC" in html_text
    assert "Belum Ada Data Hasil Panen" in html_text


def test_dashboard_view_populated():
    """
    Skenario: Membuka dashboard saat sudah ada data yang diimpor harus menampilkan
    tabel publikasi dengan badge pastel, judul, penulis, tahun, dan tipe dokumen.
    """
    # 1. Masukkan data ke mock server
    payload = {
        "items": [
            {
                "title": "Studi Pengenalan Pola Citra Digital UIM",
                "authors": ["Dr. Ahmad Fauzi", "Siti Aminah, M.Kom."],
                "year": 2026,
                "source": "OpenAlex",
                "url": "https://doi.org/10.9999/uim.2026",
                "document_type": "jurnal",
                "status": "pending"
            }
        ]
    }
    client.post("/api/crawling/import", json=payload, headers={"Authorization": f"Bearer {EXPECTED_TOKEN}"})

    # 2. Akses dashboard
    response = client.get("/")
    assert response.status_code == 200
    html_text = response.text
    assert "Studi Pengenalan Pola Citra Digital UIM" in html_text
    assert "Dr. Ahmad Fauzi, Siti Aminah, M.Kom." in html_text
    assert "2026" in html_text
    assert "badge-pastel-sky" in html_text
    assert "Rentang Tahun Terbit" in html_text
    assert "Status</th>" not in html_text
    assert ">Pending<" not in html_text


def test_download_json_endpoint():
    """
    Skenario: Mengakses GET /download-json saat ada data harus mengembalikan FileResponse
    berisi file JSON dengan header Content-Type application/json dan bebas dari atribut status pending.
    """
    payload = {
        "items": [
            {
                "title": "Data Mining untuk Klasifikasi Dokumen",
                "authors": ["Budi Santoso"],
                "year": 2025,
                "source": "Crossref",
                "url": "https://doi.org/10.1234/mining.2025",
                "document_type": "jurnal",
                "status": "pending"
            }
        ]
    }
    post_res = client.post("/api/crawling/import", json=payload, headers={"Authorization": f"Bearer {EXPECTED_TOKEN}"})
    assert post_res.status_code == 200

    response = client.get("/download-json")
    assert response.status_code == 200
    assert "application/json" in response.headers["content-type"]
    assert "metadata_uim.json" in response.headers.get("content-disposition", "")
    downloaded_data = response.json()
    assert len(downloaded_data) == 1
    assert "status" not in downloaded_data[0]


def test_dashboard_has_download_json_and_export_card():
    """
    Skenario: Dashboard harus memuat kartu 'Format Ekspor: JSON Siap Impor'
    dan tombol 'Download JSON' yang mengarah ke /download-json.
    """
    response = client.get("/")
    assert response.status_code == 200
    html_text = response.text
    assert "Format Ekspor" in html_text
    assert "JSON Siap Impor" in html_text
    assert "Download JSON" in html_text
    assert "/download-json" in html_text


def test_dashboard_has_crawl_form_and_button():
    """
    Skenario: Dashboard harus memuat header bergradasi biru akademik, logo UIM,
    subjudul modern, tanpa badge MODE STANDALONE, tanpa tombol unduh di header,
    kartu kontrol parameter tanpa teks Crossref Polite Pool, placeholder institusi bersih,
    serta kartu ketiga memuat tombol Download JSON bergradasi emerald-teal.
    """
    response = client.get("/")
    assert response.status_code == 200
    html_text = response.text
    # Header bergradasi & logo
    assert "linear-gradient(135deg, #0F172A 0%, #1E3A8A 55%, #0284C7 100%)" in html_text
    assert "/static/logo_uim.png" in html_text
    assert ("Sistem Ekstraksi & Kurasi Metadata Publikasi Akademik" in html_text or "Sistem Ekstraksi &amp; Kurasi Metadata Publikasi Akademik" in html_text)
    assert "MODE STANDALONE" not in html_text
    assert 'id="topBtnDownload"' not in html_text
    # Kontrol parameter
    assert "Kontrol Parameter Crawling & ETL" in html_text
    assert "Crossref Polite Pool" not in html_text
    assert "Mulai Crawling" in html_text
    assert 'id="crawlQuery"' in html_text
    assert 'placeholder="Universitas Islam Madura"' in html_text
    assert 'placeholder="Contoh:' not in html_text
    assert 'value="Universitas Islam Madura"' not in html_text
    assert 'id="crawlTahunAwal"' in html_text
    assert 'id="crawlTahunAkhir"' in html_text
    assert 'id="crawlProgressBar"' in html_text
    assert 'id="floatingToast"' in html_text
    assert "Memanen data..." in html_text
    assert "Metadata berhasil diperbarui" in html_text
    assert "Plus Jakarta Sans" in html_text
    assert "JetBrains Mono" in html_text
    # Tombol download di kartu ketiga (emerald-teal)
    assert 'id="btnDownloadCard"' in html_text
    assert "btn-emerald-download" in html_text
    assert "card-summary-sky" in html_text
    assert "card-summary-indigo" in html_text
    assert "card-summary-emerald" in html_text
    assert "Hasil ekstraksi, normalisasi gelar akademik (NER)" not in html_text
    assert "triggerCrawl()" in html_text


def test_static_logo_uim_accessible():
    """
    Skenario: Memastikan static files mount berjalan dan berkas logo_uim.png dapat diakses.
    """
    response = client.get("/static/logo_uim.png")
    assert response.status_code == 200
    assert "image" in response.headers.get("content-type", "")


def test_crawl_endpoint_success(monkeypatch):
    """
    Skenario: Endpoint POST /api/crawl menerima parameter query, tahun_awal, tahun_akhir,
    memanggil _async_run_pipeline secara asinkron dan mengembalikan respons JSON 200 OK.
    """
    async def mock_async_run_pipeline(query="Universitas Islam Madura", tahun_awal=2000, tahun_akhir=2026, max_records=300):
        return {
            "status": "success",
            "total_records": 12,
            "raw_records": 15,
            "cleaned_records": 14,
            "duplicates_removed": 2,
            "duration_seconds": 0.8
        }

    monkeypatch.setattr("mock_server.app._async_run_pipeline", mock_async_run_pipeline)

    payload = {
        "query": "Universitas Islam Madura",
        "tahun_awal": 2018,
        "tahun_akhir": 2026,
        "max_records": 50
    }
    response = client.post("/api/crawl", json=payload)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert "12 rekod unik tersimpan" in res_data["message"]
    assert res_data["summary"]["total_records"] == 12


def test_generate_query_slug_transformation():
    """
    Skenario: Memastikan fungsi generate_query_slug di pipeline.py mengubah
    teks query institusi menjadi slug huruf kecil yang aman untuk nama file.
    """
    from pipeline import generate_query_slug

    assert generate_query_slug("Universitas Trunojoyo Madura") == "universitas_trunojoyo_madura"
    assert generate_query_slug("Universitas Islam Madura") == "universitas_islam_madura"
    assert generate_query_slug("Institut Teknologi Sepuluh Nopember (ITS)!") == "institut_teknologi_sepuluh_nopember_its"
    assert generate_query_slug("  UIM   Pamekasan  ") == "uim_pamekasan"
    assert generate_query_slug("") == "data"


def test_dynamic_export_filename_tracking_and_download(monkeypatch, tmp_path):
    """
    Skenario: Ketika file metadata dengan slug institusi baru dibuat di folder output,
    mock server mendeteksi file tersebut sebagai berkas aktif dan GET /download-json
    mengirimkannya dengan header filename yang sesuai.
    """
    import json
    import time
    from mock_server.app import get_latest_export_file

    # Buat direktori pengujian output
    test_out_dir = tmp_path / "output"
    test_out_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("mock_server.app.OUTPUT_DIR", test_out_dir)
    monkeypatch.setattr("mock_server.app.OUTPUT_FILE", test_out_dir / "metadata_uim.json")
    monkeypatch.setattr("mock_server.app.current_export_file", None)

    # 1. Simpan file pertama: metadata_universitas_islam_madura.json
    file1 = test_out_dir / "metadata_universitas_islam_madura.json"
    with open(file1, "w", encoding="utf-8") as f:
        json.dump([{"title": "Publikasi UIM", "year": 2025}], f)

    time.sleep(0.05)

    # 2. Simpan file kedua yang lebih baru: metadata_universitas_trunojoyo_madura.json
    file2 = test_out_dir / "metadata_universitas_trunojoyo_madura.json"
    with open(file2, "w", encoding="utf-8") as f:
        json.dump([{"title": "Publikasi UTM", "year": 2026}], f)

    # Verifikasi server mendeteksi file terbaru (file2)
    latest_file = get_latest_export_file()
    assert latest_file.name == "metadata_universitas_trunojoyo_madura.json"

    # Verifikasi dashboard menampilkan nama file terbaru
    dash_res = client.get("/")
    assert dash_res.status_code == 200
    assert "output/metadata_universitas_trunojoyo_madura.json" in dash_res.text

    # Verifikasi GET /download-json menyertakan nama file asli di header
    dl_res = client.get("/download-json")
    assert dl_res.status_code == 200
    assert "metadata_universitas_trunojoyo_madura.json" in dl_res.headers.get("content-disposition", "")


def test_exported_standalone_record_excludes_status():
    """
    Skenario: Memastikan bahwa konversi item untuk file ekspor mandiri (standalone JSON)
    tidak lagi menyertakan atribut 'status': 'pending'.
    """
    from src.load.schema import PublicationItem

    item = PublicationItem(
        title="Pengembangan Sistem Crawling",
        authors=["Ahmad Fauzi"],
        year=2026,
        source="Crossref",
        url="https://doi.org/10.1234/test",
        document_type="jurnal"
    )
    # Mode standalone mengecualikan field status
    export_dict = item.model_dump(exclude={"status"})
    assert "status" not in export_dict
    assert export_dict["title"] == "Pengembangan Sistem Crawling"
    assert export_dict["year"] == 2026


def test_document_type_accumulation_calculation():
    """
    Skenario: Memastikan fungsi format_document_type dan perhitungan Counter
    berjalan akurat untuk kategori utama (Jurnal, Prosiding, Buku) maupun kategori kustom lainnya.
    """
    from collections import Counter
    from mock_server.app import format_document_type

    sample_records = [
        {"document_type": "jurnal"},
        {"document_type": "journal-article"},
        {"document_type": "prosiding"},
        {"document_type": "proceedings-article"},
        {"document_type": "prosiding"},
        {"document_type": "buku"},
        {"document_type": "skripsi"},
        {"document_type": "report"},
    ]

    counter = Counter(format_document_type(r.get("document_type")) for r in sample_records)
    for cat in ["Jurnal", "Prosiding", "Buku"]:
        if cat not in counter:
            counter[cat] = 0

    assert counter["Jurnal"] == 2
    assert counter["Prosiding"] == 3
    assert counter["Buku"] == 1
    assert counter["Skripsi"] == 1
    assert counter["Laporan"] == 1

    sorted_types = sorted(counter.items(), key=lambda x: (-x[1], x[0]))
    assert sorted_types[0] == ("Prosiding", 3)
    assert sorted_types[1] == ("Jurnal", 2)


def test_dashboard_has_document_type_accumulation_badges():
    """
    Skenario: Dashboard memuat barisan kartu ringkasan kecil / badge modern
    akumulasi jenis dokumen (docTypeStatsContainer dan doc-type-pill).
    """
    response = client.get("/")
    assert response.status_code == 200
    html_text = response.text

    assert "docTypeStatsContainer" in html_text
    assert "doc-type-summary-card" in html_text
    assert "doc-type-pill" in html_text
    assert "Jurnal:" in html_text
    assert "Prosiding:" in html_text
    assert "Buku:" in html_text
    assert "filterByDocType(" in html_text


def test_dashboard_renders_cataloging_attributes_and_modal():
    """
    Skenario: Dashboard menampilkan atribut katalogisasi penting (Fokus Jurnal,
    Penerbit, ISBN, Bahasa, Deskripsi Fisik) secara rapi di tabel dan menyediakan
    panel modal Detail Katalog tanpa merusak tata letak utama.
    """
    payload = {
        "items": [
            {
                "title": "Rekayasa Perangkat Lunak Perpustakaan Digital",
                "authors": ["Ahmad Fauzi"],
                "edition": "1",
                "journal_focus": "Teknik Informatika",
                "isbn": "978-602-1111-22-3",
                "publisher": "UIM Press",
                "year": 2026,
                "publish_place": "Pamekasan",
                "physical_description": "hlm. 15-30",
                "subjects": ["Informatika", "Perpustakaan"],
                "language": "Indonesia",
                "source": "Crossref",
                "url": "https://doi.org/10.9999/cat.2026",
                "document_type": "buku",
                "status": "pending",
            }
        ]
    }
    client.post("/api/crawling/import", json=payload, headers={"Authorization": f"Bearer {EXPECTED_TOKEN}"})

    response = client.get("/")
    assert response.status_code == 200
    html_text = response.text

    assert "Teknik Informatika" in html_text
    assert "UIM Press" in html_text
    assert "ISBN: 978-602-1111-22-3" in html_text
    assert "Indonesia" in html_text
    assert "hlm. 15-30" in html_text
    assert "catalogDetailModal" in html_text
    assert "openCatalogDetail(" in html_text







