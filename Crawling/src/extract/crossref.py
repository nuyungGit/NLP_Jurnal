"""
src/extract/crossref.py
=======================
Konektor Harvester untuk Crossref REST API (https://api.crossref.org/works).
Menggunakan Crossref Polite Pool (User-Agent resmi dengan mailto:perpus@uim.ac.id).
"""

import asyncio
from typing import List, Dict, Any, Optional
import re
import html
from src.extract.base import BaseHarvester
from src.transform.cleaner import clean_abstract_text, is_strict_uim_record
from src.transform.ner_author import deduplicate_name_tokens
from src.transform.normalizer import (
    normalize_journal_focus,
    normalize_language,
    normalize_physical_description,
)


class CrossrefHarvester(BaseHarvester):
    """
    Konektor pemanen metadata dari Crossref REST API.
    Mendukung filter query afiliasi universitas, filter tahun publikasi,
    serta cursor pagination untuk penarikan massal.
    """

    BASE_URL = "https://api.crossref.org/works"

    def __init__(self, rate_limit_rps: float = 5.0, timeout_sec: float = 30.0):
        super().__init__(
            source_name="Crossref",
            rate_limit_rps=rate_limit_rps,
            timeout_sec=timeout_sec
        )

    def _is_relevant_affiliation(self, item: Dict[str, Any], query: str = "Universitas Islam Madura") -> bool:
        """
        Verifikasi dinamis bahwa rekod benar-benar memuat afiliasi target
        sesuai parameter query pengguna (case-insensitive).
        Memeriksa afiliasi pengarang, institusi, publisher, judul, abstrak, dan URL.
        """
        if not query or not query.strip():
            return True

        q_lower = query.lower().strip()
        if "universitas islam madura" in q_lower or q_lower == "uim":
            target_phrases = [
                "universitas islam madura",
                "islamic university of madura",
                "madura islamic university",
                "uim.ac.id"
            ]
        else:
            target_phrases = [q_lower]

        text_parts = []
        # 1. Periksa afiliasi pengarang
        for author in item.get("author", []):
            for aff in author.get("affiliation", []):
                text_parts.append(aff.get("name", ""))

        # 2. Periksa institusi atau publisher
        for inst in item.get("institution", []):
            text_parts.append(inst.get("name", ""))
        if item.get("publisher"):
            text_parts.append(item.get("publisher"))

        # 3. Periksa judul, abstrak, dan URL
        titles = item.get("title", [])
        if titles:
            text_parts.extend(titles)
        if item.get("abstract"):
            text_parts.append(item.get("abstract"))
        if item.get("URL"):
            text_parts.append(item.get("URL"))

        full_text = " ".join(text_parts).lower()
        return any(p in full_text for p in target_phrases)

    def _normalize_crossref_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """
        Memetakan struktur respon mentah Crossref ke format kanonikal internal awal.
        """
        # Ekstraksi Judul
        titles = item.get("title", [])
        title = titles[0].strip() if titles and titles[0] else "Untitled Publication"
        title = html.unescape(title)
        # Bersihkan tag HTML dari judul
        title = re.sub(r"<[^>]+>", "", title).strip()

        # Ekstraksi Penulis
        authors_raw = item.get("author", [])
        authors_list: List[str] = []
        for author in authors_raw:
            given = author.get("given", "").strip()
            family = author.get("family", "").strip()
            name = author.get("name", "").strip()

            if name:
                full_name = name
            elif given and family:
                full_name = f"{given} {family}"
            elif family:
                full_name = family
            else:
                full_name = given

            if full_name:
                clean_n = deduplicate_name_tokens(full_name)
                if clean_n and clean_n != "Anonim":
                    authors_list.append(clean_n)

        if not authors_list:
            authors_list = ["Anonim"]

        # Ekstraksi Tahun
        year = None
        for date_key in ("published-online", "published-print", "issued", "created"):
            date_parts = item.get(date_key, {}).get("date-parts", [])
            if date_parts and date_parts[0] and date_parts[0][0]:
                try:
                    year = int(date_parts[0][0])
                    break
                except (ValueError, TypeError):
                    continue
        if year is None:
            year = 2026

        # Ekstraksi Abstrak (bersihkan mojibake, Word CSS, literal \n\t, awalan 'Abstract/ABSTRAK')
        abstract_raw = item.get("abstract", "")
        clean_abstract = clean_abstract_text(abstract_raw) if abstract_raw else None

        # Ekstraksi DOI & URL
        doi = item.get("DOI", None)
        url = item.get("URL", f"https://doi.org/{doi}" if doi else "https://crossref.org")

        # Tipe Dokumen
        raw_type = item.get("type", "journal-article")

        # Kata Kunci (Subject)
        raw_subjects = item.get("subject", [])
        keywords = [str(s).strip() for s in raw_subjects if s and str(s).strip()] if isinstance(raw_subjects, list) else []

        # Atribut Katalogisasi Tambahan (Safe & Optional)
        edition_raw = item.get("edition-number")
        edition = str(edition_raw).strip() if edition_raw is not None and str(edition_raw).strip() else None

        isbn_raw = item.get("ISBN")
        isbn = None
        if isinstance(isbn_raw, list) and isbn_raw:
            first_isbn = str(isbn_raw[0]).strip()
            isbn = first_isbn if first_isbn else None
        elif isinstance(isbn_raw, str) and isbn_raw.strip():
            isbn = isbn_raw.strip()

        publisher_raw = item.get("publisher")
        publisher = str(publisher_raw).strip() if publisher_raw and str(publisher_raw).strip() else None

        pub_place_raw = item.get("publisher-location")
        publish_place = str(pub_place_raw).strip() if pub_place_raw and str(pub_place_raw).strip() else None

        first_page = None
        last_page = None
        page_raw = item.get("page")
        if page_raw and isinstance(page_raw, str):
            page_clean = page_raw.strip()
            page_parts = re.split(r"[-–—]", page_clean, maxsplit=1)
            if len(page_parts) == 2 and page_parts[0].strip() and page_parts[1].strip():
                first_page = page_parts[0].strip()
                last_page = page_parts[1].strip()
            elif page_clean:
                first_page = page_clean
                last_page = page_clean
        physical_description = normalize_physical_description(first_page, last_page)

        language = normalize_language(item.get("language"))
        journal_focus = normalize_journal_focus(keywords)

        # Ekstraksi Afiliasi Pengarang & Institusi
        affiliations_list: List[str] = []
        for author in authors_raw:
            for aff in author.get("affiliation", []):
                aff_name = aff.get("name", "").strip()
                if aff_name and aff_name not in affiliations_list:
                    affiliations_list.append(aff_name)
        for inst in item.get("institution", []):
            inst_name = inst.get("name", "").strip()
            if inst_name and inst_name not in affiliations_list:
                affiliations_list.append(inst_name)
        if publisher and publisher not in affiliations_list:
            affiliations_list.append(publisher)

        return {
            "title": title,
            "authors": authors_list,
            "edition": edition,
            "journal_focus": journal_focus,
            "isbn": isbn,
            "publisher": publisher,
            "year": year,
            "publish_place": publish_place,
            "physical_description": physical_description,
            "first_page": first_page,
            "last_page": last_page,
            "subjects": list(keywords),
            "language": language,
            "abstract": clean_abstract,
            "doi": doi,
            "source": "Crossref",
            "url": url,
            "document_type": raw_type,
            "keywords": keywords,
            "affiliations": affiliations_list,
            "_focus_candidates": list(keywords),
            "_raw_metadata": item
        }

    async def harvest(
        self,
        query: str = "Universitas Islam Madura",
        max_records: int = 30,
        year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Menarik publikasi dari Crossref Polite Pool berdasarkan kueri afiliasi ketat.
        Menggunakan offset pagination agar relevansi Crossref tetap aktif.
        """
        results: List[Dict[str, Any]] = []
        offset = 0
        rows_per_page = min(50, max(max_records, 20))

        # Header Crossref Polite Pool resmi
        polite_headers = {
            "User-Agent": "CrawlingBot-UIM/1.0 (mailto:perpus@uim.ac.id)",
            "Accept": "application/json"
        }

        # Batasi loop pagination maksimal 10 halaman agar efisien
        page_count = 0
        max_pages = 10

        while len(results) < max_records and page_count < max_pages:
            page_count += 1
            params: Dict[str, Any] = {
                "query.affiliation": query,
                "rows": rows_per_page,
                "offset": offset,
                "sort": "relevance"
            }

            if year:
                params["filter"] = f"from-pub-date:{year}-01-01,until-pub-date:{year}-12-31"

            data = await self.fetch_page(self.BASE_URL, params=params, extra_headers=polite_headers)

            message = data.get("message", {})
            items = message.get("items", [])
            total_results = message.get("total-results", 0)

            if not items:
                break

            for item in items:
                # Verifikasi ketat afiliasi UIM
                if self._is_relevant_affiliation(item, query):
                    normalized = self._normalize_crossref_item(item)
                    results.append(normalized)
                    if len(results) >= max_records:
                        break

            offset += rows_per_page
            if offset >= total_results:
                break

        # Simpan rekod mentah ke folder storage/raw/ sebagai data staging
        if results:
            self.save_raw_cache(results)

        return results


if __name__ == "__main__":
    async def main():
        harvester = CrossrefHarvester(rate_limit_rps=5.0)
        print("Menghubungi Crossref API Polite Pool...")
        data = await harvester.harvest(query="Universitas Islam Madura", max_records=5)
        print(f"Total data diambil: {len(data)}")
        if data:
            print("\nContoh Artikel Pertama:")
            print(f"- Judul  : {data[0]['title']}")
            print(f"- Penulis: {', '.join(data[0]['authors'])}")
            print(f"- Tahun  : {data[0]['year']}")
            print(f"- DOI    : {data[0]['doi']}")
            print(f"- URL    : {data[0]['url']}")
        await harvester.close()

    asyncio.run(main())
