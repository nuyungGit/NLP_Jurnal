# Rencana Pengembangan & Daftar Tugas (Development Plan & Task Breakdown)
## Modul Ekstraksi Metadata Publikasi Berbasis ETL & NLP
**Proyek Induk:** Portal Perpustakaan Digital dan Pusat Informasi Akademik UIM  
**Fokus Tim:** Fokus 2 — Data Harvester & Data Engineering  
**Target Output:** Sistem ETL Python Otonom dengan Pengiriman Batch ke Laravel Endpoint `POST /api/crawling/import`  

---

## 1. Blueprint Arsitektur Perangkat Lunak & Struktur Direktori

Sistem dirancang dengan arsitektur modular yang memisahkan tanggung jawab (Separation of Concerns) antara penarikan data (*Extract*), pemrosesan cerdas (*Transform*), pengiriman data (*Load*), serta utilitas orkestrasi (*Scheduler* & *Config*).

```
crawling-uim/
├── .env.example                       # Template environment variable
├── config/
│   ├── __init__.py
│   ├── settings.py                    # Konfigurasi aplikasi via Pydantic Settings
│   └── sources.yaml                   # Daftar sumber target, ROR ID, afiliasi query
├── src/
│   ├── __init__.py
│   ├── extract/                       # [FASE 1: EXTRACT]
│   │   ├── __init__.py
│   │   ├── base.py                    # BaseHarvester (Abstract Class)
│   │   ├── crossref.py                # Connector API Crossref
│   │   ├── openalex.py                # Connector API OpenAlex
│   │   ├── doaj.py                    # Connector API DOAJ
│   │   └── rate_limiter.py            # Token Bucket & Exponential Backoff
│   ├── transform/                     # [FASE 2: TRANSFORM]
│   │   ├── __init__.py
│   │   ├── cleaner.py                 # Filter field wajib & normalisasi teks dasar
│   │   ├── normalizer.py              # Konversi document_type ke format standar
│   │   ├── ner_author.py              # NLP NER pemisah nama & gelar akademik
│   │   ├── deduplicator.py            # Deduplikasi bertingkat (DOI + Fuzzy + Vector)
│   │   ├── keyword_enricher.py        # Pengaya kata kunci (LLM Fallback / KeyBERT)
│   │   └── grounding_validator.py     # Mitigasi Semantic Quality Tax
│   ├── load/                          # [FASE 3: LOAD]
│   │   ├── __init__.py
│   │   ├── schema.py                  # Pydantic Schema Model (Kontrak API)
│   │   └── dispatcher.py              # Batching & HTTP POST ke endpoint Laravel
│   ├── pipeline.py                    # Orkestrator alur ETL
│   └── scheduler.py                   # Penjadwalan background job (APScheduler)
├── mock_server/
│   └── app.py                         # Mock Server FastAPI untuk simulasi Web Laravel
├── tests/
│   ├── __init__.py
│   ├── test_schemas.py                # Pengujian validitas kontrak Pydantic
│   ├── test_extract.py                # Pengujian konektor API
│   ├── test_transform.py              # Pengujian pembersihan, NER & deduplikasi
│   └── test_load.py                   # Pengujian pengiriman batch dispatcher
├── storage/
│   ├── raw/                           # Cache data mentah hasil crawling
│   └── logs/                          # File logging operasional
├── requirements.txt                   # Daftar dependensi pustaka Python
└── README.md                          # Panduan instalasi dan operasional
```

---

## 2. Rincian Epics, Stories, & Tasks (WBS Operasional)

### EPIC 1: Fondasi Proyek, Kontrak Skema Data, & Lingkungan Uji (Sprint 1)
*Tujuan: Memastikan struktur proyek modular, skema data mematuhi kontrak API Laravel secara mutlak, dan lingkungan pengujian terisolasi tersedia.*

* **TASK-1.1: Inisialisasi Repositori & Dependensi**
  * **Deskripsi:** Membuat struktur folder, inisialisasi `.gitignore`, file konfigurasi `.env`, dan `requirements.txt`.
  * **Kriteria Penerimaan (Acceptance Criteria):**
    * Seluruh struktur folder `src/`, `config/`, `mock_server/`, `tests/` terbentuk.
    * File `.env.example` terdokumentasi rapi memuat konfigurasi API target dan Laravel Web endpoint.
  * **Status:** `To Do`

* **TASK-1.2: Implementasi Skema Data Pydantic v2 (Kontrak API)**
  * **Deskripsi:** Menulis model Pydantic untuk memvalidasi payload sebelum dikirim ke Web Utama.
  * **Kriteria Penerimaan:**
    * Model `PublicationItem` memvalidasi field: `title` (str), `authors` (list[str]), `year` (int), `abstract` (str/null), `doi` (str/null), `source` (str), `url` (str), `document_type` (str), `keywords` (list[str]), `status` (literal `"pending"`).
    * Model `BatchImportPayload` mengemas array `items` dengan batasan 1 s.d. 100 entri.
    * Skema lolos pengujian `tests/test_schemas.py`.
  * **Status:** `To Do`

* **TASK-1.3: Pembangunan Mock API Server Laravel (FastAPI)**
  * **Deskripsi:** Membangun server tiruan sederhana berbasis FastAPI yang mengekspos endpoint `POST /api/crawling/import`.
  * **Kriteria Penerimaan:**
    * Server menerima payload batch JSON, memverifikasi header `Authorization: Bearer <token>`, dan merespons `200 OK` dengan jumlah item yang berhasil diimpor.
    * Mencatat (*log*) isi request ke terminal/file untuk inspeksi tim pengembang.
  * **Status:** `To Do`

---

### EPIC 2: Engine Ekstraksi Multi-Sumber Asinkron (Sprint 2)
*Tujuan: Mengambil metadata publikasi mentah secara otomatis dari pangkalan data global dengan aman tanpa terkena blokir IP.*

* **TASK-2.1: Base Harvester & Middleware Rate-Limiter**
  * **Deskripsi:** Membangun *abstract base class* `BaseHarvester` yang menangani HTTP client asinkron, manajemen sesi, dan *Token Bucket Rate Limiter*.
  * **Kriteria Penerimaan:**
    * Menerapkan jeda adaptif saat menerima respons HTTP 429 (*exponential backoff*).
    * Menyediakan fungsi standar `fetch_page()` dan `harvest()`.
  * **Status:** `To Do`

* **TASK-2.2: Konektor Harvester Crossref API**
  * **Deskripsi:** Mengintegrasikan penarikan data publikasi dari Crossref REST API berdasarkan kata kunci `"Universitas Islam Madura"` atau query spesifik.
  * **Kriteria Penerimaan:**
    * Menggunakan header `User-Agent: CrawlingBot-UIM/1.0 (mailto:perpus@uim.ac.id)` (Crossref Polite Pool).
    * Mampu melakukan paginasi hasil hingga batas yang ditentukan.
  * **Status:** `To Do`

* **TASK-2.3: Konektor Harvester OpenAlex API**
  * **Deskripsi:** Mengintegrasikan penarikan data dari OpenAlex menggunakan kueri institusi dan cursor pagination.
  * **Kriteria Penerimaan:**
    * Menangani cursor pagination (`page` / `cursor=*`) hingga seluruh rekod terambil.
    * Memetakan respons JSON bersarang OpenAlex ke format representasi internal mentah.
  * **Status:** `To Do`

* **TASK-2.4: Konektor Harvester DOAJ API**
  * **Deskripsi:** Mengambil artikel publikasi akses terbuka dari Directory of Open Access Journals.
  * **Kriteria Penerimaan:**
    * Berhasil memfilter jurnal/artikel sesuai subjek atau nama kampus.
  * **Status:** `To Do`

* **TASK-2.5: Mekanisme Raw Caching (Data Staging)**
  * **Deskripsi:** Menyimpan metadata mentah hasil ekstraksi ke folder `storage/raw/<date>_<source>.jsonl`.
  * **Kriteria Penerimaan:**
    * Ekstraksi tidak langsung bergantung pada fase transformasi (proses Extract dapat dijalankan terpisah dari Transform).
  * **Status:** `To Do`

---

### EPIC 3: Engine Transformasi, Pembersihan, & NLP NER Pengarang (Sprint 3)
*Tujuan: Menghilangkan noise, menormalisasi tipe data, dan memisahkan nama pengarang asli dari gelar/afiliasi.*

* **TASK-3.1: Data Cleansing & Mandatory Field Filter**
  * **Deskripsi:** Memfilter rekod mentah yang tidak memiliki atribut esensial (tanpa judul atau tanpa tahun terbit).
  * **Kriteria Penerimaan:**
    * Rekod tidak lengkap otomatis dibuang atau dicatat ke log peringatan (*warning log*).
    * Strip karakter whitespace tak teratur, tag HTML terikut, atau escape character anomali.
  * **Status:** `To Do`

* **TASK-3.2: Kamus Gelar Akademik Indonesia & Regex Stripper**
  * **Deskripsi:** Menyusun pustaka leksikal gelar formal, gelar keagamaan, dan gelar kehormatan khas akademisi Indonesia (misal: *Prof., Dr., Ir., S.Kom., M.T., M.Pd., Hj., K.H.*).
  * **Kriteria Penerimaan:**
    * Fungsi `strip_academic_titles(raw_name)` berhasil memisahkan string nama dari gelarnya.
  * **Status:** `To Do`

* **TASK-3.3: Author NER Normalizer (Hybrid Model)**
  * **Deskripsi:** Membangun pipeline ekstraksi nama murni menggunakan model NLP (spaCy / IndoBERT) untuk mengisolasi nama pengarang dari afiliasi institusi yang tercampur dalam string.
  * **Kriteria Penerimaan:**
    * Menghasilkan array nama bersih: `["Andi Wijaya", "Budi Susilo"]`.
    * Mencapai F1-Score $\ge 0.90$ pada pengujian data uji nama pengarang lokal.
  * **Status:** `To Do`

* **TASK-3.4: Normalisasi Atribut Dokumen**
  * **Deskripsi:** Menyeragamkan tipe publikasi eksternal (`journal-article`, `proceedings-article`, `book-chapter`) ke dalam kosakata baku internal: `"jurnal"`, `"prosiding"`, `"buku"`.
  * **Kriteria Penerimaan:**
    * Nilai `document_type` selalu bernilai salah satu dari enum yang disepakati.
  * **Status:** `To Do`

---

### EPIC 4: Deduplikasi Semantik & Pengayaan Kata Kunci (Sprint 4)
*Tujuan: Mencegah redundansi rekod pada repositori dan melengkapi metadata yang minim.*

* **TASK-4.1: Deduplikasi Level 1 (Exact DOI Match)**
  * **Deskripsi:** Normalisasi dan pencocokan DOI (Digital Object Identifier) di level memori menggunakan hash set.
  * **Kriteria Penerimaan:**
    * Format DOI diseragamkan (misal: huruf kecil tanpa prefix `https://doi.org/`).
    * Duplikasi rekod dengan DOI identik langsung dieliminasi.
  * **Status:** `To Do`

* **TASK-4.2: Deduplikasi Level 2 (Fuzzy Title Matching)**
  * **Deskripsi:** Menggunakan algoritma jarak edit Levenshtein (*Token Sort Ratio* via `thefuzz`) untuk mendeteksi variasi penulisan judul yang sama.
  * **Kriteria Penerimaan:**
    * Judul dengan skor kemiripan $\ge 88\%$ dievaluasi sebagai rekod duplikat.
    * Sistem memilih rekod dengan kelengkapan atribut tertinggi sebagai data utama.
  * **Status:** `To Do`

* **TASK-4.3: Keyword Enrichment Engine**
  * **Deskripsi:** Untuk artikel yang tidak memiliki metadata kata kunci (`keywords = []`), sistem memproses abstrak menggunakan metode NLP ekstraktif atau LLM API fallback.
  * **Kriteria Penerimaan:**
    * Menghasilkan 3 s.d. 5 kata kunci yang relevan secara otomatis.
    * Jika abstrak kosong, array kata kunci diisi array kosong `[]` (bukan null) agar mematuhi skema.
  * **Status:** `To Do`

* **TASK-4.4: Grounding & Leaf-Value Validator**
  * **Deskripsi:** Memastikan kata kunci yang dihasilkan dan nilai teks utama benar-benar berdasar (*grounded*) pada isi dokumen, bukan halusinasi model generatif.
  * **Kriteria Penerimaan:**
    * Kata kunci memiliki irisan semantik terhadap teks abstrak.
  * **Status:** `To Do`

---

### EPIC 5: Batch Dispatcher & Integrasi API Web Laravel (Sprint 5)
*Tujuan: Mengirimkan metadata bersih secara terstruktur ke backend Web Utama UIM.*

* **TASK-5.1: Batch Packager**
  * **Deskripsi:** Membungkus kumpulan data yang telah melewati fase transformasi ke dalam *chunks* berukuran 50 s.d. 100 entri.
  * **Kriteria Penerimaan:**
    * Menetapkan atribut default `"status": "pending"` pada seluruh rekod.
    * Menghasilkan struktur JSON yang 100% valid sesuai skema Pydantic.
  * **Status:** `To Do`

* **TASK-5.2: HTTP Client Dispatcher dengan Retry Policy**
  * **Deskripsi:** Melakukan request `POST /api/crawling/import` dengan header Bearer Token dan jeda pacing (1-2 detik antar-batch).
  * **Kriteria Penerimaan:**
    * Menangani kegagalan koneksi jaringan dengan pengulangan hingga 3 kali (*retry with backoff*).
    * Tidak membebani server Laravel target secara mendadak.
  * **Status:** `To Do`

* **TASK-5.3: Logging & Status Callback Handler**
  * **Deskripsi:** Mencatat respon HTTP status (`200 OK`, `422 Unprocessable Entity`, `500 Internal Server Error`) ke file log terstruktur.
  * **Kriteria Penerimaan:**
    * Menghasilkan laporan ringkasan: jumlah data terkirim, gagal, dan status respons API.
  * **Status:** `To Do`

---

### EPIC 6: Otomatisasi (Scheduler), Monitoring, & MLOps (Sprint 6)
*Tujuan: Menjalankan sistem secara mandiri tanpa intervensi manual berkala.*

* **TASK-6.1: Integrasi Background Scheduler (APScheduler)**
  * **Deskripsi:** Mengonfigurasi penjadwalan eksekusi ETL otomatis (misal: setiap hari Minggu pukul 00:00 WIB).
  * **Kriteria Penerimaan:**
    * Scheduler berjalan sebagai background daemon process.
    * Mendukung mode pemicuan manual (*on-demand CLI command*).
  * **Status:** `To Do`

* **TASK-6.2: Audit Trail & Monitoring Dashboard Ringkas**
  * **Deskripsi:** Menyimpan riwayat eksekusi ke file SQLite/JSON lokal yang mencatat timestamp, sumber data, jumlah panen, dan durasi eksekusi.
  * **Kriteria Penerimaan:**
    * Status operasional dapat dipantau dengan jelas oleh operator sistem.
  * **Status:** `To Do`

---

### EPIC 7: Benchmarking, QA, & Dokumentasi Akhir (Sprint 7)
*Tujuan: Menguji performa sistem, memvalidasi metrik akurasi, dan menyerahkan dokumentasi lengkap.*

* **TASK-7.1: Pengujian End-to-End (E2E Integration Test)**
  * **Deskripsi:** Menguji alur lengkap dari penarikan Crossref/OpenAlex hingga masuk ke database via Mock Server / Laravel Web.
  * **Kriteria Penerimaan:**
    * Alur ETL berjalan mulus tanpa unhandled exception dari awal hingga akhir.
  * **Status:** `To Do`

* **TASK-7.2: Pengukuran Metrik Kuantitatif (Benchmark)**
  * **Deskripsi:** Menghitung F1-score pengenalan nama pengarang, persentase eliminasi duplikasi, dan rata-rata latensi pemrosesan per rekod.
  * **Kriteria Penerimaan:**
    * Tercapai F1-score $\ge 0.90$, reduksi duplikasi $\ge 98\%$, latensi $\le 1.0$ detik/rekod.
  * **Status:** `To Do`

* **TASK-7.3: Finalisasi Laporan Teknis & User Manual**
  * **Deskripsi:** Menyusun dokumen panduan pengoperasian modul bagi pustakawan dan tim pengembang web Laravel UIM.
  * **Kriteria Penerimaan:**
    * Panduan konfigurasi, setup env, cara menjalankan manual, dan troubleshooting tersedia lengkap.
  * **Status:** `To Do`

---

## 3. Rencana Aksi Cepat (Quickstart 5 Hari Pertama)

Untuk langsung memulai proses rekayasa aplikasi secara nyata di lingkungan saat ini:

```
┌────────────────────────────────────────────────────────┐
│           ACTION PLAN: 5 HARI PERTAMA                  │
├───────┬────────────────────────────────────────────────┤
│ Hari  │ Sasaran Eksekusi Nyata                         │
├───────┼────────────────────────────────────────────────┤
│ H-1   │ Inisialisasi struktur folder proyek & env      │
│ H-2   │ Implementasi skema Pydantic & unit test kontrak│
│ H-3   │ Pembangunan Mock API Laravel (FastAPI)         │
│ H-4   │ Pembuatan modul Harvester Crossref awal        │
│ H-5   │ Pengujian Pipeline Mini: Extract -> Mock Load  │
└───────┴────────────────────────────────────────────────┘
```

* **Hari ke-1:** Bentuk struktur direktori modular (`src/`, `config/`, `mock_server/`, `tests/`) dan file konfigurasi awal `.env`.
* **Hari ke-2:** Buat file `src/load/schema.py` berisi model Pydantic v2 `PublicationItem` dan `BatchImportPayload`. Buat unit test di `tests/test_schemas.py` untuk menguji validasi JSON kontrak.
* **Hari ke-3:** Tulis `mock_server/app.py` menggunakan FastAPI untuk mensimulasikan endpoint `POST /api/crawling/import` agar pengujian pengiriman batch dapat dilakukan secara mandiri.
* **Hari ke-4:** Implementasikan konektor `src/extract/crossref.py` untuk menguji pengambilan data nyata dari Crossref API dengan kueri afiliasi UIM.
* **Hari ke-5:** Hubungkan alur sederhana: Ekstraksi Crossref $\rightarrow$ normalisasi dasar $\rightarrow$ validasi Pydantic $\rightarrow$ kirim ke Mock Server Laravel.

---

## 4. Definisi Selesai (Definition of Done - DoD)
Setiap task dinyatakan **Done** apabila:
1. Kode program ditulis dengan kaidah PEP 8 dan type hinting yang jelas.
2. Memiliki unit test terkait di folder `tests/` dengan status pengujian lolos (passing).
3. Mengembalikan tipe data yang lolos validasi skema Pydantic tanpa pengecualian (*no unhandled error*).
4. Terdokumentasi pada log operasional dan file README yang relevan.

