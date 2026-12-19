"""
tests/test_performance_v2.py
============================
Skrip Uji Performa & Audit Mutu Komprehensif Sistem v2.0 (ETL, NLP, Skema 18 Atribut, & Dashboard).
Dijalankan secara read-only terhadap kode inti aplikasi (tanpa mengubah src/ maupun mock_server/).

Menghasilkan laporan terminal serta menyimpan log lengkap ke:
output/hasil_uji_performa_v2.txt
"""

import asyncio
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import statistics
import sys
import time
import tracemalloc
from typing import Any, Dict, List, Set, Tuple

# Pastikan root proyek berada di sys.path agar berjalan saat dipanggil langsung
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient

from mock_server.app import app
from src.extract.crossref import CrossrefHarvester
from src.extract.openalex import OpenAlexHarvester
from src.load.schema import PublicationItem
from src.transform.cleaner import (
    DataCleaner,
    clean_abstract_text,
    is_relevant_institution_record,
    to_title_case_if_caps,
)
from src.transform.deduplicator import SemanticDeduplicator
from src.transform.ner_author import (
    AuthorNormalizer,
    deduplicate_name_tokens,
    is_institution_name,
    strip_academic_titles,
)
from src.transform.normalizer import (
    MetadataNormalizer,
    normalize_document_type,
    normalize_journal_focus,
    normalize_language,
    normalize_physical_description,
)


# ---------------------------------------------------------------------------
# KONSTANTA KORPUS & SKEMA
# ---------------------------------------------------------------------------
CORPUS_30_AUTHORS: List[Tuple[str, str]] = [
    ("Prof. Dr. Ir. H. Ahmad Fauzi, M.Kom., Ph.D.", "Ahmad Fauzi"),
    ("Dr. Hj. Siti Nurhaliza, M.Pd., M.Ed.", "Siti Nurhaliza"),
    ("K.H. Mustofa Bisri, Lc., M.A.", "Mustofa Bisri"),
    ("Ir. Budi Susilo, S.T., M.T.", "Budi Susilo"),
    ("Prof. Dr. dr. Faisal Rahmat, Sp.A(K).", "Faisal Rahmat"),
    ("Drs. Muhammad Ali, M.Si.", "Muhammad Ali"),
    ("Dra. Sri Wahyuni, M.M.", "Sri Wahyuni"),
    ("Ust. Hendra Gunawan, S.Ag., M.Ag.", "Hendra Gunawan"),
    ("Raden Mas Joko Sutrisno, S.H., M.H.", "Joko Sutrisno"),
    ("Andi Wijaya, S.Kom., M.Cs.", "Andi Wijaya"),
    ("Dr. Eng. Ilham Habibie, M.Sc.", "Ilham Habibie"),
    ("H. Taufiqurrahman, S.E., M.E.", "Taufiqurrahman"),
    ("Kyai Syamsul Arifin, M.Pd.I.", "Syamsul Arifin"),
    ("Prof. Arief Anshori, Ph.D.", "Arief Anshori"),
    ("drg. Ratna Sari Dewi, M.Kes.", "Ratna Sari Dewi"),
    ("Moh. Da’i Bachiar (Universitas Islam Madura)", "Moh. Da’i Bachiar"),
    ("Achmad Mulyadi, S.Sos., M.Sos.", "Achmad Mulyadi"),
    ("Ns. Yuliana Safitri, S.Kep., M.Kep.", "Yuliana Safitri"),
    ("Apt. Rahmat Hidayat, S.Farm., M.Farm.", "Rahmat Hidayat"),
    ("Prof. Dr. Ir. KH. Salahuddin Wahid", "Salahuddin Wahid"),
    ("Sp.THT-BKL dr. Puguh Setyo Nurgoroho", "Puguh Setyo Nurgoroho"),
    ("dr. Puguh Setyo Nurgoroho, Sp.THT-BKL", "Puguh Setyo Nurgoroho"),
    ("Sp.PD dr. Bambang Hermanto", "Bambang Hermanto"),
    ("drg. Ratna Sari Dewi, Sp.KGA", "Ratna Sari Dewi"),
    ("dr. Faisal Rahmat, Sp.A(K)", "Faisal Rahmat"),
    ("Hozairi Hozairi", "Hozairi"),
    ("Nfn Iswahyudi", "Iswahyudi"),
    ("Subsp.Onk dr. Hendra Wijaya, Sp.B", "Hendra Wijaya"),
    ("Prof. Dr. H. M. Zainuddin, M.A.", "M. Zainuddin"),
    ("Bdn. Siti Aminah, S.Tr.Keb.", "Siti Aminah"),
]

EXPECTED_18_FIELDS: List[str] = [
    # 12 Atribut Katalogisasi
    "title",
    "authors",
    "edition",
    "journal_focus",
    "isbn",
    "publisher",
    "year",
    "publish_place",
    "physical_description",
    "subjects",
    "language",
    "abstract",
    # 6 Atribut Teknis / Indeks
    "doi",
    "url",
    "source",
    "document_type",
    "affiliations",
    "keywords",
]


def _calc_percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


# ---------------------------------------------------------------------------
# 1. UJI AuthorNormalizer (AKURASI & 5 KASUS TEPI)
# ---------------------------------------------------------------------------
def audit_author_normalizer() -> Dict[str, Any]:
    normalizer = AuthorNormalizer()
    total = len(CORPUS_30_AUTHORS)
    tp = 0
    fp = 0
    fn = 0
    failed_corpus_cases: List[Dict[str, str]] = []

    for raw_name, expected in CORPUS_30_AUTHORS:
        predicted, titles = normalizer.clean_single_author(raw_name)
        is_match = predicted.strip().lower() == expected.strip().lower()
        if is_match:
            tp += 1
        else:
            fp += 1
            fn += 1
            failed_corpus_cases.append(
                {
                    "bagian": "1. AuthorNormalizer (Korpus 30)",
                    "kasus": raw_name,
                    "expected": expected,
                    "actual": predicted,
                }
            )

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1_score = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = tp / total if total > 0 else 0.0

    edge_cases_spec = [
        ("1a. Gelar vokasi terapan (S.Tr.Keb.)", "Bdn. Siti Aminah, S.Tr.Keb.", "Siti Aminah"),
        ("1b. Superskrip Unicode", "Ganies Riza Aristya¹", "Ganies Riza Aristya"),
        ("1c. Awalan NIM mahasiswa", "NIM.: 20101040030 Farah Bilqis Kansa", "Farah Bilqis Kansa"),
        ("1d. Tanda hubung berspasi", "Widia - Setiawan", "Widia Setiawan"),
        ("1e. Nama bermarga hubung rapat (utuh)", "Kartika Widayati Taroeno-Hariadi", "Kartika Widayati Taroeno-Hariadi"),
    ]

    edge_results: List[Dict[str, Any]] = []
    for label, raw_input, expected in edge_cases_spec:
        predicted, _ = normalizer.clean_single_author(raw_input)
        passed = predicted == expected
        edge_results.append(
            {
                "label": label,
                "raw": raw_input,
                "expected": expected,
                "actual": predicted,
                "status": "PASS" if passed else "FAIL",
            }
        )
        if not passed:
            failed_corpus_cases.append(
                {
                    "bagian": "1. AuthorNormalizer (Kasus Tepi)",
                    "kasus": f"{label}: '{raw_input}'",
                    "expected": expected,
                    "actual": predicted,
                }
            )

    return {
        "total_corpus": total,
        "exact_matches": tp,
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1_score, 4),
        "edge_cases": edge_results,
        "failed_cases": failed_corpus_cases,
    }


# ---------------------------------------------------------------------------
# 2. UJI DataCleaner & MetadataNormalizer
# ---------------------------------------------------------------------------
def audit_cleaner_and_normalizer() -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    failed_cases: List[Dict[str, str]] = []

    def record_check(name: str, expected: Any, actual: Any) -> None:
        ok = actual == expected
        checks.append(
            {
                "name": name,
                "expected": str(expected),
                "actual": str(actual),
                "status": "PASS" if ok else "FAIL",
            }
        )
        if not ok:
            failed_cases.append(
                {
                    "bagian": "2. DataCleaner & MetadataNormalizer",
                    "kasus": name,
                    "expected": str(expected),
                    "actual": str(actual),
                }
            )

    # 2a. html.unescape() & \xa0 pada judul & abstrak
    raw_rec = {
        "title": "Sistem&nbsp;Informasi&mdash;Akademik\xa0Kampus &amp; Data",
        "authors": ["Ahmad Fauzi"],
        "year": 2025,
        "abstract": "<p>Abstrak&nbsp;analisis&mdash;performa\xa0sistem&nbsp;&nbsp;informasi.</p>",
    }
    cleaned_rec = DataCleaner.clean_record(raw_rec) or {}
    clean_title = cleaned_rec.get("title")
    clean_abs = cleaned_rec.get("abstract")
    record_check(
        "2a. html.unescape() & hapus \\xa0 pada title",
        "Sistem Informasi—Akademik Kampus & Data",
        clean_title,
    )
    record_check(
        "2b. html.unescape() & hapus \\xa0 pada abstract",
        "analisis—performa sistem informasi.",
        clean_abs,
    )
    record_check(
        "2c. clean_abstract_text bebas \\xa0",
        "Uji—teks bersih",
        clean_abstract_text("Uji&mdash;teks\xa0bersih"),
    )

    # 2d. physical_description halaman tunggal & rentang berbeda
    record_check("2d-1. physical_description ('63', '63')", "hlm. 63", normalize_physical_description("63", "63"))
    record_check("2d-2. physical_description ('63-63', None)", "hlm. 63", normalize_physical_description("63-63", None))
    record_check(
        "2d-3. physical_description ('05007-05007', None)",
        "hlm. 05007",
        normalize_physical_description("05007-05007", None),
    )
    record_check("2d-4. physical_description ('146', '154')", "hlm. 146-154", normalize_physical_description("146", "154"))

    # 2e. journal_focus & language normalization
    record_check("2e-1. journal_focus Informatika", "Teknik Informatika", normalize_journal_focus(["Computer Science", "Artificial Intelligence"]))
    record_check("2e-2. journal_focus Agama", "Agama", normalize_journal_focus(["Islamic Studies"]))
    record_check("2e-3. journal_focus Ekonomi", "Ekonomi dan Bisnis", normalize_journal_focus(["Economics and Finance"]))
    record_check("2e-4. language 'id' -> 'Indonesia'", "Indonesia", normalize_language("id"))
    record_check("2e-5. language 'en' -> 'Inggris'", "Inggris", normalize_language("en"))

    # 2f. MetadataNormalizer end-to-end
    norm_item = MetadataNormalizer().transform(
        {
            "title": "Studi&nbsp;Sistem&mdash;Informasi",
            "authors": ["Dr. Ganies Riza Aristya¹"],
            "year": 2025,
            "abstract": "Kajian&nbsp;informatika\xa0modern.",
            "source": "Crossref",
            "url": "https://doi.org/10.1234/test",
            "first_page": "63",
            "last_page": "63",
            "language": "id",
            "keywords": ["Computer Science"],
        }
    )
    record_check("2f. MetadataNormalizer -> physical_description", "hlm. 63", norm_item.physical_description if norm_item else None)
    record_check("2g. MetadataNormalizer -> language", "Indonesia", norm_item.language if norm_item else None)
    record_check("2h. MetadataNormalizer -> journal_focus", "Teknik Informatika", norm_item.journal_focus if norm_item else None)

    passed_count = sum(1 for c in checks if c["status"] == "PASS")
    return {
        "total_checks": len(checks),
        "passed_checks": passed_count,
        "all_passed": passed_count == len(checks),
        "checks": checks,
        "failed_cases": failed_cases,
    }


# ---------------------------------------------------------------------------
# 3. UJI SemanticDeduplicator (2 LAPIS)
# ---------------------------------------------------------------------------
def audit_semantic_deduplicator() -> Dict[str, Any]:
    pairs = [
        # Lapis 1: DOI identik / beda prefiks & kapital
        (
            "Lapis 1 (DOI normalisasi)",
            PublicationItem(
                title="Implementasi NLP pada Dokumen Akademik",
                authors=["Ahmad Fauzi"],
                year=2024,
                doi="10.1234/UIM.2024.01",
                source="OpenAlex",
                url="https://doi.org/10.1234/uim.2024.01",
            ),
            PublicationItem(
                title="Implementasi NLP Pada Dokumen Akademik UIM",
                authors=["Ahmad F."],
                year=2024,
                doi="https://doi.org/10.1234/uim.2024.01",
                source="Crossref",
                url="https://doi.org/10.1234/uim.2024.01",
            ),
            True,
        ),
        # Lapis 2: Tanpa DOI, fuzzy judul >= 88%
        (
            "Lapis 2 (Fuzzy judul >= 88%, tanpa DOI)",
            PublicationItem(
                title="Penerapan Algoritma Convolutional Neural Network untuk Deteksi Penyakit Daun",
                authors=["Budi Santoso"],
                year=2025,
                doi=None,
                source="OpenAlex",
                url="https://openalex.org/W1",
            ),
            PublicationItem(
                title="Penerapan Algoritma Convolutional Neural Network Untuk Deteksi Penyakit Daun.",
                authors=["Budi Santoso"],
                year=2025,
                doi=None,
                source="Crossref",
                url="https://crossref.org/1",
            ),
            True,
        ),
        # Kontrol Negatif 1: Mirip sebagian tetapi berbeda topik (tidak boleh false positive)
        (
            "Kontrol Negatif (Topik berbeda)",
            PublicationItem(
                title="Analisis Sentimen Pengguna Aplikasi Belanja Online Menggunakan Naive Bayes",
                authors=["Siti Aminah"],
                year=2024,
                doi="10.1234/nb.01",
                source="OpenAlex",
                url="https://doi.org/10.1234/nb.01",
            ),
            PublicationItem(
                title="Analisis Sentimen Masyarakat terhadap Kebijakan Pajak Daerah Menggunakan SVM",
                authors=["Siti Aminah"],
                year=2024,
                doi="10.1234/svm.02",
                source="Crossref",
                url="https://doi.org/10.1234/svm.02",
            ),
            False,
        ),
        # Kontrol Negatif 2: Tanpa DOI dan judul berbeda total
        (
            "Kontrol Negatif (Tanpa DOI, judul berbeda)",
            PublicationItem(
                title="Rancang Bangun Sistem Informasi Perpustakaan Berbasis Web",
                authors=["Hozairi"],
                year=2023,
                doi=None,
                source="OpenAlex",
                url="https://openalex.org/W2",
            ),
            PublicationItem(
                title="Pengaruh Pupuk Organik terhadap Pertumbuhan Tanaman Jagung di Pamekasan",
                authors=["Hozairi"],
                year=2023,
                doi=None,
                source="Crossref",
                url="https://crossref.org/2",
            ),
            False,
        ),
    ]

    correct = 0
    false_positives = 0
    details: List[Dict[str, Any]] = []
    failed_cases: List[Dict[str, str]] = []

    for label, item_a, item_b, expected_dup in pairs:
        dedup = SemanticDeduplicator(fuzzy_threshold=88)
        res = dedup.deduplicate([item_a, item_b])
        detected_dup = len(res) == 1
        ok = detected_dup == expected_dup
        if ok:
            correct += 1
        elif detected_dup and not expected_dup:
            false_positives += 1

        details.append(
            {
                "label": label,
                "expected_dup": expected_dup,
                "detected_dup": detected_dup,
                "status": "PASS" if ok else "FAIL",
            }
        )
        if not ok:
            failed_cases.append(
                {
                    "bagian": "3. SemanticDeduplicator",
                    "kasus": label,
                    "expected": f"Duplikat={expected_dup}",
                    "actual": f"Duplikat={detected_dup}",
                }
            )

    accuracy = correct / len(pairs) if pairs else 0.0
    return {
        "total_pairs": len(pairs),
        "correct": correct,
        "false_positives": false_positives,
        "accuracy": round(accuracy, 4),
        "details": details,
        "failed_cases": failed_cases,
    }


# ---------------------------------------------------------------------------
# 4. UJI END-TO-END PIPELINE & PROFILING (UIM, 2020-2026)
# ---------------------------------------------------------------------------
async def audit_e2e_pipeline() -> Dict[str, Any]:
    query = "Universitas Islam Madura"
    tahun_awal = 2020
    tahun_akhir = 2026
    max_records = 300

    tracemalloc.start()
    t_total_start = time.perf_counter()

    # FASE 1: EXTRACT
    t_extract_start = time.perf_counter()
    openalex = OpenAlexHarvester(rate_limit_rps=5.0)
    crossref = CrossrefHarvester(rate_limit_rps=5.0)

    openalex_records: List[Dict[str, Any]] = []
    crossref_records: List[Dict[str, Any]] = []
    extract_errors: List[str] = []

    try:
        openalex_records = await openalex.harvest(query=query, max_records=max_records)
    except Exception as err:
        extract_errors.append(f"OpenAlex error: {err}")
    finally:
        await openalex.close()

    try:
        crossref_records = await crossref.harvest(query=query, max_records=max_records)
    except Exception as err:
        extract_errors.append(f"Crossref error: {err}")
    finally:
        await crossref.close()

    raw_records = openalex_records + crossref_records
    t_extract = time.perf_counter() - t_extract_start

    # FASE 2: TRANSFORM (Cleaner, Filter Tahun 2020-2026, Author NER, Dedup 2 Lapis)
    t_transform_start = time.perf_counter()
    cleaned_records: List[Dict[str, Any]] = []
    for rec in raw_records:
        if not is_relevant_institution_record(rec, query=query):
            continue
        cleaned = DataCleaner.clean_record(rec)
        if cleaned:
            tahun_terbit = int(cleaned.get("year", 0))
            if tahun_awal <= tahun_terbit <= tahun_akhir:
                cleaned_records.append(cleaned)

    transformed_items: List[PublicationItem] = []
    validation_errors = 0

    for rec in cleaned_records:
        raw_authors = rec.get("authors", [])
        pure_authors: List[str] = []
        for author in raw_authors:
            if is_institution_name(author):
                continue
            clean_name = strip_academic_titles(author)
            clean_name = deduplicate_name_tokens(clean_name)
            if not clean_name or is_institution_name(clean_name) or clean_name == "Anonim":
                continue
            pure_authors.append(clean_name)
        if not pure_authors:
            pure_authors = ["Anonim"]

        doc_type = normalize_document_type(rec.get("document_type"))
        doi = rec.get("doi")
        clean_doi = str(doi).replace("https://doi.org/", "").strip() if doi else None
        url = rec.get("url") or (f"https://doi.org/{clean_doi}" if clean_doi else "https://crossref.org")
        item_source = rec.get("source", "Crossref")
        clean_title = to_title_case_if_caps(rec.get("title", ""))

        raw_keywords = [str(k).strip() for k in (rec.get("keywords") or []) if k and str(k).strip()]
        raw_subjects = [str(s).strip() for s in (rec.get("subjects") or []) if s and str(s).strip()]
        merged_subjects: List[str] = []
        seen_subj: Set[str] = set()
        for val in raw_subjects + raw_keywords:
            if val.lower() not in seen_subj:
                merged_subjects.append(val)
                seen_subj.add(val.lower())

        clean_language = normalize_language(rec.get("language"))
        clean_phys_desc = rec.get("physical_description") or normalize_physical_description(
            rec.get("first_page"), rec.get("last_page")
        )
        focus_candidates = list(rec.get("_focus_candidates") or [])
        focus_candidates.extend(merged_subjects)
        clean_journal_focus = rec.get("journal_focus") or normalize_journal_focus(focus_candidates)

        try:
            item = PublicationItem(
                title=clean_title,
                authors=pure_authors,
                edition=rec.get("edition"),
                journal_focus=clean_journal_focus,
                isbn=rec.get("isbn"),
                publisher=rec.get("publisher"),
                year=int(rec["year"]) if rec.get("year") is not None else None,
                publish_place=rec.get("publish_place"),
                physical_description=clean_phys_desc,
                subjects=merged_subjects,
                language=clean_language,
                abstract=rec.get("abstract"),
                doi=clean_doi,
                source=item_source,
                url=url,
                document_type=doc_type,
                keywords=list(merged_subjects),
                affiliations=rec.get("affiliations", []),
            )
            transformed_items.append(item)
        except Exception:
            validation_errors += 1

    # Hitung duplikat Lapis 1 (DOI) & Lapis 2 (Fuzzy >= 88%) secara eksplisit
    dummy_markers = ["analisis kinerja jaringan kampus", "10.1234/net.01", "10.123/dummy"]
    non_dummy_items = [
        item for item in transformed_items
        if not any(
            m in item.title.lower() or m in str(item.doi or "").lower() or m in str(item.url or "").lower()
            for m in dummy_markers
        )
    ]

    dedup_l1 = SemanticDeduplicator(fuzzy_threshold=88)
    after_doi_items = dedup_l1.deduplicate_by_doi(non_dummy_items)
    doi_duplicates_removed = len(non_dummy_items) - len(after_doi_items)

    dedup_l2 = SemanticDeduplicator(fuzzy_threshold=88)
    final_unique_items = dedup_l2.deduplicate_by_title_fuzzy(after_doi_items)
    fuzzy_duplicates_removed = len(after_doi_items) - len(final_unique_items)

    total_duplicates_removed = doi_duplicates_removed + fuzzy_duplicates_removed
    t_transform = time.perf_counter() - t_transform_start

    # FASE 3: LOAD (Validasi & Ekspor JSON sementara agar tidak menimpa file produksi)
    t_load_start = time.perf_counter()
    export_records = [item.model_dump(exclude={"status"}) for item in final_unique_items]
    temp_export_path = ROOT_DIR / "output" / "_perf_v2_snapshot.json"
    temp_export_path.parent.mkdir(parents=True, exist_ok=True)
    with open(temp_export_path, "w", encoding="utf-8") as f:
        json.dump(export_records, f, indent=2, ensure_ascii=False)
    t_load = time.perf_counter() - t_load_start

    t_total = time.perf_counter() - t_total_start
    _, peak_mem_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Audit Skema 18 Atribut & Bebas Field 'status'
    with open(temp_export_path, "r", encoding="utf-8") as f:
        loaded_json = json.load(f)

    # Bersihkan file temp snapshot
    if temp_export_path.exists():
        temp_export_path.unlink()

    records_with_all_18_fields = 0
    records_with_status_field = 0
    schema_failed_cases: List[Dict[str, str]] = []
    doc_type_dist = Counter()
    optional_field_coverage = Counter()

    for idx, rec in enumerate(loaded_json):
        keys = set(rec.keys())
        missing = [k for k in EXPECTED_18_FIELDS if k not in keys]
        has_status = "status" in keys
        if not missing and len(keys) == len(EXPECTED_18_FIELDS):
            records_with_all_18_fields += 1
        else:
            schema_failed_cases.append(
                {
                    "bagian": "4. Audit Skema 18 Atribut",
                    "kasus": f"Rekod indeks {idx} ({rec.get('title', '')[:40]})",
                    "expected": f"18 field ({EXPECTED_18_FIELDS})",
                    "actual": f"Missing={missing}, Extra={list(keys - set(EXPECTED_18_FIELDS))}",
                }
            )
        if has_status:
            records_with_status_field += 1

        doc_type_dist[str(rec.get("document_type", "jurnal")).lower()] += 1
        for opt_k in ("journal_focus", "publisher", "language", "physical_description", "isbn", "edition", "publish_place"):
            if rec.get(opt_k):
                optional_field_coverage[opt_k] += 1

    total_exported = len(loaded_json)
    schema_18_pct = (records_with_all_18_fields / total_exported * 100.0) if total_exported > 0 else 0.0
    transform_ms_per_doc = ((t_transform * 1000.0) / len(cleaned_records)) if cleaned_records else 0.0

    return {
        "query": query,
        "year_range": f"{tahun_awal}-{tahun_akhir}",
        "raw_openalex": len(openalex_records),
        "raw_crossref": len(crossref_records),
        "raw_total": len(raw_records),
        "cleaned_filtered_2020_2026": len(cleaned_records),
        "transformed_valid": len(transformed_items),
        "validation_errors": validation_errors,
        "doi_duplicates_removed": doi_duplicates_removed,
        "fuzzy_duplicates_removed": fuzzy_duplicates_removed,
        "total_duplicates_removed": total_duplicates_removed,
        "final_unique_exported": total_exported,
        "doc_type_distribution": dict(doc_type_dist),
        "optional_field_coverage": dict(optional_field_coverage),
        "t_extract_sec": round(t_extract, 4),
        "t_transform_sec": round(t_transform, 4),
        "t_load_sec": round(t_load, 4),
        "t_total_sec": round(t_total, 4),
        "transform_ms_per_doc": round(transform_ms_per_doc, 4),
        "peak_ram_mb": round(peak_mem_bytes / (1024 * 1024), 2),
        "schema_18_compliance_pct": round(schema_18_pct, 2),
        "records_with_all_18_fields": records_with_all_18_fields,
        "records_with_status_field": records_with_status_field,
        "extract_errors": extract_errors,
        "failed_cases": schema_failed_cases,
    }


# ---------------------------------------------------------------------------
# 5. UJI ENDPOINT DASHBOARD FASTAPI (10 ITERASI)
# ---------------------------------------------------------------------------
def audit_fastapi_dashboard() -> Dict[str, Any]:
    client = TestClient(app)
    iterations = 10

    root_times: List[float] = []
    root_statuses: List[int] = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        resp = client.get("/")
        root_times.append((time.perf_counter() - t0) * 1000.0)
        root_statuses.append(resp.status_code)

    dl_times: List[float] = []
    dl_statuses: List[int] = []
    dl_size_bytes = 0
    for _ in range(iterations):
        t0 = time.perf_counter()
        resp = client.get("/download-json")
        dl_times.append((time.perf_counter() - t0) * 1000.0)
        dl_statuses.append(resp.status_code)
        if resp.status_code == 200:
            dl_size_bytes = len(resp.content)

    all_root_200 = all(s == 200 for s in root_statuses)
    all_dl_200 = all(s == 200 for s in dl_statuses)

    failed_cases: List[Dict[str, str]] = []
    if not all_root_200:
        failed_cases.append(
            {
                "bagian": "5. FastAPI Dashboard",
                "kasus": "GET /",
                "expected": "HTTP 200 (10x)",
                "actual": f"Statuses={root_statuses}",
            }
        )
    if not all_dl_200:
        failed_cases.append(
            {
                "bagian": "5. FastAPI Dashboard",
                "kasus": "GET /download-json",
                "expected": "HTTP 200 (10x)",
                "actual": f"Statuses={dl_statuses}",
            }
        )

    return {
        "iterations": iterations,
        "get_root": {
            "all_200": all_root_200,
            "statuses": root_statuses,
            "mean_ms": round(statistics.mean(root_times), 2),
            "p95_ms": round(_calc_percentile(root_times, 95), 2),
            "min_ms": round(min(root_times), 2),
            "max_ms": round(max(root_times), 2),
        },
        "get_download_json": {
            "all_200": all_dl_200,
            "statuses": dl_statuses,
            "file_size_kb": round(dl_size_bytes / 1024.0, 2),
            "mean_ms": round(statistics.mean(dl_times), 2),
            "p95_ms": round(_calc_percentile(dl_times, 95), 2),
            "min_ms": round(min(dl_times), 2),
            "max_ms": round(max(dl_times), 2),
        },
        "failed_cases": failed_cases,
    }


# ---------------------------------------------------------------------------
# 6. FORMATTER LAPORAN & PENYIMPANAN LOG
# ---------------------------------------------------------------------------
def format_report(results: Dict[str, Any]) -> str:
    ner = results["author_ner"]
    cleaner = results["cleaner_normalizer"]
    dedup = results["deduplication"]
    e2e = results["e2e_pipeline"]
    srv = results["fastapi_dashboard"]

    all_failed: List[Dict[str, str]] = []
    all_failed.extend(ner["failed_cases"])
    all_failed.extend(cleaner["failed_cases"])
    all_failed.extend(dedup["failed_cases"])
    all_failed.extend(e2e["failed_cases"])
    all_failed.extend(srv["failed_cases"])

    kpi_rows = [
        ("1. Akurasi F1-Score Author NER (30 sampel)", ">= 0.90", f"{ner['f1_score']:.4f} ({ner['exact_matches']}/{ner['total_corpus']})", "PASS" if ner["f1_score"] >= 0.90 else "FAIL"),
        ("1b. Edge Case: Gelar Vokasi S.Tr.Keb.", "Bersih tanpa gelar", ner["edge_cases"][0]["actual"], ner["edge_cases"][0]["status"]),
        ("1c. Edge Case: Superskrip Unicode", "Ganies Riza Aristya", ner["edge_cases"][1]["actual"], ner["edge_cases"][1]["status"]),
        ("1d. Edge Case: Awalan NIM Mahasiswa", "Farah Bilqis Kansa", ner["edge_cases"][2]["actual"], ner["edge_cases"][2]["status"]),
        ("1e. Edge Case: Tanda Hubung Berspasi", "Widia Setiawan", ner["edge_cases"][3]["actual"], ner["edge_cases"][3]["status"]),
        ("1f. Edge Case: Nama Bermarga Hubung Rapat", "Kartika Widayati Taroeno-Hariadi", ner["edge_cases"][4]["actual"], ner["edge_cases"][4]["status"]),
        ("2. DataCleaner & MetadataNormalizer Checks", f"{cleaner['total_checks']}/{cleaner['total_checks']} PASS", f"{cleaner['passed_checks']}/{cleaner['total_checks']} PASS", "PASS" if cleaner["all_passed"] else "FAIL"),
        ("3. Akurasi SemanticDeduplicator (0 FP)", "100% & 0 FP", f"{dedup['accuracy']*100:.1f}% (FP={dedup['false_positives']})", "PASS" if dedup["accuracy"] == 1.0 and dedup["false_positives"] == 0 else "FAIL"),
        ("4a. E2E Pipeline (UIM 2020-2026) Data Bersih", "> 0 dokumen", f"{e2e['final_unique_exported']} unik (dari {e2e['raw_total']} mentah)", "PASS" if e2e["final_unique_exported"] > 0 else "FAIL"),
        ("4b. Kepatuhan Skema Pydantic v2 (18 Atribut)", "100.0%", f"{e2e['schema_18_compliance_pct']}% ({e2e['records_with_all_18_fields']}/{e2e['final_unique_exported']})", "PASS" if e2e["schema_18_compliance_pct"] == 100.0 else "FAIL"),
        ("4c. Isolasi Atribut Legacy 'status'", "0 rekod", f"{e2e['records_with_status_field']} rekod", "PASS" if e2e["records_with_status_field"] == 0 else "FAIL"),
        ("4d. Kecepatan Transformasi & Peak RAM", "< 50 ms/dok & < 100 MB", f"{e2e['transform_ms_per_doc']} ms/dok | {e2e['peak_ram_mb']} MB", "PASS" if e2e["transform_ms_per_doc"] < 50 and e2e["peak_ram_mb"] < 100 else "FAIL"),
        ("5a. Dashboard GET / (10 iterasi HTTP 200)", "HTTP 200", f"Mean={srv['get_root']['mean_ms']}ms | P95={srv['get_root']['p95_ms']}ms", "PASS" if srv["get_root"]["all_200"] else "FAIL"),
        ("5b. Dashboard GET /download-json (10x 200)", "HTTP 200", f"Mean={srv['get_download_json']['mean_ms']}ms | P95={srv['get_download_json']['p95_ms']}ms", "PASS" if srv["get_download_json"]["all_200"] else "FAIL"),
    ]

    lines: List[str] = []
    lines.append("=" * 95)
    lines.append("LAPORAN UJI PERFORMA & AUDIT MUTU SISTEM v2.0 (READ-ONLY VERIFICATION)")
    lines.append(f"Waktu Eksekusi: {results['timestamp']}")
    lines.append("=" * 95)

    lines.append("\n[1] EVALUASI AUTHOR NORMALIZER (30 KORPUS + 5 KASUS TEPI)")
    lines.append(f"  - Precision : {ner['precision']:.4f} | Recall : {ner['recall']:.4f} | F1-Score : {ner['f1_score']:.4f} | Accuracy : {ner['accuracy']*100:.2f}% ({ner['exact_matches']}/{ner['total_corpus']})")
    for ec in ner["edge_cases"]:
        lines.append(f"  - [{ec['status']}] {ec['label']}: '{ec['raw']}' -> '{ec['actual']}' (Target: '{ec['expected']}')")

    lines.append("\n[2] EVALUASI DATA CLEANER & METADATA NORMALIZER")
    for ch in cleaner["checks"]:
        lines.append(f"  - [{ch['status']}] {ch['name']}: '{ch['actual']}' (Target: '{ch['expected']}')")

    lines.append("\n[3] EVALUASI SEMANTIC DEDUPLICATOR (2 LAPIS)")
    lines.append(f"  - Akurasi: {dedup['accuracy']*100:.2f}% ({dedup['correct']}/{dedup['total_pairs']}) | False Positives: {dedup['false_positives']}")
    for d in dedup["details"]:
        lines.append(f"  - [{d['status']}] {d['label']} -> Duplikat Terdeteksi={d['detected_dup']} (Target={d['expected_dup']})")

    lines.append("\n[4] UJI END-TO-END PIPELINE & PROFILING (UIM | 2020-2026)")
    lines.append(f"  - Data Mentah Diserap       : {e2e['raw_total']} rekod (OpenAlex: {e2e['raw_openalex']}, Crossref: {e2e['raw_crossref']})")
    lines.append(f"  - Lolos Cleaner & Thn 2020+ : {e2e['cleaned_filtered_2020_2026']} rekod")
    lines.append(f"  - Duplikat Dieliminasi      : {e2e['total_duplicates_removed']} rekod (Lapis 1 DOI: {e2e['doi_duplicates_removed']}, Lapis 2 Fuzzy >=88%: {e2e['fuzzy_duplicates_removed']})")
    lines.append(f"  - Data Unik Final Diekspor  : {e2e['final_unique_exported']} rekod")
    lines.append(f"  - Distribusi document_type  : {json.dumps(e2e['doc_type_distribution'], ensure_ascii=False)}")
    lines.append(f"  - Cakupan Field Katalogisasi: {json.dumps(e2e['optional_field_coverage'], ensure_ascii=False)}")
    lines.append(f"  - Waktu per Fase (detik)    : Extract={e2e['t_extract_sec']}s | Transform={e2e['t_transform_sec']}s | Load={e2e['t_load_sec']}s | Total={e2e['t_total_sec']}s")
    lines.append(f"  - Kecepatan Transformasi    : {e2e['transform_ms_per_doc']} ms/dokumen")
    lines.append(f"  - Puncak Memori RAM (Heap)  : {e2e['peak_ram_mb']} MB")
    lines.append(f"  - Validasi Skema 18 Atribut : {e2e['schema_18_compliance_pct']}% ({e2e['records_with_all_18_fields']}/{e2e['final_unique_exported']}) | Rekod ber-'status': {e2e['records_with_status_field']}")
    if e2e["extract_errors"]:
        lines.append(f"  - Catatan Extractor         : {e2e['extract_errors']}")

    lines.append("\n[5] UJI ENDPOINT DASHBOARD FASTAPI (TestClient, 10 ITERASI)")
    lines.append(f"  - GET /              : Status 200 ({srv['get_root']['all_200']}) | Mean={srv['get_root']['mean_ms']} ms | P95={srv['get_root']['p95_ms']} ms (Min={srv['get_root']['min_ms']} ms, Max={srv['get_root']['max_ms']} ms)")
    lines.append(f"  - GET /download-json : Status 200 ({srv['get_download_json']['all_200']}) | Mean={srv['get_download_json']['mean_ms']} ms | P95={srv['get_download_json']['p95_ms']} ms | Size={srv['get_download_json']['file_size_kb']} KB")

    lines.append("\n" + "=" * 95)
    lines.append("RINGKASAN TABEL INDIKATOR KPI")
    lines.append("=" * 95)
    lines.append(f"{'Indikator KPI':<46} | {'Target':<20} | {'Hasil Aktual':<36} | {'Status'}")
    lines.append("-" * 115)
    for kpi, target, actual, st in kpi_rows:
        lines.append(f"{kpi:<46} | {target:<20} | {actual:<36} | {st}")
    lines.append("=" * 95)

    lines.append(f"\nDAFTAR KASUS GAGAL ({len(all_failed)} KASUS):")
    if not all_failed:
        lines.append("  - Tidak ada kasus yang gagal.")
    else:
        for i, fc in enumerate(all_failed, 1):
            lines.append(f"  {i}. [{fc['bagian']}] {fc['kasus']}")
            lines.append(f"     Expected: {fc['expected']}")
            lines.append(f"     Actual  : {fc['actual']}")

    lines.append("\n" + "=" * 95)
    return "\n".join(lines)


async def run_full_audit() -> Dict[str, Any]:
    ner_res = audit_author_normalizer()
    cleaner_res = audit_cleaner_and_normalizer()
    dedup_res = audit_semantic_deduplicator()
    e2e_res = await audit_e2e_pipeline()
    srv_res = audit_fastapi_dashboard()

    results = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "author_ner": ner_res,
        "cleaner_normalizer": cleaner_res,
        "deduplication": dedup_res,
        "e2e_pipeline": e2e_res,
        "fastapi_dashboard": srv_res,
    }

    report_text = format_report(results)
    print(report_text)

    out_log = ROOT_DIR / "output" / "hasil_uji_performa_v2.txt"
    out_log.parent.mkdir(parents=True, exist_ok=True)
    with open(out_log, "w", encoding="utf-8") as f:
        f.write(report_text + "\n")

    print(f"\n[LOG TERSIMPAN] {out_log}")
    return results


# Entrypoint untuk pytest agar tetap ramah saat pytest dijalankan
def test_performance_v2_offline_and_dashboard_checks():
    ner = audit_author_normalizer()
    assert ner["f1_score"] >= 0.90
    cleaner = audit_cleaner_and_normalizer()
    assert cleaner["all_passed"] is True
    dedup = audit_semantic_deduplicator()
    assert dedup["accuracy"] == 1.0
    assert dedup["false_positives"] == 0
    srv = audit_fastapi_dashboard()
    assert srv["get_root"]["all_200"] is True
    assert srv["get_download_json"]["all_200"] is True


if __name__ == "__main__":
    asyncio.run(run_full_audit())
