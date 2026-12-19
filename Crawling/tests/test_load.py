"""
tests/test_load.py
==================
Pengujian unit untuk modul pengiriman data massal (Fase 3: Load):
- BatchDispatcher: chunking data (50-100 item)
- BatchDispatcher: pengiriman HTTP POST ke Mock Server dengan validasi Bearer Token
- Penanganan empty payload dan response status
"""

import asyncio
import pytest
import httpx
from src.load.schema import PublicationItem
from src.load.dispatcher import BatchDispatcher
from mock_server.app import app, EXPECTED_TOKEN


def test_dispatcher_chunking():
    """
    Menguji fungsi chunking BatchDispatcher membagi data sesuai batch_size.
    """
    dispatcher = BatchDispatcher(batch_size=50)

    dummy_item = PublicationItem(
        title="Publikasi Riset UIM",
        authors=["Ahmad"],
        year=2026,
        source="Crossref",
        url="https://doi.org/10.123/dummy",
        status="pending"
    )
    items = [dummy_item] * 120

    chunks = dispatcher.chunk_items(items)

    assert len(chunks) == 3
    assert len(chunks[0]) == 50
    assert len(chunks[1]) == 50
    assert len(chunks[2]) == 20


def test_dispatcher_empty_items():
    """
    Menguji bahwa pengiriman list kosong ditangani tanpa error.
    """
    dispatcher = BatchDispatcher()
    result = dispatcher.dispatch([])
    assert result.get("total_records", result.get("total_items")) == 0


def test_dispatcher_mock_app_integration():
    """
    Menguji BatchDispatcher mengirim batch publikasi ke mock FastAPI app
    menggunakan httpx.AsyncClient dengan ASGI transport.
    """
    async def _test():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            dispatcher = BatchDispatcher(
                endpoint_url="http://testserver/api/crawling/import",
                api_token=EXPECTED_TOKEN,
                batch_size=50
            )

            sample_item = PublicationItem(
                title="Analisis Kinerja Jaringan Kampus",
                authors=["Fauzi"],
                year=2026,
                source="Crossref",
                url="https://doi.org/10.1234/net.01",
                status="pending"
            )

            res = await dispatcher.send_single_batch(
                client=client,
                batch=[sample_item],
                batch_index=1,
                total_batches=1
            )

            assert res["status"] == "success"
            assert res["count"] == 1
            assert res["response"]["success"] is True
            assert res["response"]["total_imported"] == 1
            assert res["response"]["status"] == "pending"

    asyncio.run(_test())
