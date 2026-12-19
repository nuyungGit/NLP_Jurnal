"""
tests/test_schemas.py
=====================
Pengujian unit (unit tests) untuk validasi kontrak skema Pydantic v2:
- PublicationItem
- BatchImportPayload
"""

import pytest
from pydantic import ValidationError
from src.load.schema import PublicationItem, BatchImportPayload


def test_valid_publication_item():
    """
    Skenario 1: Menguji payload JSON yang valid sesuai spesifikasi kontrak API.
    Harus berhasil di-parsing tanpa memicu exception.
    """
    valid_data = {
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

    item = PublicationItem(**valid_data)

    assert item.title == "Pemanfaatan Artificial Intelligence dalam Pendidikan Tinggi"
    assert len(item.authors) == 2
    assert item.authors[0] == "Andi Wijaya"
    assert item.year == 2026
    assert item.doi == "10.1234/ai.2026.001"
    assert item.status == "pending"
    assert item.document_type == "jurnal"


def test_invalid_year_raises_error():
    """
    Skenario 2a: Menguji payload dengan tipe data tahun tidak valid (string alfabet).
    Harus memicu ValidationError.
    """
    invalid_data = {
        "title": "Studi Komparasi Machine Learning",
        "authors": ["Ahmad Fauzi"],
        "year": "tahun_dua_ribu_dua_enam",  # Bukan integer valid
        "source": "DOAJ",
        "url": "https://doaj.org/article/123",
        "status": "pending"
    }

    with pytest.raises(ValidationError) as exc_info:
        PublicationItem(**invalid_data)

    errors = exc_info.value.errors()
    assert any(err["loc"] == ("year",) for err in errors)


def test_empty_title_raises_error():
    """
    Skenario 2b: Menguji payload dengan judul kosong atau hanya spasi.
    Harus memicu ValidationError.
    """
    invalid_data = {
        "title": "   ",  # Spasi kosong
        "authors": ["Ahmad Fauzi"],
        "year": 2026,
        "source": "Crossref",
        "url": "https://doi.org/10.123/xyz",
        "status": "pending"
    }

    with pytest.raises(ValidationError) as exc_info:
        PublicationItem(**invalid_data)

    errors = exc_info.value.errors()
    assert any(err["loc"] == ("title",) for err in errors)


def test_empty_authors_raises_error():
    """
    Skenario 2c: Menguji payload tanpa nama penulis sama sekali.
    Harus memicu ValidationError.
    """
    invalid_data = {
        "title": "Analisis Data Mining",
        "authors": [],  # Penulis kosong
        "year": 2026,
        "source": "OpenAlex",
        "url": "https://openalex.org/W123",
        "status": "pending"
    }

    with pytest.raises(ValidationError) as exc_info:
        PublicationItem(**invalid_data)

    errors = exc_info.value.errors()
    assert any(err["loc"] == ("authors",) for err in errors)


def test_invalid_status_raises_error():
    """
    Skenario 2d: Menguji status selain 'pending' (misal: 'approved').
    Harus memicu ValidationError karena kontrak mewajibkan flag 'pending'.
    """
    invalid_data = {
        "title": "Implementasi Natural Language Processing",
        "authors": ["Siti Nurhaliza"],
        "year": 2026,
        "source": "Crossref",
        "url": "https://doi.org/10.123/nlp",
        "status": "approved"  # Status tidak diizinkan
    }

    with pytest.raises(ValidationError) as exc_info:
        PublicationItem(**invalid_data)

    errors = exc_info.value.errors()
    assert any(err["loc"] == ("status",) for err in errors)


def test_batch_payload_valid_and_limits():
    """
    Skenario 3: Menguji BatchImportPayload (pengemasan batch 1 s.d. 100 item).
    """
    sample_item = PublicationItem(
        title="Publikasi Sampel Batch",
        authors=["Penulis Satu"],
        year=2026,
        source="Crossref",
        url="https://doi.org/10.123/sample",
        status="pending"
    )

    # Valid: 1 item
    batch_valid = BatchImportPayload(items=[sample_item])
    assert len(batch_valid.items) == 1

    # Invalid: 0 item (min_length=1)
    with pytest.raises(ValidationError):
        BatchImportPayload(items=[])

    # Invalid: Lebih dari 100 item (max_length=100)
    with pytest.raises(ValidationError):
        BatchImportPayload(items=[sample_item] * 101)


def test_publication_item_cataloging_fields_and_optional_defaults():
    """
    Skenario 4: Menguji 12 atribut katalogisasi perpustakaan beserta default None/[]
    agar aman saat data API tidak lengkap, serta sinkronisasi subjects & keywords.
    """
    minimal_item = PublicationItem(
        title="Artikel Tanpa Data Lengkap",
        authors=["Ahmad Fauzi"],
        source="Crossref",
        url="https://doi.org/10.1234/minimal",
    )
    assert minimal_item.year is None
    assert minimal_item.edition is None
    assert minimal_item.journal_focus is None
    assert minimal_item.isbn is None
    assert minimal_item.publisher is None
    assert minimal_item.publish_place is None
    assert minimal_item.physical_description is None
    assert minimal_item.language is None
    assert minimal_item.subjects == []
    assert minimal_item.keywords == []

    full_item = PublicationItem(
        title="Pengantar Kecerdasan Buatan",
        authors=["Andi Wijaya"],
        edition="2",
        journal_focus="Teknik Informatika",
        isbn="978-602-1234-56-7",
        publisher="UIM Press",
        year=2025,
        publish_place="Pamekasan",
        physical_description="hlm. 1-180",
        subjects=["Kecerdasan Buatan", "Machine Learning"],
        language="Indonesia",
        abstract="Buku ajar pengantar kecerdasan buatan.",
        doi="10.1234/ai.book",
        source="Crossref",
        url="https://doi.org/10.1234/ai.book",
        document_type="buku",
        affiliations=["Universitas Islam Madura"],
    )
    assert full_item.edition == "2"
    assert full_item.journal_focus == "Teknik Informatika"
    assert full_item.isbn == "978-602-1234-56-7"
    assert full_item.publisher == "UIM Press"
    assert full_item.publish_place == "Pamekasan"
    assert full_item.physical_description == "hlm. 1-180"
    assert full_item.language == "Indonesia"
    assert full_item.subjects == ["Kecerdasan Buatan", "Machine Learning"]
    assert full_item.keywords == ["Kecerdasan Buatan", "Machine Learning"]


