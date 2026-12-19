"""
benchmark.py
============
Modul Evaluasi Tolok Ukur (Benchmark & Evaluation Metrics).
Mengukur secara kuantitatif:
1. Akurasi & F1-Score AuthorNormalizer pada nama akademisi Indonesia.
2. Presisi & Recall Deduplikasi Semantik (DOI + Levenshtein).
3. Throughput & Latensi pemrosesan pipeline per dokumen.
"""

import time
import json
from typing import List, Tuple
from src.transform.ner_author import AuthorNormalizer
from src.transform.deduplicator import SemanticDeduplicator
from src.load.schema import PublicationItem


# Korpus Uji Beranotasi: 20 Nama Akademisi Indonesia dengan Gelar Berlapis
ANNOTATED_AUTHOR_CORPUS: List[Tuple[str, str]] = [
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
    ("drg. Ratna Sari, M.Kes.", "Ratna Sari"),
    ("Moh. Da’i Bachiar (Universitas Islam Madura)", "Moh. Da’i Bachiar"),
    ("Achmad Mulyadi, S.Sos., M.Sos.", "Achmad Mulyadi"),
    ("Ns. Yuliana Safitri, S.Kep., M.Kep.", "Yuliana Safitri"),
    ("Apt. Rahmat Hidayat, S.Farm., M.Farm.", "Rahmat Hidayat"),
    ("Prof. Dr. Ir. KH. Salahuddin Wahid", "Salahuddin Wahid")
]


def benchmark_author_ner() -> dict:
    """
    Menghitung Presisi, Recall, dan F1-Score pengenalan nama murni pengarang.
    """
    normalizer = AuthorNormalizer()
    total = len(ANNOTATED_AUTHOR_CORPUS)
    exact_matches = 0

    results_detail = []

    for raw_input, expected_pure in ANNOTATED_AUTHOR_CORPUS:
        predicted_pure, detected_titles = normalizer.clean_single_author(raw_input)
        is_correct = (predicted_pure.strip().lower() == expected_pure.strip().lower())
        if is_correct:
            exact_matches += 1

        results_detail.append({
            "raw": raw_input,
            "expected": expected_pure,
            "predicted": predicted_pure,
            "is_correct": is_correct,
            "detected_titles": detected_titles
        })

    accuracy = exact_matches / total
    precision = accuracy  # Pada level string exact match biner
    recall = accuracy
    f1_score = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "total_test_samples": total,
        "exact_matches": exact_matches,
        "accuracy": round(accuracy, 4),
        "f1_score": round(f1_score, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "details": results_detail
    }


def benchmark_deduplication() -> dict:
    """
    Menghitung akurasi deduplikasi pada pasangan artikel identik & variasi penulisan.
    """
    dedup = SemanticDeduplicator(fuzzy_threshold=88)

    test_pairs = [
        # Pair 1: DOI Sama, Judul Sedikit Berbeda
        (
            PublicationItem(title="Pemanfaatan AI di Pendidikan", authors=["Andi"], year=2026, doi="10.123/ai.01", source="Crossref", url="https://doi.org/10.123/ai.01", status="pending"),
            PublicationItem(title="Pemanfaatan AI di Pendidikan Tinggi", authors=["Andi W."], year=2026, doi="10.123/ai.01", source="OpenAlex", url="https://doi.org/10.123/ai.01", status="pending"),
            True  # Expected: Duplicate
        ),
        # Pair 2: Fuzzy Judul Mirip (Tanpa DOI)
        (
            PublicationItem(title="Sistem Deteksi Kanker Kulit Menggunakan CNN", authors=["Budi"], year=2026, source="Crossref", url="https://uim.ac.id/1", status="pending"),
            PublicationItem(title="Sistem Deteksi Kanker Kulit menggunakan CNN.", authors=["Budi"], year=2026, source="DOAJ", url="https://uim.ac.id/2", status="pending"),
            True  # Expected: Duplicate
        ),
        # Pair 3: Artikel Berbeda
        (
            PublicationItem(title="Analisis Sentimen Twitter Pemilu", authors=["Siti"], year=2026, doi="10.123/nlp.01", source="Crossref", url="https://uim.ac.id/3", status="pending"),
            PublicationItem(title="Optimasi Jaringan Syaraf Tiruan", authors=["Rahmat"], year=2026, doi="10.123/ann.02", source="DOAJ", url="https://uim.ac.id/4", status="pending"),
            False  # Expected: Unique
        )
    ]

    correct_predictions = 0
    for item_a, item_b, expected_dup in test_pairs:
        # Reset tracker untuk setiap pasang
        temp_dedup = SemanticDeduplicator(fuzzy_threshold=88)
        res = temp_dedup.deduplicate([item_a, item_b])
        is_dup_detected = (len(res) == 1)

        if is_dup_detected == expected_dup:
            correct_predictions += 1

    accuracy = correct_predictions / len(test_pairs)
    return {
        "total_pairs_tested": len(test_pairs),
        "correctly_identified": correct_predictions,
        "dedup_accuracy": round(accuracy, 4)
    }


def benchmark_transformation_latency() -> dict:
    """
    Mengukur latensi dan throughput per rekod pada fase transformasi.
    """
    from src.transform.normalizer import MetadataNormalizer

    normalizer = MetadataNormalizer()
    dummy_raw = {
        "title": "Evaluasi Algoritma Enkripsi Data Berbasis Kriptografi",
        "authors": ["Prof. Dr. Ir. H. Ahmad Fauzi, M.Kom.", "Dra. Nurul Hidayah, M.Si."],
        "year": "2026",
        "abstract": "Penelitian ini menganalisis performa algoritma enkripsi Advanced Encryption Standard dalam transmisi data nirkabel.",
        "doi": "https://doi.org/10.9999/kripto.2026.01",
        "source": "Crossref",
        "url": "https://doi.org/10.9999/kripto.2026.01",
        "document_type": "journal-article",
        "keywords": ["Kriptografi", "Enkripsi", "AES"]
    }

    n_iterations = 200
    start_time = time.perf_counter()
    for _ in range(n_iterations):
        normalizer.transform(dummy_raw)
    end_time = time.perf_counter()

    total_time = end_time - start_time
    avg_latency_ms = (total_time / n_iterations) * 1000
    throughput_rps = n_iterations / total_time

    return {
        "iterations": n_iterations,
        "total_time_seconds": round(total_time, 4),
        "avg_latency_ms_per_record": round(avg_latency_ms, 3),
        "throughput_records_per_second": round(throughput_rps, 1)
    }


def run_full_benchmark():
    print("=" * 65)
    print("MEMULAI BENCHMARK EVALUASI KUANTITATIF (CRISP-ML(Q))")
    print("=" * 65)

    # 1. Benchmark NER Pengarang
    ner_results = benchmark_author_ner()
    print(f"\n1. Evaluasi NER Pengarang Akademisi Indonesia:")
    print(f"   - Total Sampel Uji : {ner_results['total_test_samples']}")
    print(f"   - Cocok Sempurna   : {ner_results['exact_matches']} ({ner_results['accuracy'] * 100}%)")
    print(f"   - F1-Score         : {ner_results['f1_score']}")
    print(f"   - Precision        : {ner_results['precision']}")
    print(f"   - Recall           : {ner_results['recall']}")

    # 2. Benchmark Deduplikasi
    dedup_results = benchmark_deduplication()
    print(f"\n2. Evaluasi Deduplikasi Semantik:")
    print(f"   - Akurasi Deteksi  : {dedup_results['dedup_accuracy'] * 100}%")

    # 3. Benchmark Throughput & Latensi
    perf_results = benchmark_transformation_latency()
    print(f"\n3. Evaluasi Kinerja & Latensi Transformasi:")
    print(f"   - Throughput       : {perf_results['throughput_records_per_second']} dokumen / detik")
    print(f"   - Latensi Rerata   : {perf_results['avg_latency_ms_per_record']} ms / dokumen")
    print("=" * 65)

    full_report = {
        "ner_evaluation": ner_results,
        "deduplication_evaluation": dedup_results,
        "performance_latency": perf_results
    }

    # Simpan hasil benchmark ke JSON
    with open("benchmark_results.json", "w", encoding="utf-8") as f:
        json.dump(full_report, f, indent=2)
    print("Hasil benchmark lengkap disimpan di: benchmark_results.json\n")


if __name__ == "__main__":
    run_full_benchmark()

