"""
tests/test_e2e_pipeline.py
==========================
Pengujian integrasi menyeluruh (End-to-End Testing) untuk ETLPublicationPipeline.
Menguji aliran data dari ekstraksi, transformasi cerdas NLP, hingga pengiriman batch
ke server penerima (mock_server).
"""

import asyncio
import pytest
import httpx
from src.pipeline import ETLPublicationPipeline
from config.settings import settings


def test_pipeline_e2e_execution():
    """
    Skenario Integrasi E2E:
    1. Pastikan server penerima (mock_server) sedang berjalan pada port 8000.
    2. Jalankan pipeline.execute() untuk kueri 'Universitas Islam Madura'.
    3. Verifikasi seluruh item terkirim dengan status 'pending' dan skema valid.
    """
    # 1. Cek ketersediaan server
    try:
        res = httpx.get(f"{settings.laravel_api_base_url}/", timeout=2.0)
        server_ready = res.status_code == 200
    except Exception:
        server_ready = False

    if not server_ready:
        pytest.skip("Mock server tidak berjalan di port 8000. Lewati pengujian E2E jaringan.")

    # 2. Jalankan pipeline secara asinkron
    async def _run():
        pipeline = ETLPublicationPipeline()
        report = await pipeline.execute(
            query="Universitas Islam Madura",
            limit_per_source=5
        )
        return report

    report = asyncio.run(_run())

    # 3. Validasi Laporan Eksekusi
    assert report["raw_harvested_count"] > 0
    assert report["clean_items_count"] > 0
    assert report["clean_items_count"] <= report["raw_harvested_count"]
    assert report["duration_seconds"] > 0

    dispatched = report["dispatched_summary"]
    success_count = dispatched.get("successful_records", dispatched.get("successful_items", 0))
    failed_count = dispatched.get("failed_records", dispatched.get("failed_items", 0))
    assert success_count == report["clean_items_count"]
    assert failed_count == 0

    # 4. Verifikasi ke Mock Server bahwa data tersimpan dengan status 'pending'
    check_res = httpx.get(f"{settings.laravel_api_base_url}/api/crawling/recent?limit=5")
    assert check_res.status_code == 200
    stored_data = check_res.json()
    assert stored_data["total_count"] >= report["clean_items_count"]
    assert len(stored_data["recent_items"]) > 0

    # Pastikan flag status mutlak 'pending'
    for item in stored_data["recent_items"]:
        assert item["status"] == "pending"

