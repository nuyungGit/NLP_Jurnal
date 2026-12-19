"""
src/extract/doaj.py
===================
Konektor Harvester untuk Directory of Open Access Journals (DOAJ) API.
Mengambil metadata artikel open access dari https://doaj.org/api/search/articles/.
"""

from typing import List, Dict, Any, Optional
import urllib.parse
from src.extract.base import BaseHarvester
from config.settings import settings


class DOAJHarvester(BaseHarvester):
    """
    Konektor pemanen metadata dari DOAJ REST API.
    Mendukung paginasi halaman (page-based pagination) dan filter kata kunci.
    """

    BASE_URL = "https://doaj.org/api/search/articles"

    def __init__(self, rate_limit_rps: float = 3.0, timeout_sec: float = 30.0):
        super().__init__(
            source_name="DOAJ",
            rate_limit_rps=rate_limit_rps,
            timeout_sec=timeout_sec
        )

    def _normalize_doaj_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """
        Memetakan struktur respon mentah DOAJ (bibjson) ke format representasi internal.
        """
        bibjson = item.get("bibjson", {})

        # Ekstraksi Judul
        title = bibjson.get("title", "Untitled Publication").strip()

        # Ekstraksi Pengarang
        raw_authors = bibjson.get("author", [])
        authors_list: List[str] = []
        for author in raw_authors:
            name = author.get("name", "").strip()
            if name:
                authors_list.append(name)

        if not authors_list:
            authors_list = ["Anonim"]

        # Ekstraksi Tahun
        year = bibjson.get("year")
        if not year:
            journal_info = bibjson.get("journal", {})
            year = journal_info.get("year", 2026)
        try:
            year_int = int(year)
        except (ValueError, TypeError):
            year_int = 2026

        # Ekstraksi Abstrak
        abstract = bibjson.get("abstract")
        if abstract:
            abstract = abstract.strip()

        # Ekstraksi DOI
        doi = None
        identifiers = bibjson.get("identifier", [])
        for ident in identifiers:
            if ident.get("type", "").lower() == "doi":
                doi = ident.get("id", "").strip()
                break

        # Ekstraksi URL Tautan Penuh
        url = None
        links = bibjson.get("link", [])
        for link in links:
            if link.get("type") == "fulltext":
                url = link.get("url")
                break
        if not url:
            url = f"https://doi.org/{doi}" if doi else f"https://doaj.org/article/{item.get('id', '')}"

        # Kata Kunci
        keywords = bibjson.get("keywords", [])

        return {
            "title": title,
            "authors": authors_list,
            "year": year_int,
            "abstract": abstract,
            "doi": doi,
            "source": "DOAJ",
            "url": url,
            "document_type": "jurnal",
            "keywords": keywords,
            "_raw_metadata": item
        }

    async def harvest(
        self,
        query: str = "Universitas Islam Madura",
        max_records: int = 30,
        year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Menarik artikel open access dari DOAJ API.
        """
        results: List[Dict[str, Any]] = []
        page = 1
        page_size = min(30, max_records)

        encoded_query = urllib.parse.quote(query)
        search_url = f"{self.BASE_URL}/{encoded_query}"

        # DOAJ WAF menyukai format academic client agent
        headers = {
            "User-Agent": "UIM-Research-Harvester/1.0 (https://uim.ac.id; mailto:perpus@uim.ac.id)",
            "Accept": "application/json"
        }

        while len(results) < max_records:
            params = {
                "page": page,
                "pageSize": page_size
            }

            try:
                data = await self.fetch_page(search_url, params=params, extra_headers=headers)
            except Exception as exc:
                print(f"[DOAJ] Warning: gagal mengambil halaman {page}: {exc}")
                break

            items = data.get("results", [])
            if not items:
                break

            for item in items:
                normalized = self._normalize_doaj_item(item)
                if year and normalized["year"] != year:
                    continue

                results.append(normalized)
                if len(results) >= max_records:
                    break

            total = data.get("total", 0)
            if len(results) >= total or len(items) < page_size:
                break

            page += 1

        # Simpan ke storage staging: storage/raw/<tanggal>_doaj.jsonl
        if results:
            self.save_raw_cache(results)

        return results


if __name__ == "__main__":
    import asyncio

    async def test_run():
        harvester = DOAJHarvester()
        print("Menghubungi DOAJ API...")
        data = await harvester.harvest(query="Madura", max_records=5)
        print(f"Total data diambil: {len(data)}")
        if data:
            print("\nContoh Artikel Pertama:")
            print(f"- Judul    : {data[0]['title']}")
            print(f"- Penulis  : {', '.join(data[0]['authors'])}")
            print(f"- Tahun    : {data[0]['year']}")
            print(f"- DOI      : {data[0]['doi']}")
            print(f"- URL      : {data[0]['url']}")
        await harvester.close()

    asyncio.run(test_run())
