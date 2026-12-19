"""
src/extract/openalex.py
======================
Konektor Harvester untuk OpenAlex REST API (https://api.openalex.org/works).
Menggunakan cursor pagination untuk efisiensi penarikan massal tanpa batasan offset.
"""

from typing import List, Dict, Any, Optional
from src.extract.base import BaseHarvester
from config.settings import settings
from src.transform.cleaner import clean_abstract_text, is_relevant_institution_record, is_strict_uim_record
from src.transform.ner_author import deduplicate_name_tokens
from src.transform.normalizer import (
    normalize_journal_focus,
    normalize_language,
    normalize_physical_description,
)


class OpenAlexHarvester(BaseHarvester):
    """
    Konektor pemanen metadata publikasi ilmiah dari OpenAlex REST API.
    Mendukung cursor-based pagination dan rekonstruksi abstrak dari inverted index.
    """

    BASE_URL = "https://api.openalex.org/works"

    def __init__(self, rate_limit_rps: float = 5.0, timeout_sec: float = 30.0):
        super().__init__(
            source_name="OpenAlex",
            rate_limit_rps=rate_limit_rps,
            timeout_sec=timeout_sec
        )

    def _reconstruct_abstract(self, inverted_index: Optional[Dict[str, List[int]]]) -> Optional[str]:
        """
        OpenAlex menyimpan abstrak dalam bentuk 'inverted index' untuk efisiensi penyimpanan:
        {'Penerapan': [0], 'Artificial': [1], 'Intelligence': [2], ...}
        Fungsi ini merekonstruksi kembali kata-kata tersebut menjadi paragraf teks utuh.
        """
        if not inverted_index or not isinstance(inverted_index, dict):
            return None

        # Bangun daftar pasangan (posisi, kata)
        word_positions: List[tuple[int, str]] = []
        for word, positions in inverted_index.items():
            for pos in positions:
                word_positions.append((pos, word))

        if not word_positions:
            return None

        # Urutkan berdasarkan indeks posisi kata
        word_positions.sort(key=lambda x: x[0])
        abstract_text = " ".join(word for _, word in word_positions)
        return abstract_text.strip()

    def _normalize_openalex_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """
        Memetakan struktur respon mentah OpenAlex ke format representasi internal.
        """
        import re
        import html

        # Ekstraksi Judul
        title = item.get("display_name") or item.get("title") or "Untitled Publication"
        title = html.unescape(title)
        title = re.sub(r"<[^>]+>", "", title).strip()

        # Ekstraksi Penulis dari Authorships
        authorships = item.get("authorships", [])
        authors_list: List[str] = []
        for auth_entry in authorships:
            author_obj = auth_entry.get("author", {})
            name = author_obj.get("display_name", "").strip()
            if name:
                clean_name = deduplicate_name_tokens(name)
                if clean_name and clean_name != "Anonim":
                    authors_list.append(clean_name)

        if not authors_list:
            authors_list = ["Anonim"]

        # Ekstraksi Tahun
        year = item.get("publication_year") or 2026

        # Rekonstruksi Abstrak dan pembersihan menyeluruh (mojibake, Word CSS, literal \n\t, awalan Abstract)
        abstract_inverted = item.get("abstract_inverted_index")
        abstract_raw = self._reconstruct_abstract(abstract_inverted)
        abstract = clean_abstract_text(abstract_raw) if abstract_raw else None

        # Ekstraksi DOI & URL
        doi_raw = item.get("doi")
        clean_doi = None
        if doi_raw:
            clean_doi = doi_raw.replace("https://doi.org/", "").replace("http://doi.org/", "").strip()

        primary_location = item.get("primary_location") or {}
        url = primary_location.get("landing_page_url") or doi_raw or f"https://openalex.org/{item.get('id', '')}"

        # Tipe Dokumen
        raw_type = item.get("type", "journal-article")

        # Kata Kunci (Concepts / Keywords)
        keywords_list: List[str] = []
        concepts = item.get("concepts", [])
        for concept in concepts[:5]:  # Ambil maksimal 5 konsep teratas
            concept_name = concept.get("display_name")
            if concept_name:
                keywords_list.append(concept_name)

        # Atribut Katalogisasi Tambahan (Safe & Optional)
        source_obj = primary_location.get("source") or {}
        pub_raw = source_obj.get("host_organization_name")
        publisher = str(pub_raw).strip() if pub_raw and str(pub_raw).strip() else None

        biblio = item.get("biblio") or {}
        first_page = biblio.get("first_page")
        last_page = biblio.get("last_page")
        physical_description = normalize_physical_description(first_page, last_page)

        language = normalize_language(item.get("language"))

        focus_candidates: List[str] = []
        primary_topic = item.get("primary_topic") or {}
        if isinstance(primary_topic, dict) and primary_topic:
            for sub_key in ("display_name",):
                if primary_topic.get(sub_key):
                    focus_candidates.append(str(primary_topic[sub_key]))
            for nested_key in ("subfield", "field", "domain"):
                nested_obj = primary_topic.get(nested_key) or {}
                if isinstance(nested_obj, dict) and nested_obj.get("display_name"):
                    focus_candidates.append(str(nested_obj["display_name"]))
        focus_candidates.extend(keywords_list)
        journal_focus = normalize_journal_focus(focus_candidates)

        # Ekstraksi Afiliasi Pengarang
        affiliations_list: List[str] = []
        for auth_entry in authorships:
            for inst in auth_entry.get("institutions", []):
                inst_name = inst.get("display_name", "").strip()
                if inst_name and inst_name not in affiliations_list:
                    affiliations_list.append(inst_name)
            for raw_aff in auth_entry.get("raw_affiliation_strings", []):
                clean_aff = str(raw_aff).strip()
                if clean_aff and clean_aff not in affiliations_list:
                    affiliations_list.append(clean_aff)

        return {
            "title": title.strip(),
            "authors": authors_list,
            "edition": None,
            "journal_focus": journal_focus,
            "isbn": None,
            "publisher": publisher,
            "year": int(year),
            "publish_place": None,
            "physical_description": physical_description,
            "first_page": first_page,
            "last_page": last_page,
            "subjects": list(keywords_list),
            "language": language,
            "abstract": abstract,
            "doi": clean_doi,
            "source": "OpenAlex",
            "url": url,
            "document_type": raw_type,
            "keywords": keywords_list,
            "affiliations": affiliations_list,
            "_focus_candidates": focus_candidates,
            "_raw_metadata": item
        }

    async def harvest(
        self,
        query: str = "Universitas Islam Madura",
        max_records: int = 30,
        year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Menarik publikasi dari OpenAlex menggunakan pagination berbasis halaman (page-based).
        Menggunakan filter ID institusi resmi Universitas Islam Madura (I4210103052)
        serta verifikasi ketat frasa UIM.
        """
        results: List[Dict[str, Any]] = []
        page = 1
        per_page = min(50, max(max_records, 10))
        max_pages = 10

        polite_headers = {
            "User-Agent": settings.harvester_user_agent
        }

        # ID Institusi resmi OpenAlex untuk Universitas Islam Madura
        UIM_INSTITUTION_ID = "I4210103052"
        q_lower = query.lower().strip()
        is_default_uim_query = ("universitas islam madura" in q_lower or "uim" == q_lower)

        while len(results) < max_records and page <= max_pages:
            params: Dict[str, Any] = {
                "per_page": per_page,
                "page": page
            }

            filter_parts = []
            if is_default_uim_query:
                filter_parts.append(f"institutions.id:{UIM_INSTITUTION_ID}")
            else:
                params["search"] = query

            if year:
                filter_parts.append(f"publication_year:{year}")

            if filter_parts:
                params["filter"] = ",".join(filter_parts)

            data = await self.fetch_page(self.BASE_URL, params=params, extra_headers=polite_headers)

            meta = data.get("meta", {})
            items = data.get("results", [])
            total_count = meta.get("count", 0)

            if not items:
                break

            for item in items:
                normalized = self._normalize_openalex_item(item)
                if is_relevant_institution_record(normalized, query=query):
                    results.append(normalized)
                    if len(results) >= max_records:
                        break

            if page * per_page >= total_count:
                break
            page += 1

        # Simpan ke storage staging: storage/raw/<tanggal>_openalex.jsonl
        if results:
            self.save_raw_cache(results)

        return results


if __name__ == "__main__":
    import asyncio

    async def test_run():
        harvester = OpenAlexHarvester()
        print("Menghubungi OpenAlex API...")
        data = await harvester.harvest(query="Universitas Islam Madura", max_records=5)
        print(f"Total data diambil: {len(data)}")
        if data:
            print("\nContoh Artikel Pertama:")
            print(f"- Judul    : {data[0]['title']}")
            print(f"- Penulis  : {', '.join(data[0]['authors'])}")
            print(f"- Tahun    : {data[0]['year']}")
            print(f"- DOI      : {data[0]['doi']}")
            print(f"- Abstrak  : {data[0]['abstract'][:120] if data[0]['abstract'] else 'Tidak ada'}...")
        await harvester.close()

    asyncio.run(test_run())

