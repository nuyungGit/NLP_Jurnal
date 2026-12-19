# Dokumen Analisis Teknis & Rencana Kerja Pengembangan Aplikasi
## Modul Ekstraksi Metadata Publikasi Berbasis ETL & NLP
**Proyek Induk:** Portal Perpustakaan Digital dan Pusat Informasi Akademik UIM  
**Posisi Tim:** Fokus 2 — Data Harvester & Data Engineering  
**Konteks Tugas:** Tugas Akhir / Penelitian Terapan Semester 7  

---

## 1. Analisis Kritis Dokumen Spesifikasi & Tinjauan Teoretis

### 1.1 Ringkasan Eksekutif & Posisi Strategis Modul
Modul Ekstraksi Metadata Publikasi adalah subsistem independen (otonom) yang dirancang untuk mengatasi problem fragmentasi dan ledakan volume publikasi ilmiah global serta lokal bagi Universitas Islam Madura (UIM). Modul ini mengemban tanggung jawab utama pada **Fokus 2 (Data Harvester & Data Engineering)**, yang bertindak sebagai gerbang terdepan penyediaan data bibliografi akademik berkualitas tinggi sebelum disajikan ke pengguna melalui Portal Web Utama UIM (Laravel).

Dengan mengadopsi paradigma **Extract, Transform, Load (ETL)** yang diperkuat kecerdasan **Natural Language Processing (NLP)**, sistem ini mengubah data bibliografi mentah yang heterogen, bising, dan rawan duplikasi menjadi metadata bersih dan berstruktur tinggi yang mematuhi kontrak API yang disepakati.

```
       [ Sumber Data Eksternal ]
 [Crossref] [DOAJ] [OpenAlex] [OAI-PMH]
                  │ (HTTP Async / Pagination)
                  ▼
┌──────────────────────────────────────────────────┐
│                   FASE 1: EXTRACT                 │
│  - Async Multi-Source Harvester Engine           │
│  - Rate-Limiter & Exponential Backoff            │
└─────────────────┬────────────────────────────────┘
                  │ Raw JSON / XML Stream
                  ▼
┌──────────────────────────────────────────────────┐
│                 FASE 2: TRANSFORM                 │
│  - Deterministic Parser (DOI, URLs, Dates)       │
│  - NLP Normalizer (IndoBERT/spaCy: NER Gelar/Nama)│
│  - Keyword Enrichment (LLM Fallback)             │
│  - Semantic & Fuzzy Deduplication (Levenshtein)  │
│  - Grounding & Leaf-Value Quality Gatekeeper     │
└─────────────────┬────────────────────────────────┘
                  │ Standardized JSON Payload (Valid Pydantic)
                  ▼
┌──────────────────────────────────────────────────┐
│                    FASE 3: LOAD                   │
│  - Batch Dispatcher (50-100 items/chunk)         │
│  - Token Authentication & Queue Delivery         │
└─────────────────┬────────────────────────────────┘
                  │ POST /api/crawling/import (status: pending)
                  ▼
       [ Web Utama Laravel (UIM) ]
    (Human-in-the-Loop / Verifikasi Pustakawan)
```

---

### 1.2 Dekonstruksi Komparatif Arsitektur ETL

| Dimensi Rekayasa | Pendekatan Konvensional (Baseline) | Desain Arsitektur Blueprint UIM | Keunggulan & Justifikasi Teknis |
| :--- | :--- | :--- | :--- |
| **Protokol Ekstraksi** | Scraping HTML statis / OAI-PMH XML tunggal | Multi-protokol REST API (Crossref, DOAJ, OpenAlex) + OAI-PMH inkremental | Kecepatan penarikan data hingga 10x lipat, minim risiko pemblokiran IP via structured API headers & cursor pagination. |
| **Normalisasi Penulis** | Regex parsing sederhana atau pemisahan tanda koma standar | Neuro-symbolic: Regex untuk pola baku + NLP Model (IndoBERT fine-tuned / spaCy) | Mampu memisahkan gelar hierarkis, adat, keagamaan, dan afiliasi institusi yang tercampur di nama pengarang lokal Indonesia (skor F1 > 0.90 vs baseline 0.52). |
| **Deduplikasi Data** | SQL Exact Match (`WHERE title = ...`) | Multi-tier: Exact Match (DOI) + Jarak Edit String (Levenshtein) + Cosine Similarity Vektor | Mengeliminasi duplikasi tersembunyi akibat perbedaan penulisan huruf besar/kecil, typo OCR, atau pemendekan nama. |
| **Mitigasi Output LLM** | Panggilan LLM mentah (raw prompt) atau schema generation langsung | Schema-Constrained Decoding + Grounding Verification (Leaf-Value Checking) | Mencegah "Pajak Kualitas Semantik" (*Semantic Quality Tax*), halusinasi leaf-value, dan inkonsistensi array mapping. |
| **Penjaminan Mutu Proyek** | Model CRISP-DM statis | Kerangka Kerja **CRISP-ML(Q)** dengan MLOps & Quality Assurance | Pemantauan berkelanjutan terhadap *concept drift*, degradasi format publisher, serta kalibrasi model inferensi. |

---

### 1.3 Analisis Celah Riset (Research Gaps) & Strategi Solusi Teknis

Berdasarkan telaah mendalam terhadap 5 celah riset yang disoroti dalam dokumen referensi, berikut formulasi solusi teknis yang akan diwujudkan ke dalam kode program:

```
┌──────────────────────────────────────────────┐
│  5 Research Gaps dalam Ekstraksi Akademik   │
└──────────────────────┬───────────────────────┘
                       │
       ┌───────────────┼───────────────┬────────────────┬──────────────┐
       ▼               ▼               ▼                ▼              ▼
[Gap 1: MLOps-ETL] [Gap 2: Semantic] [Gap 3: Adaptive] [Gap 4: HITL]  [Gap 5: Ontologi]
  Decoupled Model    Grounding Post-   Cost-Latency     Thresholded    Multi-Protocol
  Registry & CI/CD   Validator Gate   Routing Engine     Pending Queue  Canonical Schema
```

1. **Keterputusan MLOps dan Pipa ETL (Gap 1):**
   * *Masalah:* Pembaruan model NLP (IndoBERT/spaCy) atau penyesuaian instruksi prompt sering kali menghentikan (*downtime*) proses penarikan data harian.
   * *Solusi Terapan:* Pemisahan komponen inferensi ke dalam *service layer* atau *Model Registry* lokal terisolasi. Pipa ETL memanggil model melalui adapter pattern sehingga model dapat di-update tanpa mematikan harvester background jobs.
2. **Kompensasi Semantic Quality Tax pada JSON Pydantic (Gap 2):**
   * *Masalah:* Pemaksaan skema JSON secara ketat dapat memicu substitusi nilai daun palsu (*silent hallucination*).
   * *Solusi Terapan:* Implementasi lapisan *Post-Extraction Grounding Validator*. Setiap nilai teks (judul, pengarang, tahun) yang dihasilkan model dicocokkan kembali ke dokumen asal menggunakan rasio *token overlap* (Jaccard similarity > 0.85). Jika gagal lolos, sistem mengembalikan nilai fallback original mentah.
3. **Ketiadaan Middleware Orkestrasi Hibrida Adaptif (Gap 3):**
   * *Masalah:* Menggunakan LLM untuk semua rekod memicu latensi tinggi (13+ detik/item) dan biaya komputasi besar; sebaliknya parser aturan gagal pada teks ambigu.
   * *Solusi Terapan:* *Adaptive Complexity Router*. Dokumen diuji terlebih dahulu melalui parser deterministik (Regex/heuristik). Jika tingkat ambiguitas (skor entropi teks atau rasio pola yang tidak dikenali) melebihi ambang batas ($\tau > 0.3$), data dialirkan ke model NLP/LLM. Latensi terpangkas menjadi < 1 detik/item.
4. **Fragmentasi Mekanisme Human-in-the-Loop (HITL) (Gap 4):**
   * *Masalah:* Menunggu verifikasi pustakawan secara sinkron akan memacetkan proses crawling volume tinggi.
   * *Solusi Terapan:* Asynchronous Deferred Status Architecture. Seluruh data hasil transformasi dimuat ke Web Laravel dengan parameter `"status": "pending"`. Dashboard admin web Laravel menyediakan antarmuka persetujuan (approve/reject/edit) tanpa menghambat *pipeline harvester* yang terus bekerja.
5. **Harmonisasi Ontologi Multi-Protokol (Gap 5):**
   * *Masalah:* Perbedaan struktur data drastis antara Dublin Core XML (OAI-PMH) dan JSON bersarang (Crossref/OpenAlex).
   * *Solusi Terapan:* *Canonical Intermediate Representation (CIR)*. Modul extractor memetakan seluruh format masuk ke satu model internal (Pydantic Base Model) yang netral sebelum dialirkan ke tahap Transformasi.

---

## 2. Rencana Kerja Pengembangan Aplikasi (Work Plan Roadmap)

Pengembangan dirancang mengikuti siklus **CRISP-ML(Q)** yang dipadukan dengan metodologi **Agile Scrum (Sprint 2 Mingguan)** selama 14 minggu (selaras dengan satu semester akademik perkuliahan).

```mermaid
gantt
    title Roadmap Pengembangan Modul Harvester & ETL-NLP (14 Minggu)
    dateFormat  YYYY-MM-DD
    section Sprint 1: Setup & Design
    Analisis Kebutuhan & Desain Arsitektur :2026-11-16, 7d
    Setup Dev Environment & Kontrak Pydantic :2026-11-23, 7d
    section Sprint 2: Harvester Engine
    Harvester Core Async (httpx) & Rate Limiting :2026-11-30, 7d
    Konektor Crossref, OpenAlex & DOAJ :2026-12-07, 7d
    section Sprint 3: NLP & Cleansing
    Cleansing Engine & Regex Normalizer :2026-12-14, 7d
    IndoBERT/spaCy NER Penulis & Gelar Akademik :2026-12-21, 7d
    section Sprint 4: Deduplikasi & AI
    Fuzzy Deduplication & Cosine Similarity :2026-12-28, 7d
    Keyword Enrichment (LLM Fallback) & Grounding :2027-01-04, 7d
    section Sprint 5: Dispatcher & Laravel
    Batch Payload Packager & API Dispatcher :2027-01-11, 7d
    Integrasi Endpoint Laravel & Mock API Testing :2027-01-18, 7d
    section Sprint 6: Automation & MLOps
    Penjadwalan Otomatis (APScheduler/Celery) :2027-01-25, 7d
    Monitoring Logging & Error Handling :2027-02-01, 7d
    section Sprint 7: Evaluasi & Uji Coba
    Benchmark Evaluasi (F1, Latensi, Throughput) :2027-02-08, 7d
    Dokumentasi Final & Laporan Skripsi/Tugas Akhir :2027-02-15, 7d
```

---

### 2.1 Rincian Struktur Kerja (Work Breakdown Structure / WBS)

#### **Sprint 1 (Minggu 1-2): Fondasi Arsitektur, Lingkungan Kerja, & Skema CIR**
* **Fokus:** Setup repositori, virtual environment, dependensi, dan penetapan kontrak data.
* **Aktivitas Spesifik:**
  1. Inisialisasi struktur proyek Python (`poetry` atau `venv` + `requirements.txt`).
  2. Implementasi skema data kanonikal menggunakan **Pydantic v2** (`PublicationMetadata`, `AuthorEntity`, `BatchPayload`).
  3. Konfigurasi file konfigurasi sentral (`config.yaml` / `.env`) untuk endpoint API, API keys, dan parameter rate limiting.
  4. Penyusunan pipeline pengujian unit (*pytest*) awal untuk validasi skema.
* **Deliverables:**
  * Skeleton repositori modular dengan struktur direktori standar produksi.
  * Model validasi Pydantic yang 100% kompatibel dengan kontrak endpoint Laravel.

#### **Sprint 2 (Minggu 3-4): Rekayasa Engine Ekstraksi (Multi-Source Harvester)**
* **Fokus:** Pembuatan modul *Extract* asinkron berkecepatan tinggi yang patuh rate limit.
* **Aktivitas Spesifik:**
  1. Membangun kelas dasar `BaseHarvester` dengan dukungan asynchronous HTTP client (`httpx`).
  2. Implementasi modul konektor khusus:
     * `CrossrefHarvester`: Penelusuran filter afiliasi institusi ("Universitas Islam Madura" dan variasi kata kunci).
     * `OpenAlexHarvester`: Navigasi cursor pagination dan ROR ID filtering.
     * `DOAJHarvester`: Penelusuran artikel open access.
  3. Mengembangkan middleware pengendali lalu lintas (*Token Bucket Rate Limiter* dan algoritma *Exponential Backoff* saat HTTP 429).
  4. Penyimpanan data hasil panen sementara ke *raw cache* (JSON Lines / SQLite) guna mengantisipasi gangguan jaringan.
* **Deliverables:**
  * Engine ekstraksi multi-sumber yang mampu menyedot > 1.000 publikasi mentah tanpa memicu pemblokiran IP.

#### **Sprint 3 (Minggu 5-6): Transformasi Tahap I — Data Cleansing & NLP NER Penulis**
* **Fokus:** Pembersihan data bising dan ekstraksi entitas pengarang Indonesia.
* **Aktivitas Spesifik:**
  1. Implementasi filter *Data Cleansing*: Eliminasi rekod dengan atribut esensial yang hilang (tanpa judul atau tanpa tahun).
  2. Pemetaan jenis dokumen (*document_type normalization*) dari string heterogen eksternal menjadi format standar (`"jurnal"`, `"prosiding"`, `"buku"`).
  3. Membangun pipeline NER untuk normalisasi nama penulis:
     * Komponen pembersihan gelar terstruktur (menggunakan kamus leksikal gelar Indonesia: Dr., Prof., Ir., S.T., M.Kom., Hj., Lc., dll.).
     * Fine-tuning / integrasi model Transformer lokal (**IndoBERT** / **spaCy Indonesian Model**) untuk memisahkan nama murni dari entitas institusi/afiliasi yang tersisa.
  4. Pengujian akurasi pemisahan gelar dan nama pada korpus uji 200 data sampel.
* **Deliverables:**
  * Modul `AuthorNormalizer` dengan F1-Score ekstraksi nama murni > 0.90.

#### **Sprint 4 (Minggu 7-8): Transformasi Tahap II — Deduplikasi Semantik & Keyword Enrichment**
* **Fokus:** Penyaringan duplikasi dan pengayaan kata kunci via LLM.
* **Aktivitas Spesifik:**
  1. Membangun modul `SemanticDeduplicator`:
     * Tingkat 1: Verifikasi eksak DOI (Normalisasi prefix/suffix).
     * Tingkat 2: Fuzzy String Matching menggunakan *Levenshtein Distance* & *Token Sort Ratio* (`thefuzz`) pada judul artikel (threshold $\ge 88\%$).
     * Tingkat 3: Vektor embedding cepat (Sentence-Transformers / MiniLM) untuk verifikasi kesamaan semantik abstrak.
  2. Membangun modul `KeywordEnricher`:
     * Deteksi artikel tanpa atribut kata kunci (`keywords = []`).
     * Panggilan terisolasi ke API LLM / model ringkasan ekstraktif (KeyBERT) untuk menghasilkan 3-5 kata kunci representatif dari abstrak.
  3. Implementasi *Leaf-Value Grounding Validator* untuk memastikan kata kunci dan metadata tidak berhalusinasi.
* **Deliverables:**
  * Pipeline deduplikasi memori yang menyaring data duplikat dengan presisi $\ge 98\%$.
  * Generator kata kunci otomatis untuk artikel berketerangan kosong.

#### **Sprint 5 (Minggu 9-10): Modul Load & Integrasi Kontrak API Laravel**
* **Fokus:** Pembungkusan payload standar dan pengiriman batch massal ke Web Utama.
* **Aktivitas Spesifik:**
  1. Implementasi modul `BatchDispatcher`: Pengemasan rekod ke dalam *chunk* berisi 50-100 item sesuai spesifikasi.
  2. Penyesuaian header autentikasi HTTP (Bearer Token / API Secret Key) untuk akses ke server Laravel UIM.
  3. Konfigurasi penembakan request ke endpoint target `POST /api/crawling/import`.
  4. Penanganan respon balik server Laravel:
     * Logging status sukses (`200 OK` / `201 Created`).
     * Mekanisme *retry queue* untuk data yang gagal diimpor akibat kendala jaringan internal.
  5. Validasi status impor: Semua rekod masuk dengan flag `"status": "pending"` untuk verifikasi pustakawan.
* **Deliverables:**
  * Modul pengirim data massal teruji aman tanpa menyebabkan *server overload* pada backend Laravel.

#### **Sprint 6 (Minggu 11-12): Otomatisasi (Scheduler), Logging & MLOps Monitoring**
* **Fokus:** Penjadwalan periodik dan sistem pemantauan otonom.
* **Aktivitas Spesifik:**
  1. Integrasi modul penjadwalan otomatis menggunakan **APScheduler** atau **Celery + Redis** (opsi penjadwalan mingguan/tengah malam).
  2. Implementasi *Structured Logging* (`loguru` / standard `logging`) yang mencatat: jumlah harvested, duplikat tereliminasi, waktu eksekusi, dan konsumsi memori.
  3. Pembuatan notifikasi pelaporan ringkas (opsional: notifikasi webhook Slack/Telegram atau email alert jika terjadi kegagalan fatal).
  4. Pengemasan aplikasi ke dalam wadah **Docker & Docker Compose** untuk mempermudah *deployment* pada server lokal/kampus.
* **Deliverables:**
  * Pipeline ETL yang berjalan mandiri secara terjadwal dengan pelaporan log komprehensif.

#### **Sprint 7 (Minggu 13-14): Evaluasi Metrik, Uji Performa, & Dokumentasi Akhir**
* **Fokus:** Tolok ukur performa (*benchmarking*), audit kualitas, dan penulisan laporan.
* **Aktivitas Spesifik:**
  1. Pengujian performa komparatif sistem:
     * Pengukuran *Throughput* (jumlah dokumen/menit).
     * Pengukuran rata-rata latensi pemrosesan hibrida per dokumen (target: $\le 1.0$ detik).
     * Evaluasi F1-Score NER pengarang dan akurasi deduplikasi.
  2. Pengujian integrasi menyeluruh (*End-to-End Testing*) dari proses panen hingga muncul di antarmuka review pustakawan web Laravel.
  3. Penyusunan dokumentasi teknis kode (*API reference*, *user manual*, petunjuk instalasi).
  4. Penyusunan Bab Metodologi, Implementasi, dan Pengujian untuk Laporan Penelitian / Skripsi Tugas Akhir.
* **Deliverables:**
  * Laporan evaluasi kuantitatif sistem.
  * Kode sumber terdokumentasi rapi siap serah-terima ke tim Web Development UIM.

---

## 3. Matriks Alokasi Peran, Risiko, dan Mitigasi

### 3.1 Distribusi Peran & Tanggung Jawab Tim
Meskipun difokuskan pada peran mandiri/tim kecil mahasiswa Fokus 2, alokasi fungsi rekayasa dibagi ke dalam peran konseptual berikut:

| Peran Konseptual | Tanggung Jawab Utama | Toolchain Kunci |
| :--- | :--- | :--- |
| **Data Engineer (Lead)** | Arsitektur ETL, Harvester Engine, Scheduler, Integrasi API Laravel | Python, `httpx`, `pydantic`, `APScheduler`, Docker |
| **NLP / AI Specialist** | Normalisasi teks, Model IndoBERT/spaCy NER, Deduplikasi Semantik | `spaCy`, `transformers`, `thefuzz`, `torch` |
| **QA & Database Engineer** | Validasi skema, Kontrol Kualitas Leaf-Value, Benchmarking & Testing | `pytest`, SQLite/PostgreSQL, Locust/Benchmarking scripts |

---

### 3.2 Matriks Manajemen Risiko Teknis

| Risiko Teknis | Tingkat Keparahan | Probabilitas | Rencana Mitigasi |
| :--- | :--- | :--- | :--- |
| **Pemblokiran IP oleh API Eksternal (HTTP 429)** | Tinggi | Sedang | Menerapkan *token bucket rate limiter*, menambahkan *User-Agent* resmi institusi, serta algoritma *exponential backoff with jitter*. |
| **Halusinasi Ekstraksi Nilai Daun oleh LLM** | Sangat Tinggi | Rendah | Menggunakan pendekatan hibrida deterministik utama; membatasi LLM hanya pada enrichment kata kunci dan menerapkan *grounding validator*. |
| **Overload Server Web Laravel saat Batch Import** | Sedang | Sedang | Membatasi batch size (50-100 item/request), menyisipkan *delay pacing* antar-batch (1-2 detik), dan menyediakan endpoint *health-check*. |
| **Nama Pengarang Lokal yang Ekstrem Bising** | Sedang | Tinggi | Penggabungan kamus aturan reguler (*regex token masking*) untuk gelar umum sebelum dialirkan ke model penandaan urutan (*NER sequence model*). |
| **Beban Komputasi Model Transformer Terlalu Berat** | Sedang | Sedang | Menggunakan model terkuantisasi (ONNX / INT8) atau model spasial ringan seperti IndoBERT-lite/spaCy small, tanpa memerlukan GPU server mahal. |

---

## 4. Parameter Keberhasilan & Indikator Kinerja Kunci (KPI)

Keberhasilan implementasi modul ini diukur berdasarkan metrik teknis kuantitatif berikut:

```
┌────────────────────────────────────────────────────────┐
│               TARGET INDIKATOR KINERJA (KPI)           │
├────────────────────────────────┬───────────────────────┤
│ Metrik                         │ Target Standar        │
├────────────────────────────────┼───────────────────────┤
│ F1-Score NER Penulis (Indo)    │ ≥ 0.90                │
│ Presisi Deduplikasi Semantik   │ ≥ 98%                 │
│ Rerata Latensi Pemrosesan      │ ≤ 1.0 detik / rekod   │
│ Kepatuhan Skema Validasi       │ 100% lolos Pydantic   │
│ Toleransi Kesalahan API        │ 0 Unhandled Exception │
│ Status Import Payload          │ 100% flagged 'pending'│
└────────────────────────────────┴───────────────────────┘
```

---

## 5. Rekomendasi Langkah Awal Eksekusi (Action Items Minggu Ini)
1. **Inisialisasi Repositori:** Membentuk struktur direktori proyek Python modular (`src/extract`, `src/transform`, `src/load`, `src/common`).
2. **Implementasi Kontrak Data:** Menuliskan model skema Pydantic `PublicationPayload` sesuai JSON kontrak API Web Laravel.
3. **Penyusunan Script Harvester Prototipe:** Menguji coba HTTP request asinkron ke API Crossref dan OpenAlex dengan parameter pencarian `"Universitas Islam Madura"` untuk mengukur kualitas data mentah aktual.
4. **Koordinasi Tim Web Development:** Melakukan konfirmasi ketersediaan dan kesiapan endpoint API Laravel `POST /api/crawling/import` serta token autentikasi yang diperlukan.

