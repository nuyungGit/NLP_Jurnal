"""
src/pipeline.py
===============
Master Pipeline Orchestrator (Orkestrator Utama ETL & NLP Publikasi UIM).
Menghubungkan seluruh siklus hidup data:
[Fase 1: Extract] -> [Fase 2: Transform (NLP & Dedup)] -> [Fase 3: Load (Laravel Dispatcher)]
"""

from typing import List, Dict, Any, Optional
import asyncio
from datetime import datetime, timezone

from src.extract.crossref import CrossrefHarvester
from src.extract.openalex import OpenAlexHarvester
from src.extract.doaj import DOAJHarvester
from src.transform.normalizer import MetadataNormalizer
from src.transform.deduplicator import SemanticDeduplicator
from src.load.dispatcher import BatchDispatcher
from src.load.schema import PublicationItem
from config.settings import settings


class ETLPublicationPipeline:
    """
    Orkestrator Utama untuk pipeline Extract-Transform-Load Metadata Publikasi Ilmiah.
    """

    def __init__(self):
        self.normalizer = MetadataNormalizer()
        self.deduplicator = SemanticDeduplicator()
        self.dispatcher = BatchDispatcher()

    async def run_extraction(
        self,
        query: str,
        limit_per_source: int = 30,
        year: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Fase 1: EXTRACT
        Menjalankan penarikan data secara asinkron dari berbagai sumber data global.
        """
        print(f"\n[1/3 EXTRACT] Menarik metadata untuk kueri: '{query}'...")
        crossref = CrossrefHarvester()
        openalex = OpenAlexHarvester()
        doaj = DOAJHarvester()

        try:
            # Jalankan penarikan secara konkuren (asinkron bersamaan)
            tasks = [
                crossref.harvest(query=query, max_records=limit_per_source, year=year),
                openalex.harvest(query=query, max_records=limit_per_source, year=year),
                doaj.harvest(query=query, max_records=limit_per_source, year=year)
            ]
            results_nested = await asyncio.gather(*tasks, return_exceptions=True)

            all_raw_records: List[Dict[str, Any]] = []
            for src_name, res in zip(["Crossref", "OpenAlex", "DOAJ"], results_nested):
                if isinstance(res, list):
                    print(f" -> [{src_name}] Berhasil menarik {len(res)} rekod mentah.")
                    all_raw_records.extend(res)
                else:
                    print(f" -> [{src_name}] Gagal/Exception: {res}")

            print(f"[EXTRACT SELESAI] Total metadata mentah terhimpun: {len(all_raw_records)} rekod.")
            return all_raw_records

        finally:
            await crossref.close()
            await openalex.close()
            await doaj.close()

    def run_transformation(
        self,
        raw_records: List[Dict[str, Any]]
    ) -> List[PublicationItem]:
        """
        Fase 2: TRANSFORM (Pembersihan, NLP NER Pengarang, Pengayaan, & Deduplikasi)
        """
        print(f"\n[2/3 TRANSFORM] Memulai transformasi cerdas berbasis NLP...")
        valid_items: List[PublicationItem] = []

        # 1. Normalisasi teks, pemisahan gelar pengarang, standarisasi dokumen
        for raw in raw_records:
            item = self.normalizer.transform(raw)
            if item:
                valid_items.append(item)

        print(f" -> Lolos pembersihan & validasi skema: {len(valid_items)} / {len(raw_records)} rekod.")

        # 2. Deduplikasi Cerdas Multi-Tier (Exact DOI + Fuzzy Title)
        unique_items = self.deduplicator.deduplicate(valid_items)
        duplicates_removed = len(valid_items) - len(unique_items)
        print(f" -> Deduplikasi Cerdas: {duplicates_removed} duplikat dieliminasi.")
        print(f"[TRANSFORM SELESAI] Total metadata unik & berkualitas: {len(unique_items)} rekod.")

        return unique_items

    def run_loading(
        self,
        items: List[PublicationItem]
    ) -> Dict[str, Any]:
        """
        Fase 3: LOAD (Pengiriman Batch ke Endpoint Laravel Web UIM)
        """
        print(f"\n[3/3 LOAD] Mengirimkan {len(items)} metadata ke Web Utama Laravel...")
        print(f" -> Target Endpoint: {self.dispatcher.endpoint_url}")
        print(f" -> Ukuran Batch   : {self.dispatcher.batch_size} item/batch")

        dispatch_result = self.dispatcher.dispatch(items)
        success_count = dispatch_result.get("successful_records", dispatch_result.get("successful_items", 0))
        fail_count = dispatch_result.get("failed_records", dispatch_result.get("failed_items", 0))
        print(f"[LOAD SELESAI] Sukses: {success_count}, Gagal: {fail_count}.")
        return dispatch_result

    async def execute(
        self,
        query: Optional[str] = None,
        limit_per_source: int = 20,
        year: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Menjalankan siklus lengkap ETL dari hulu ke hilir.
        """
        start_time = datetime.now(timezone.utc)
        search_query = query or settings.harvester_default_query

        print("=" * 65)
        print(f"MEMULAI SIKLUS PIPELINE ETL PUBLIKASI ILMIAH UIM ({start_time.strftime('%Y-%m-%d %H:%M:%S UTC')})")
        print("=" * 65)

        # 1. Extract
        raw_data = await self.run_extraction(query=search_query, limit_per_source=limit_per_source, year=year)

        # 2. Transform
        clean_data = self.run_transformation(raw_data)

        # 3. Load
        load_summary = self.run_loading(clean_data)

        end_time = datetime.now(timezone.utc)
        duration_sec = (end_time - start_time).total_seconds()

        summary = {
            "query": search_query,
            "started_at": start_time.isoformat(),
            "completed_at": end_time.isoformat(),
            "duration_seconds": round(duration_sec, 2),
            "raw_harvested_count": len(raw_data),
            "clean_items_count": len(clean_data),
            "dispatched_summary": load_summary
        }

        print("=" * 65)
        print(f"PIPELINE SELESAI DALAM {summary['duration_seconds']} DETIK")
        print("=" * 65)

        return summary


if __name__ == "__main__":
    async def main():
        pipeline = ETLPublicationPipeline()
        report = await pipeline.execute(query="Universitas Islam Madura", limit_per_source=10)
        print("\nLaporan Eksekusi Akhir:")
        import json
        print(json.dumps(report, indent=2))

    asyncio.run(main())

