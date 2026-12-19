"""
src/load/schema.py
==================
Definisi skema validasi Pydantic v2 untuk kontrak data publikasi ilmiah.
Model ini memastikan seluruh data hasil transformasi mematuhi kontrak API
sebelum dikirim ke endpoint Laravel Web Utama UIM (POST /api/crawling/import).
"""

from typing import List, Optional, Literal
from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict
import re


class PublicationItem(BaseModel):
    """
    Model representasi entitas tunggal metadata publikasi ilmiah.
    Mematuhi Kontrak API Web Utama Laravel UIM.
    """
    model_config = ConfigDict(
        str_strip_whitespace=True,
        populate_by_name=True,
        extra="ignore"
    )

    title: str = Field(
        ...,
        min_length=1,
        description="Judul lengkap publikasi ilmiah"
    )
    authors: List[str] = Field(
        ...,
        min_length=1,
        description="Daftar nama lengkap pengarang/penulis murni (tanpa gelar akademik)"
    )
    edition: Optional[str] = Field(
        default=None,
        description="Edisi publikasi/buku jika tersedia (misal: dari edition-number Crossref)"
    )
    journal_focus: Optional[str] = Field(
        default=None,
        description="Fokus bidang ilmu utama dalam Bahasa Indonesia (misal: 'Teknik Informatika', 'Agama', 'Ekonomi dan Bisnis')"
    )
    isbn: Optional[str] = Field(
        default=None,
        description="Nomor ISBN publikasi/buku jika tersedia"
    )
    publisher: Optional[str] = Field(
        default=None,
        description="Nama penerbit atau organisasi induk publikasi"
    )
    year: Optional[int] = Field(
        default=None,
        description="Tahun penerbitan publikasi (contoh: 2026)"
    )
    publish_place: Optional[str] = Field(
        default=None,
        description="Kota/tempat terbit penerbit (misal: dari publisher-location Crossref)"
    )
    physical_description: Optional[str] = Field(
        default=None,
        description="Deskripsi fisik halaman publikasi (format: 'hlm. {first}-{last}') atau None"
    )
    subjects: List[str] = Field(
        default_factory=list,
        description="Daftar subjek/topik/kata kunci terstandarisasi untuk katalogisasi perpustakaan"
    )
    language: Optional[str] = Field(
        default=None,
        description="Bahasa publikasi yang dinormalisasi ke Bahasa Indonesia (misal: 'Indonesia', 'Inggris', 'Arab')"
    )
    abstract: Optional[str] = Field(
        default=None,
        description="Abstrak artikel. Dapat berupa teks atau None jika tidak tersedia."
    )
    doi: Optional[str] = Field(
        default=None,
        description="Digital Object Identifier (contoh: 10.1234/ai.2026.001)"
    )
    source: str = Field(
        ...,
        min_length=1,
        description="Pangkalan data sumber pengambilan metadata (misal: Crossref, DOAJ, OpenAlex)"
    )
    url: str = Field(
        ...,
        min_length=1,
        description="Tautan resolusi artikel atau URL publikasi"
    )
    document_type: str = Field(
        default="jurnal",
        description="Jenis publikasi terstandarisasi (misal: 'jurnal', 'prosiding', 'buku')"
    )
    affiliations: List[str] = Field(
        default_factory=list,
        description="Daftar nama institusi atau afiliasi akademik pengarang"
    )
    keywords: List[str] = Field(
        default_factory=list,
        description="Daftar kata kunci publikasi. Disinkronkan dengan subjects"
    )
    status: Literal["pending"] = Field(
        default="pending",
        description="Status verifikasi publikasi. Wajib berstatus 'pending' untuk verifikasi pustakawan"
    )

    @field_validator("title")
    @classmethod
    def validate_title_not_empty(cls, v: str) -> str:
        cleaned = re.sub(r"\s+", " ", v).strip()
        if not cleaned:
            raise ValueError("Title tidak boleh kosong.")
        return cleaned

    @field_validator("authors")
    @classmethod
    def validate_authors_not_empty(cls, v: List[str]) -> List[str]:
        cleaned = [re.sub(r"\s+", " ", a).strip() for a in v if a and a.strip()]
        if not cleaned:
            raise ValueError("Daftar authors minimal harus memiliki satu nama pengarang.")
        return cleaned

    @model_validator(mode="after")
    def sync_subjects_and_keywords(self) -> "PublicationItem":
        if self.subjects and not self.keywords:
            self.keywords = list(self.subjects)
        elif self.keywords and not self.subjects:
            self.subjects = list(self.keywords)
        elif self.subjects and self.keywords:
            merged: List[str] = []
            seen = set()
            for val in list(self.subjects) + list(self.keywords):
                v_clean = re.sub(r"\s+", " ", str(val)).strip()
                if v_clean and v_clean.lower() not in seen:
                    merged.append(v_clean)
                    seen.add(v_clean.lower())
            self.subjects = merged
            self.keywords = list(merged)
        return self


class BatchImportPayload(BaseModel):
    """
    Model pembungkus muatan massal (Batch Payload).
    Digunakan oleh dispatcher untuk mengirim 50-100 data sekaligus ke Laravel.
    """
    items: List[PublicationItem] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Daftar item metadata publikasi (minimal 1, maksimal 100 entri per batch)"
    )
