"""
tests/test_extract.py
=====================
Pengujian unit untuk modul ekstraksi (Fase 1: Extract):
- Rate Limiter & Token Bucket
- Normalisasi metadata OpenAlex
- Normalisasi metadata DOAJ
- Penyimpanan file cache staging (.jsonl)
"""

import asyncio
import os
import json
from src.extract.rate_limiter import TokenBucketRateLimiter
from src.extract.openalex import OpenAlexHarvester
from src.extract.doaj import DOAJHarvester


def test_token_bucket_rate_limiter():
    """
    Menguji bahwa rate limiter dapat mengakuisisi token dengan benar.
    """
    async def _test():
        limiter = TokenBucketRateLimiter(rate_limit_rps=10.0, capacity=2.0)
        await limiter.acquire(1.0)
        assert limiter.tokens <= 2.0

    asyncio.run(_test())


def test_openalex_abstract_reconstruction():
    """
    Menguji kemampuan OpenAlexHarvester merekonstruksi teks abstrak
    dari struktur inverted index.
    """
    harvester = OpenAlexHarvester()
    inverted_index = {
        "Pemanfaatan": [0],
        "Artificial": [1],
        "Intelligence": [2],
        "di": [3],
        "Perguruan": [4],
        "Tinggi": [5]
    }
    reconstructed = harvester._reconstruct_abstract(inverted_index)
    assert reconstructed == "Pemanfaatan Artificial Intelligence di Perguruan Tinggi"


def test_openalex_item_normalization():
    """
    Menguji normalisasi rekod OpenAlex mentah ke representasi internal.
    """
    harvester = OpenAlexHarvester()
    raw_item = {
        "display_name": "Sistem Informasi Akademik",
        "publication_year": 2026,
        "doi": "https://doi.org/10.1234/uim.2026.01",
        "authorships": [
            {"author": {"display_name": "Ahmad Fauzi"}},
            {"author": {"display_name": "Budi Santoso"}}
        ],
        "type": "journal-article",
        "concepts": [{"display_name": "Computer Science"}]
    }
    normalized = harvester._normalize_openalex_item(raw_item)
    assert normalized["title"] == "Sistem Informasi Akademik"
    assert normalized["year"] == 2026
    assert normalized["doi"] == "10.1234/uim.2026.01"
    assert len(normalized["authors"]) == 2
    assert normalized["authors"][0] == "Ahmad Fauzi"
    assert normalized["source"] == "OpenAlex"


def test_doaj_item_normalization():
    """
    Menguji normalisasi rekod DOAJ mentah (bibjson) ke format internal.
    """
    harvester = DOAJHarvester()
    raw_item = {
        "bibjson": {
            "title": "Jurnal Ilmu Komputer Madura",
            "year": "2026",
            "author": [{"name": "Dr. Siti Aminah"}],
            "identifier": [{"type": "doi", "id": "10.5678/jikm.v1.01"}],
            "keywords": ["AI", "NLP"]
        }
    }
    normalized = harvester._normalize_doaj_item(raw_item)
    assert normalized["title"] == "Jurnal Ilmu Komputer Madura"
    assert normalized["year"] == 2026
    assert normalized["doi"] == "10.5678/jikm.v1.01"
    assert normalized["authors"] == ["Dr. Siti Aminah"]
    assert normalized["source"] == "DOAJ"


def test_save_raw_cache_creates_jsonl():
    """
    Menguji bahwa save_raw_cache berhasil menulis file format <tanggal>_<sumber>.jsonl.
    """
    harvester = OpenAlexHarvester()
    dummy_records = [
        {"title": "Test 1", "source": "OpenAlex"},
        {"title": "Test 2", "source": "OpenAlex"}
    ]
    filepath = harvester.save_raw_cache(dummy_records)

    assert os.path.exists(filepath)
    assert filepath.endswith("_openalex.jsonl")

    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()
        assert len(lines) >= 2
        last_rec = json.loads(lines[-1])
        assert last_rec["title"] == "Test 2"


def test_openalex_and_crossref_cataloging_attributes_extraction():
    """
    Menguji ekstraksi atribut katalogisasi tambahan (publisher, journal_focus,
    language, physical_description, edition, isbn, publish_place) dari OpenAlex & Crossref.
    """
    from src.extract.crossref import CrossrefHarvester

    oa_harvester = OpenAlexHarvester()
    raw_oa = {
        "display_name": "Klasifikasi Teks Berita Berbahasa Indonesia",
        "publication_year": 2025,
        "doi": "https://doi.org/10.1234/oa.2025",
        "language": "id",
        "authorships": [{"author": {"display_name": "Budi Santoso"}}],
        "primary_location": {
            "landing_page_url": "https://example.org/oa",
            "source": {"host_organization_name": "Universitas Islam Madura Press"},
        },
        "primary_topic": {
            "display_name": "Natural Language Processing",
            "subfield": {"display_name": "Artificial Intelligence"},
            "field": {"display_name": "Computer Science"},
            "domain": {"display_name": "Physical Sciences"},
        },
        "biblio": {"first_page": "12", "last_page": "24"},
        "concepts": [{"display_name": "Computer Science"}],
    }
    norm_oa = oa_harvester._normalize_openalex_item(raw_oa)
    assert norm_oa["publisher"] == "Universitas Islam Madura Press"
    assert norm_oa["journal_focus"] == "Teknik Informatika"
    assert norm_oa["language"] == "Indonesia"
    assert norm_oa["physical_description"] == "hlm. 12-24"
    assert norm_oa["subjects"] == ["Computer Science"]

    cr_harvester = CrossrefHarvester()
    raw_cr = {
        "title": ["Hukum Tata Negara Islam"],
        "author": [{"given": "Ahmad", "family": "Fauzi"}],
        "issued": {"date-parts": [[2024]]},
        "publisher": "Prenada Media",
        "publisher-location": "Jakarta",
        "edition-number": "3",
        "ISBN": ["978-602-9999-00-1"],
        "page": "101-125",
        "language": "ar",
        "subject": ["Law", "Islamic Studies"],
        "type": "book",
    }
    norm_cr = cr_harvester._normalize_crossref_item(raw_cr)
    assert norm_cr["publisher"] == "Prenada Media"
    assert norm_cr["publish_place"] == "Jakarta"
    assert norm_cr["edition"] == "3"
    assert norm_cr["isbn"] == "978-602-9999-00-1"
    assert norm_cr["physical_description"] == "hlm. 101-125"
    assert norm_cr["language"] == "Arab"
    assert norm_cr["journal_focus"] == "Hukum"

