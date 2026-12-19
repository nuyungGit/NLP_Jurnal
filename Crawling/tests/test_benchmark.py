"""
tests/test_benchmark.py
=======================
Pengujian unit untuk modul benchmark evaluasi kuantitatif (src/benchmark.py).
"""

from src.benchmark import evaluate_ner_f1, evaluate_deduplication, evaluate_latency


def test_evaluate_ner_f1_metrics():
    """
    Menguji bahwa evaluasi F1-Score NER pengarang mencapai target minimal >= 0.90.
    """
    res = evaluate_ner_f1()
    assert res["total_samples"] == 10
    assert res["correct_matches"] >= 9
    assert res["f1_score"] >= 0.90
    assert res["precision"] >= 0.90
    assert res["recall"] >= 0.90


def test_evaluate_deduplication_metrics():
    """
    Menguji bahwa reduksi duplikasi semantik berhasil mendeteksi seluruh data ganda.
    """
    res = evaluate_deduplication()
    assert res["total_input_records"] == 20
    assert res["actual_unique_retained"] == 15
    assert res["actual_duplicates_removed"] == 5
    assert res["reduction_success_rate_pct"] == 100.0


def test_evaluate_latency_metrics():
    """
    Menguji bahwa latensi komputasi berada di bawah batas wajar (< 1 detik per rekod).
    """
    res = evaluate_latency()
    assert res["iterations"] == 100
    assert res["avg_latency_per_record_sec"] < 1.0
    assert res["throughput_records_per_sec"] > 10.0

