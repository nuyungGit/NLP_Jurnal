"""
test_crossref.py
================
Skrip eksekusi cepat untuk menguji penarikan data dari Crossref REST API
dengan kueri 'Universitas Islam Madura' dan mencetak hasilnya ke terminal.
"""

import asyncio
from src.extract.crossref import CrossrefHarvester


async def run_test():
    print("=" * 60)
    print("MEMULAI PENGUJIAN CRAWLING CROSSREF API (POLITE POOL)")
    print("=" * 60)

    harvester = CrossrefHarvester(rate_limit_rps=5.0)

    try:
        query_target = "Universitas Islam Madura"
        max_items = 30
        print(f"Target Kueri : '{query_target}'")
        print(f"Batas Maksimal: {max_items} item\n")

        publications = await harvester.harvest(query=query_target, max_records=max_items)

        print(f"Berhasil menarik {len(publications)} artikel dari Crossref!\n")

        if publications:
            sample = publications[0]
            print("CONTOH HASIL PENARIKAN (ARTIKEL KE-1):")
            print(f"- Judul    : {sample.get('title')}")
            print(f"- Penulis  : {', '.join(sample.get('authors', []))}")
            print(f"- Tahun    : {sample.get('year')}")
            print(f"- DOI      : {sample.get('doi')}")
            print(f"- Dokumen  : {sample.get('document_type')}")
            print(f"- URL      : {sample.get('url')}")
            if sample.get('abstract'):
                print(f"- Abstrak  : {sample.get('abstract')[:150]}...")
            print("=" * 60)
        else:
            print("Tidak ada publikasi ditemukan untuk kueri tersebut.")

    finally:
        await harvester.close()


if __name__ == "__main__":
    asyncio.run(run_test())

