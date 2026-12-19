# Modul Ekstraksi Metadata Publikasi Ilmiah (ETL & NLP)
**Proyek Induk:** Portal Perpustakaan Digital dan Pusat Informasi Akademik Universitas Islam Madura (UIM)  
**Posisi Tim:** Fokus 2 — Data Harvester & Data Engineering  
**Konteks Akademik:** Tugas Akhir / Penelitian Terapan Semester 7  

---

## 1. Deskripsi Eksekutif
Subsistem otonom berbasis Python yang bertindak sebagai mesin pengumpul (*harvester*), pemroses data (*data engineering*), dan penyaji metadata publikasi ilmiah dari pangkalan data akademik global terpercaya (**OpenAlex API dan Crossref Polite Pool**). Sistem mengadopsi arsitektur **Extract, Transform, Load (ETL)** yang diperkuat dengan teknologi **Natural Language Processing (NLP)** untuk sanitasi teks mendalam, pengenalan entitas nama (*Named Entity Recognition / NER*) pengarang Indonesia (pembersihan gelar hierarkis, keagamaan, serta profesi dokter/spesialis medis), pengayaan kata kunci (*keyword enrichment*), dan deduplikasi cerdas dua lapis (DOI eksak dan *fuzzy string matching* $\ge 88\%$).

Dalam mode *standalone*, seluruh metadata bersih yang lolos filter rentang tahun (2000–2026) dan validasi afiliasi institusi dinamis langsung disimpan ke dalam berkas JSON terstruktur di direktori `output/metadata_{slug}.json` (misalnya `output/metadata_universitas_islam_madura.json`). Berkas hasil ekspor ini disajikan secara interaktif melalui **Web GUI Dashboard Data Harvester UIM** (berbasis FastAPI, Bootstrap 5, dan tipografi Plus Jakarta Sans & JetBrains Mono) untuk diinspeksi, difilter secara *client-side*, serta diunduh dengan sekali klik (*One-Click Download*) guna diimpor langsung ke database utama portal perpustakaan Laravel tanpa hambatan format atau dependensi status *pending*.

---

## 2. Arsitektur Sistem

```
               [ Pangkalan Data Ilmiah Global ]
           OpenAlex API (Cursor) & Crossref (Polite Pool)
                               │
                               │ Asynchronous HTTP Streams
                               ▼
┌────────────────────────────────────────────────────────────────────────┐
│                          FASE 1: EXTRACT                               │
│  - Multi-Source Harvester Engine (httpx / asyncio)                     │
│  - Token Bucket Rate Limiter & Exponential Backoff                     │
│  - Raw Caching Data Staging (storage/raw/*.jsonl)                      │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ Raw Metadata Stream
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        FASE 2: TRANSFORM                               │
│  - DataCleaner: strip tag HTML/XML, sanitasi CSS Microsoft Word,      │
│    perbaikan mojibake (RÂ² -> R²), dan filter institusi dinamis        │
│  - AuthorNormalizer & NER: pemisahan gelar akademik (Prof, Dr, Ir),   │
│    keagamaan (KH, Hj), profesi medis/spesialis (dr, Sp.THT-BKL, Sp.PD) │
│  - MetadataNormalizer: normalisasi DOI murni & klasifikasi dokumen     │
│  - KeywordEnricher: ekstraksi otomatis kata kunci dari teks abstrak    │
│  - SemanticDeduplicator (Pre-Save): Lapis 1 (DOI Eksak) + Lapis 2      │
│    (Fuzzy Judul Levenshtein >= 88%)                                   │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ Clean PublicationItem Records
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                    FASE 3: LOAD & STANDALONE EXPORT                    │
│  - Dynamic JSON Exporter: penulisan bersih ke output/metadata_{slug}.json│
│  - FastAPI Web GUI Dashboard: visualisasi data, kontrol crawl,         │
│    indikator progress bar indeterminate 3px, & toast notification      │
│  - Filter interaktif client-side & one-click download JSON             │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ File JSON Bersih & Unduhan Web
                                   ▼
          [ Portal Perpustakaan Digital / Web Utama Laravel ]
               (Siap Impor Mandiri Tanpa Atribut Pending)
```

---

## 3. Struktur Direktori Proyek

```
crawling-uim/
├── .env                               # Konfigurasi environment lokal aktif
├── .env.example                       # Template environment variable
├── .gitignore                         # Pengabaian cache Python, venv, dan output lokal
├── requirements.txt                   # Dependensi pustaka data engineering, NLP, & web
├── README.md                          # Dokumentasi teknis sistem terkini
├── DEVELOPMENT_PLAN_AND_TASKS.md      # Rencana kerja pengembangan & task list
├── RENCANA_KERJA_DAN_ANALISIS_SISTEM.md # Dokumen analisis teoretis CRISP-ML(Q)
├── LAPORAN_PENGUJIAN_DAN_BENCHMARK.md # Laporan evaluasi mutu dan benchmark CRISP-ML(Q)
├── pipeline.py                        # Master Pipeline Orchestrator (Alur ETL & Deduplikasi Pre-Save)
├── benchmark.py                       # Skrip evaluasi benchmark mandiri (F1-Score & Latensi)
├── cli.py                             # Unified Command Line Interface
├── config/
│   ├── __init__.py
│   └── settings.py                    # Manajemen konfigurasi Pydantic Settings
├── mock_server/
│   ├── __init__.py
│   └── app.py                         # FastAPI Server: Web GUI Dashboard & Dynamic JSON Exporter
├── static/                            # Aset visual statis web dashboard
│   ├── logo_uim.png                   # Logo resmi Universitas Islam Madura
│   └── logo_uim_.png                  # Cadangan aset logo beresolusi tinggi
├── output/                            # Direktori penyimpanan ekspor JSON dinamis
│   ├── metadata_universitas_islam_madura.json       # Berkas metadata bersih UIM
│   ├── metadata_universitas_trunojoyo_madura.json   # Contoh hasil penarikan UTM
│   └── metadata_universitas_airlangga.json          # Contoh hasil penarikan UNAIR
├── src/
│   ├── __init__.py
│   ├── extract/                       # [FASE 1: EXTRACT]
│   │   ├── __init__.py
│   │   ├── base.py                    # BaseHarvester (Abstract Base Class)
│   │   ├── rate_limiter.py            # Token Bucket Rate Limiter & Backoff
│   │   ├── crossref.py                # Konektor Crossref Polite Pool (filter query afiliasi)
│   │   ├── openalex.py                # Konektor OpenAlex API (Cursor Pagination)
│   │   └── doaj.py                    # Konektor DOAJ API
│   ├── transform/                     # [FASE 2: TRANSFORM]
│   │   ├── __init__.py
│   │   ├── cleaner.py                 # Pembersih teks, strip HTML/Word CSS, & filter institusi dinamis
│   │   ├── ner_author.py              # NLP NER pemisah gelar (akademik, keagamaan, medis/spesialis)
│   │   ├── normalizer.py              # Normalisasi tipe dokumen & format DOI
│   │   ├── deduplicator.py            # Deduplikasi bertingkat (DOI eksak + Fuzzy Title >= 88%)
│   │   └── keyword_enricher.py        # Pengaya kata kunci otomatis dari teks abstrak
│   ├── load/                          # [FASE 3: LOAD]
│   │   ├── __init__.py
│   │   ├── schema.py                  # Model validasi Pydantic v2 (PublicationItem)
│   │   └── dispatcher.py              # Batch dispatcher client HTTP
│   ├── pipeline.py                    # Modul orkestrator pipeline dalam paket src
│   ├── scheduler.py                   # Penjadwalan background job (APScheduler)
│   └── benchmark.py                   # Modul kalkulasi metrik mutu & benchmark
├── tests/                             # Rangkaian pengujian otomatis pytest (52 tests)
│   ├── __init__.py
│   ├── test_benchmark.py              # Uji metrik evaluasi F1-Score & throughput
│   ├── test_e2e_pipeline.py           # Uji end-to-end eksekusi master pipeline
│   ├── test_extract.py                # Uji harvester OpenAlex, Crossref, DOAJ, & rate-limiter
│   ├── test_load.py                   # Uji chunking dispatcher
│   ├── test_mock_server.py            # Uji API, web dashboard GUI, ekspor JSON, & static logo
│   ├── test_schemas.py                # Uji validitas skema Pydantic v2
│   └── test_transform.py              # Uji pembersihan teks, NER gelar medis/spesialis, & dedup
└── storage/
    └── raw/                           # Cache data mentah hasil crawling (.jsonl)
```

---

## 4. Panduan Instalasi & Setup Lingkungan

### A. Persyaratan Sistem
* Python 3.10+ (Direkomendasikan Python 3.11 atau lebih baru)
* Koneksi internet untuk penarikan data dari OpenAlex API dan Crossref Polite Pool.

### B. Langkah Instalasi (Windows PowerShell)

```powershell
# 1. Masuk ke direktori proyek
cd "c:\Users\user\Documents\semester 7\Crawling"

# 2. Buat virtual environment
python -m venv venv

# 3. Izinkan eksekusi script dan aktifkan virtual environment
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1

# 4. Perbarui pip dan instal seluruh dependensi
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## 5. Panduan Pengoperasian Sistem & Web Dashboard

### A. Menjalankan Web Dashboard Data Harvester (Mode Utama)
Jalankan server aplikasi FastAPI menggunakan perintah Uvicorn:
```powershell
uvicorn mock_server.app:app --reload
```
Buka peramban web dan akses alamat:
```
http://127.0.0.1:8000
```

#### Fitur Antarmuka Dashboard:
1. **Header Bergradasi Elegan & Identitas Kampus:**
   - Menampilkan logo resmi Universitas Islam Madura (`/static/logo_uim.png`) dengan fallback SVG.
   - Subjudul modern: *"Sistem Ekstraksi & Kurasi Metadata Publikasi Akademik"* bernuansa biru langit lembut.
   - Tombol ikon segarkan (*refresh*) data di sisi kanan.

2. **Panel Kontrol Parameter Crawling & ETL:**
   - **Kata Kunci Afiliasi / Institusi:** Kolom pencarian bersih dengan `placeholder="Universitas Islam Madura"`, dapat diganti secara dinamis untuk kampus lain.
   - **Tahun Awal & Tahun Akhir:** Input angka rentang publikasi (default: 2000 s.d. 2026).
   - **Tombol Mulai Crawling:** Dilengkapi animasi CSS spinner dan teks `Memanen data...` dalam status *disabled*, disertai garis *indeterminate progress bar* tipis (3px, `#0EA5E9`) di tepi atas kartu selama *fetch* berlangsung.
   - **Floating Toast Notification:** Memunculkan notifikasi estetik di pojok kanan bawah (*"Metadata berhasil diperbarui"*) selama 3 detik sebelum halaman otomatis memuat ulang data terbaru.

3. **Tiga Kartu Statistik Berdimensi:**
   - **Total Publikasi Bersih:** Menampilkan jumlah total rekod unik yang tersimpan (aksen *sky-blue*).
   - **Rentang Tahun Terbit:** Menampilkan cakupan tahun tertua hingga terbaru dari dataset aktif (aksen *indigo-violet*).
   - **File Ekspor Aktif:** Menampilkan nama berkas JSON dinamis aktif (`output/{active_filename}`) dan tombol **Download JSON** bergradasi *emerald-teal* untuk mengunduh dataset secara instan.

4. **Tabel Publikasi Interaktif:**
   - **Live Search Client-Side:** Pencarian instan berdasarkan judul artikel atau nama penulis bersih.
   - **Pill Filter Kategori:** Penyaringan kategori satu klik (*Semua*, *Jurnal*, *Prosiding*, *Buku*, *Skripsi*).
   - **Badge Tautan DOI:** Tombol kecil bertaut langsung ke pangkalan data resmi (`https://doi.org/...`).

---

### B. Menjalankan Eksekusi Pipeline Mandiri (CLI / Terminal)
Jalankan alur ETL dan deduplikasi dua lapis langsung dari baris perintah:
```powershell
# Eksekusi pipeline default untuk Universitas Islam Madura (2000-2026)
python pipeline.py
```
Hasil bersih akan otomatis ditimpa (*overwrite*) ke berkas `output/metadata_universitas_islam_madura.json`.

---

### C. Menjalankan Pengujian Unit & Integrasi (Pytest)
Jalankan 52 pengujian otomatis untuk memvalidasi seluruh fungsionalitas sistem:
```powershell
pytest -v
```

---

### D. Menjalankan Tolok Ukur Kinerja & Evaluasi CRISP-ML(Q)
Jalankan skrip benchmark untuk mengevaluasi metrik F1-Score NER, rasio deduplikasi, dan latensi komputasi:
```powershell
python src/benchmark.py
```

---

## 6. Spesifikasi Format Ekspor JSON (Standalone Schema)

Berkas ekspor disimpan langsung sebagai *JSON Array of Objects* di folder `output/metadata_{slug}.json` tanpa pembungkus berlebih dan bebas dari atribut status sementara:

```json
[
  {
    "title": "Pengembangan Kreativitas Anak Usia Dini",
    "authors": [
      "Diana Vidya Fakhriyani"
    ],
    "year": 2016,
    "abstract": "Setiap individu memiliki beragam kemampuan yang berbeda. Bercermin dari keragaman kemampuan yang berbeda itu, hendaknya perlu dilakukan pelbagai cara dalam mengembangkan kemampuan tersebut. Salah satu kemampuan individu adalah kreativitas...",
    "doi": "10.31102/wacanadidaktika.4.2.193-200",
    "source": "OpenAlex",
    "url": "https://doi.org/10.31102/wacanadidaktika.4.2.193-200",
    "document_type": "jurnal",
    "affiliations": [
      "Universitas Islam Madura"
    ],
    "keywords": [
      "Humanities",
      "Physics",
      "Philosophy"
    ]
  },
  {
    "title": "Pengaruh Pembelajaran STEAM Berbasis PjBL Terhadap Keterampilan Berpikir Kreatif",
    "authors": [
      "Anis Fitriyah",
      "Shefa Dwijayanti Ramadani"
    ],
    "year": 2021,
    "abstract": "Perkembangan revolusi industri 4.0 telah menggeser tuntutan sumber daya manusia dengan kualifikasi yang lebih tinggi...",
    "doi": "10.24252/ip.v10i1.17642",
    "source": "OpenAlex",
    "url": "https://journal.uin-alauddin.ac.id/index.php/Inspiratif-Pendidikan/article/view/17642",
    "document_type": "jurnal",
    "affiliations": [
      "Universitas Islam Madura"
    ],
    "keywords": [
      "Psychology",
      "Mathematics education",
      "Physics"
    ]
  }
]
```

---

## 7. Status Pengujian & Evaluasi Mutu Sistem

Sistem telah diuji secara komprehensif menggunakan **52 pengujian otomatis (pytest)** yang mencakup seluruh lapisan arsitektur:

| Modul Pengujian | Berkas Pengujian | Jumlah Tes | Status | Keterangan Verifikasi |
| :--- | :--- | :---: | :---: | :--- |
| **Model Skema Pydantic** | `tests/test_schemas.py` | 6 | `PASSED` | Validasi batas tahun, field wajib, dan struktur *PublicationItem*. |
| **Penyerap Data (Extract)** | `tests/test_extract.py` | 5 | `PASSED` | Penarikan OpenAlex, Crossref Polite Pool, DOAJ, rate-limiter, dan raw caching. |
| **Pembersih & NER (Transform)** | `tests/test_transform.py` | 21 | `PASSED` | Strip gelar akademik, keagamaan, gelar dokter spesialis (`Sp.THT-BKL`), strip `Nfn `, sanitasi CSS Word, filter UIM dinamis, dan deduplikasi dua lapis pre-save. |
| **Pengiriman Batch (Load)** | `tests/test_load.py` | 3 | `PASSED` | Pemotongan paket payload (*chunking*) dan kompatibilitas integrasi. |
| **Web Dashboard & Server** | `tests/test_mock_server.py` | 13 | `PASSED` | UI Dashboard modern, unduh JSON dinamis, static logo UIM, form kontrol crawl, dan eksklusi atribut status. |
| **Pipeline End-to-End** | `tests/test_e2e_pipeline.py` | 1 | `PASSED` | Uji integrasi penuh penarikan live OpenAlex & Crossref hingga ekspor berkas JSON. |
| **Evaluasi CRISP-ML(Q)** | `tests/test_benchmark.py` | 3 | `PASSED` | Verifikasi ambang batas metrik akurasi F1-Score, rasio reduksi duplikasi, dan latensi. |

### Hasil Pengujian Kuantitatif (CRISP-ML(Q) Benchmark):
* **F1-Score NER Pembersihan Gelar Pengarang:** **1.0000** (Precision: 1.0000, Recall: 1.0000; Target: $\ge 0.9000$).
* **Rasio Reduksi Duplikasi Bibliografi:** **100.0%** (berhasil mengeliminasi seluruh rekod kembar via DOI dan kemiripan judul $\ge 88\%$).
* **Rata-Rata Latensi Komputasi:** **0.227 ms / rekod** (~4.400 rekod / detik).
* **Status Kelayakan:** **MEMENUHI STANDAR PRODUKSI (READY FOR PRODUCTION / DEPLOYMENT)**.
