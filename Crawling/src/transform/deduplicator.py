"""
src/transform/deduplicator.py
=============================
Modul Deduplikasi Cerdas (Smart Deduplication).
Mencegah masuknya data publikasi duplikat ke portal utama menggunakan strategi bertingkat:
- Tingkat 1: deduplicate_by_doi(records) -> Pencocokan eksak DOI via Hash Set.
- Tingkat 2: deduplicate_by_title_fuzzy(records) -> Fuzzy Matching via thefuzz (Levenshtein >= 88%).
"""

from typing import List, Dict, Any, Set, Tuple, Union
import re
from thefuzz import fuzz

from src.load.schema import PublicationItem
from config.settings import settings


class SemanticDeduplicator:
    """
    Penyaring duplikasi bibliografi berbasis DOI eksak dan Fuzzy String Matching.
    Mendukung input berupa list of dictionary atau list of PublicationItem.
    """

    def __init__(self, fuzzy_threshold: int = 88):
        self.fuzzy_threshold = fuzzy_threshold
        self.seen_dois: Set[str] = set()

    @staticmethod
    def _extract_field(record: Union[Dict[str, Any], PublicationItem], field_name: str) -> Any:
        """Helper untuk mengambil field baik dari Dict maupun PublicationItem."""
        if isinstance(record, dict):
            return record.get(field_name)
        return getattr(record, field_name, None)

    @staticmethod
    def _normalize_title_text(title: str) -> str:
        """Menormalisasi judul untuk perbandingan: lowercase dan hilangkan tanda baca."""
        if not title:
            return ""
        cleaned = re.sub(r"[^\w\s]", "", str(title).lower())
        return " ".join(cleaned.split())

    def deduplicate_by_doi(
        self,
        records: List[Union[Dict[str, Any], PublicationItem]]
    ) -> List[Union[Dict[str, Any], PublicationItem]]:
        """
        Deduplikasi Tingkat 1:
        Menyeleksi list of metadata dan membuang data yang memiliki DOI sama persis.
        Menggunakan Hash Set untuk efisiensi waktu O(1) per lookup.
        """
        unique_records: List[Union[Dict[str, Any], PublicationItem]] = []
        local_seen_dois: Set[str] = set()

        for rec in records:
            doi = self._extract_field(rec, "doi")
            if doi:
                # Normalisasi DOI: strip prefix URL dan lowercase
                clean_doi = (
                    str(doi)
                    .strip()
                    .lower()
                    .replace("https://doi.org/", "")
                    .replace("http://doi.org/", "")
                    .replace("doi.org/", "")
                    .strip(" /")
                )
                if clean_doi in local_seen_dois:
                    # Lewati karena DOI sudah pernah dicatat
                    continue
                local_seen_dois.add(clean_doi)
                self.seen_dois.add(clean_doi)

            unique_records.append(rec)

        return unique_records

    def deduplicate_by_title_fuzzy(
        self,
        records: List[Union[Dict[str, Any], PublicationItem]]
    ) -> List[Union[Dict[str, Any], PublicationItem]]:
        """
        Deduplikasi Tingkat 2 (Fuzzy Logic):
        Menggunakan library 'thefuzz' (algoritma Levenshtein distance).
        Jika ada dua data dengan skor kemiripan judul (token_sort_ratio) >= 88%,
        eliminasi salah satunya.
        """
        unique_records: List[Union[Dict[str, Any], PublicationItem]] = []
        registered_titles: List[Tuple[str, int, Union[Dict[str, Any], PublicationItem]]] = []

        for rec in records:
            title = self._extract_field(rec, "title")
            year = self._extract_field(rec, "year") or 0

            norm_title = self._normalize_title_text(str(title))
            is_dup = False

            for existing_title, existing_year, existing_rec in registered_titles:
                # Hitung kemiripan judul dengan Token Sort Ratio
                similarity = fuzz.token_sort_ratio(norm_title, existing_title)

                # Jika skor kemiripan judul >= threshold (88%), eliminasi sebagai duplikat
                # tanpa memperhitungkan perbedaan tahun terbit maupun DOI (misal edisi berulang / repositori ganda)
                if similarity >= self.fuzzy_threshold:
                    is_dup = True
                    break

            if not is_dup:
                registered_titles.append((norm_title, int(year), rec))
                unique_records.append(rec)

        return unique_records

    def deduplicate(
        self,
        records: List[Union[Dict[str, Any], PublicationItem]]
    ) -> List[Union[Dict[str, Any], PublicationItem]]:
        """
        Menjalankan alur deduplikasi bertingkat secara berurutan:
        1. Deduplikasi Eksak DOI
        2. Deduplikasi Fuzzy Title Matching
        """
        doi_cleaned = self.deduplicate_by_doi(records)
        final_cleaned = self.deduplicate_by_title_fuzzy(doi_cleaned)
        return final_cleaned


if __name__ == "__main__":
    deduplicator = SemanticDeduplicator(fuzzy_threshold=88)

    # 3 Data Dummy Sesuai Spesifikasi:
    # Data 1 dan Data 2 memiliki judul mirip (typo/variasi kapitalisasi & titik)
    dummy_records = [
        {
            "id": 1,
            "title": "Implementasi AI",
            "authors": ["Andi Wijaya"],
            "year": 2026,
            "doi": "10.1234/ai.001",
            "source": "Crossref"
        },
        {
            "id": 2,
            "title": "implementasi ai.",  # Variasi huruf kecil dan tanda titik
            "authors": ["Andi W."],
            "year": 2026,
            "doi": None,
            "source": "DOAJ"
        },
        {
            "id": 3,
            "title": "Analisis Data Mining",  # Data unik berbeda
            "authors": ["Budi Susilo"],
            "year": 2026,
            "doi": "10.1234/dm.002",
            "source": "OpenAlex"
        }
    ]

    print("=" * 65)
    print("PENGUJIAN DEDUPLIKASI CERDAS (DOI & FUZZY LOGIC)")
    print("=" * 65)
    print(f"Total Data Awal Sebelum Deduplikasi: {len(dummy_records)} rekod\n")
    for r in dummy_records:
        print(f" [ID {r['id']}] Judul: '{r['title']:25}' | DOI: {r['doi']} | Sumber: {r['source']}")

    # 1. Jalankan Deduplikasi Tingkat 1 (DOI)
    after_doi = deduplicator.deduplicate_by_doi(dummy_records)

    # 2. Jalankan Deduplikasi Tingkat 2 (Fuzzy Judul >= 88%)
    final_results = deduplicator.deduplicate_by_title_fuzzy(after_doi)

    print("\n" + "=" * 65)
    print(f"HASIL AKHIR SETELAH DEDUPLIKASI FUZZY: {len(final_results)} rekod unik")
    print("=" * 65)
    for r in final_results:
        print(f" -> Lolos: [ID {r['id']}] '{r['title']}' ({r['source']})")

    # Verifikasi pengujian
    assert len(final_results) == 2, f"Gagal: Diharapkan 2 data unik, diperoleh {len(final_results)}"
    titles_retained = [r["title"] for r in final_results]
    assert "Implementasi AI" in titles_retained
    assert "Analisis Data Mining" in titles_retained
    print("\nSTATUS: PENGUJIAN BERHASIL (Duplikat 'implementasi ai.' Berhasil Dieliminasi)!\n")
