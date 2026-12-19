"""
pipeline.py
===========
Orkestrator Utama (Master Pipeline Orchestrator) Modul Ekstraksi Metadata Publikasi UIM.
Menghubungkan seluruh alur secara terpadu dengan implementasi Filter Rentang Tahun 2000-2026.
"""

import asyncio
import json
import os
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Set
from datetime import datetime

from src.extract.crossref import CrossrefHarvester
from src.extract.openalex import OpenAlexHarvester
from src.transform.cleaner import DataCleaner, to_title_case_if_caps, is_relevant_institution_record, is_strict_uim_record
from src.transform.ner_author import strip_academic_titles, deduplicate_name_tokens, is_institution_name
from src.transform.normalizer import (
    normalize_document_type,
    normalize_journal_focus,
    normalize_language,
    normalize_physical_description,
)
from src.transform.deduplicator import SemanticDeduplicator
from src.load.schema import PublicationItem
from thefuzz import fuzz


def generate_query_slug(query: str) -> str:
    """
    Mengubah teks query menjadi format slug huruf kecil yang aman untuk nama berkas.
    Karakter spasi dan non-alfanumerik diubah menjadi garis bawah (_).
    Contoh: 'Universitas Trunojoyo Madura' -> 'universitas_trunojoyo_madura'
    """
    if not query:
        return "data"
    slug = re.sub(r'[^a-zA-Z0-9]+', '_', query.strip().lower()).strip('_')
    return slug or "data"


async def _async_run_pipeline(
    query: str = "Universitas Islam Madura",
    tahun_awal: int = 2000,
    tahun_akhir: int = 2026,
    max_records: int = 300
) -> Dict[str, Any]:
    start_time = datetime.now()
    slug = generate_query_slug(query)
    output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_filename = f"metadata_{slug}.json"
    output_file = output_dir / output_filename

    print("=" * 65)
    print(f"[{start_time.strftime('%Y-%m-%d %H:%M:%S')}] MEMULAI PIPELINE ETL PUBLIKASI")
    print(f" -> Kueri: '{query}' (slug: '{slug}') | Rentang Tahun: {tahun_awal} - {tahun_akhir} | Max Rekod: {max_records}")
    print(f" -> Target Berkas Ekspor: {output_file}")
    print("=" * 65)

    # -------------------------------------------------------------
    # LANGKAH 1: PANGGIL OPENALEX & CROSSREF HARVESTER (PRIORITAS UIM)
    # -------------------------------------------------------------
    print("\n[LANGKAH 1] Menghubungi Pangkalan Data Ilmiah (OpenAlex & Crossref Polite Pool)...")
    openalex = OpenAlexHarvester(rate_limit_rps=5.0)
    crossref = CrossrefHarvester(rate_limit_rps=5.0)
    query_target = query

    openalex_records: List[Dict[str, Any]] = []
    crossref_records: List[Dict[str, Any]] = []

    try:
        # Prioritaskan OpenAlex karena akurasi institusi UIM sangat tinggi
        openalex_records = await openalex.harvest(query=query_target, max_records=max_records)
        print(f" -> [OpenAlex] Berhasil menarik {len(openalex_records)} metadata mentah.")
    except Exception as err:
        print(f" -> [OpenAlex Warning] {err}")
    finally:
        await openalex.close()

    try:
        # Tarik Crossref dengan filter ketat afiliasi UIM
        crossref_records = await crossref.harvest(query=query_target, max_records=max_records)
        print(f" -> [Crossref] Berhasil menarik {len(crossref_records)} metadata berafiliasi UIM.")
    except Exception as err:
        print(f" -> [Crossref Warning] {err}")
    finally:
        await crossref.close()

    # Gabungkan dengan prioritas OpenAlex terlebih dahulu
    raw_records = openalex_records + crossref_records

    if not raw_records:
        print("[Pipeline Selesai] Tidak ada data mentah yang ditarik.")
        return {
            "status": "empty",
            "message": "Tidak ada data mentah yang berhasil ditarik.",
            "output_file": str(output_file),
            "filename": output_filename,
            "slug": slug,
            "total_records": 0,
            "raw_records": 0,
            "cleaned_records": 0,
            "duplicates_removed": 0
        }

    # -------------------------------------------------------------
    # LANGKAH 2: MASUKKAN KE CLEANER & FILTER TAHUN TERBIT
    # -------------------------------------------------------------
    print(f"\n[LANGKAH 2] Menjalankan DataCleaner (validasi judul & rentang tahun {tahun_awal}–{tahun_akhir})...")
    cleaned_records: List[Dict[str, Any]] = []

    # Rentang tahun dinamis sesuai parameter
    TAHUN_AWAL = tahun_awal
    TAHUN_AKHIR = tahun_akhir

    for rec in raw_records:
        # 1. Filter Dinamis Institusi / Afiliasi Berdasarkan Input Parameter Query Pengguna
        if not is_relevant_institution_record(rec, query=query_target):
            judul_pendek = str(rec.get('title'))[:50]
            print(f" -> [Filter Afiliasi] Dibuang (Tidak relevan dengan '{query_target}'): {judul_pendek}...")
            continue

        cleaned = DataCleaner.clean_record(rec)
        if cleaned:
            # Ambil angka tahun dari data yang sudah dibersihkan
            tahun_terbit = int(cleaned.get("year", 0))
            
            # Cek apakah tahunnya masuk kriteria
            if TAHUN_AWAL <= tahun_terbit <= TAHUN_AKHIR:
                cleaned_records.append(cleaned)
            else:
                # Judul dipotong 50 karakter agar log terminal tetap rapi
                judul_pendek = str(cleaned.get('title'))[:50]
                print(f" -> [Filter Tahun] Dibuang (Tahun {tahun_terbit}): {judul_pendek}...")
        else:
            print(f" -> [Cleaner] Membuang rekod tidak valid: {rec.get('title')}")

    print(f" -> Lolos pembersihan dasar & filter tahun: {len(cleaned_records)} dari {len(raw_records)} rekod.")

    # Jika setelah disaring tahunnya ternyata habis (0), hentikan pipeline
    if not cleaned_records:
        print("\n[Pipeline Berhenti] Tidak ada data yang lolos kriteria tahun.")
        return {
            "status": "empty",
            "message": f"Tidak ada data yang lolos kriteria rentang tahun {tahun_awal}–{tahun_akhir}.",
            "output_file": str(output_file),
            "filename": output_filename,
            "slug": slug,
            "total_records": 0,
            "raw_records": len(raw_records),
            "cleaned_records": 0,
            "duplicates_removed": 0
        }

    # -------------------------------------------------------------
    # LANGKAH 3: MASUKKAN KE AUTHOR NER (BERSIHKAN GELAR AKADEMIK)
    # -------------------------------------------------------------
    print("\n[LANGKAH 3] Menjalankan Author NER (pemisahan gelar pengarang)...")
    transformed_items: List[PublicationItem] = []

    for rec in cleaned_records:
        raw_authors = rec.get("authors", [])
        pure_authors: List[str] = []

        for author in raw_authors:
            if is_institution_name(author):
                continue
            clean_name = strip_academic_titles(author)
            clean_name = deduplicate_name_tokens(clean_name)
            if not clean_name or is_institution_name(clean_name) or clean_name == "Anonim":
                continue
            pure_authors.append(clean_name)

        if not pure_authors:
            pure_authors = ["Anonim"]

        # Standarisasi tipe dokumen dan format DOI
        doc_type = normalize_document_type(rec.get("document_type"))
        doi = rec.get("doi")
        clean_doi = str(doi).replace("https://doi.org/", "").strip() if doi else None
        url = rec.get("url") or (f"https://doi.org/{clean_doi}" if clean_doi else "https://crossref.org")
        item_source = rec.get("source", "Crossref")

        # Pastikan judul yang ALL CAPS diubah menjadi Title Case yang rapi
        clean_title = to_title_case_if_caps(rec.get("title", ""))

        # Standarisasi atribut katalogisasi tambahan (safe & optional)
        raw_keywords = [str(k).strip() for k in (rec.get("keywords") or []) if k and str(k).strip()]
        raw_subjects = [str(s).strip() for s in (rec.get("subjects") or []) if s and str(s).strip()]
        merged_subjects: List[str] = []
        seen_subj: Set[str] = set()
        for val in raw_subjects + raw_keywords:
            if val.lower() not in seen_subj:
                merged_subjects.append(val)
                seen_subj.add(val.lower())

        clean_language = normalize_language(rec.get("language"))
        clean_phys_desc = rec.get("physical_description") or normalize_physical_description(
            rec.get("first_page"),
            rec.get("last_page")
        )
        focus_candidates = list(rec.get("_focus_candidates") or [])
        focus_candidates.extend(merged_subjects)
        clean_journal_focus = rec.get("journal_focus") or normalize_journal_focus(focus_candidates)

        # Buat objek PublicationItem yang valid
        try:
            item = PublicationItem(
                title=clean_title,
                authors=pure_authors,
                edition=rec.get("edition"),
                journal_focus=clean_journal_focus,
                isbn=rec.get("isbn"),
                publisher=rec.get("publisher"),
                year=int(rec["year"]) if rec.get("year") is not None else None,
                publish_place=rec.get("publish_place"),
                physical_description=clean_phys_desc,
                subjects=merged_subjects,
                language=clean_language,
                abstract=rec.get("abstract"),
                doi=clean_doi,
                source=item_source,
                url=url,
                document_type=doc_type,
                keywords=list(merged_subjects),
                affiliations=rec.get("affiliations", [])
            )
            transformed_items.append(item)
        except Exception as err:
            print(f" -> [Validation Warning] Item dilewati: {err}")

    print(f" -> Berhasil menormalisasi {len(transformed_items)} item dengan gelar dibersihkan.")

    # -------------------------------------------------------------
    # LANGKAH 4: MASUKKAN KE DEDUPLICATOR (HAPUS DATA GANDA)
    # -------------------------------------------------------------
    print("\n[LANGKAH 4] Menjalankan SemanticDeduplicator (DOI & Fuzzy Judul >= 88%)...")
    deduplicator = SemanticDeduplicator(fuzzy_threshold=88)
    unique_items = deduplicator.deduplicate(transformed_items)
    duplicates_count = len(transformed_items) - len(unique_items)
    print(f" -> Deduplikasi selesai: {duplicates_count} duplikat dibuang, {len(unique_items)} rekod unik dipertahankan.")

    # -------------------------------------------------------------
    # LANGKAH 5: DEDUPLIKASI DUA LAPIS WAJIB SEBELUM SIMPAN KE FILE JSON LOKAL
    # -------------------------------------------------------------
    print(f"\n[LANGKAH 5] Menjalankan Deduplikasi Dua Lapis Wajib Sebelum Simpan ke '{output_file}'...")

    # Eliminasi data dummy / testing jika ada
    dummy_markers = ["analisis kinerja jaringan kampus", "10.1234/net.01", "10.123/dummy"]
    filtered_items = [
        item for item in unique_items
        if not any(
            marker in item.title.lower()
            or marker in str(item.doi or "").lower()
            or marker in str(item.url or "").lower()
            for marker in dummy_markers
        )
    ]

    # LAPIS 1: Saring berdasarkan DOI yang dinormalisasi (doi.lower().strip()) jika DOI tidak kosong
    doi_deduped_items: List[PublicationItem] = []
    seen_dois_final: Set[str] = set()

    for item in filtered_items:
        raw_doi = str(item.doi or "").strip().lower()
        if raw_doi:
            clean_doi = (
                raw_doi
                .replace("https://doi.org/", "")
                .replace("http://doi.org/", "")
                .replace("doi.org/", "")
                .strip(" /")
            )
            if clean_doi in seen_dois_final:
                print(f" -> [Dedup Lapis 1] Eliminasi rekod dengan DOI kembar: {clean_doi}")
                continue
            seen_dois_final.add(clean_doi)
        doi_deduped_items.append(item)

    # LAPIS 2: Jalankan SemanticDeduplicator berbasis kemiripan judul (>= 88%)
    # untuk menangkap duplikat yang tidak memiliki DOI atau berbeda penulisan kapital
    pre_save_deduplicator = SemanticDeduplicator(fuzzy_threshold=88)
    clean_unique_items: List[PublicationItem] = pre_save_deduplicator.deduplicate_by_title_fuzzy(doi_deduped_items)

    final_duplicates_count = len(transformed_items) - len(clean_unique_items)
    print(f" -> Deduplikasi final selesai: Total {final_duplicates_count} duplikat dibuang, {len(clean_unique_items)} rekod unik siap disimpan.")

    # Konversi list PublicationItem ke format list of dict tanpa atribut 'status' (khusus mode standalone)
    export_records = [item.model_dump(exclude={"status"}) for item in clean_unique_items]

    # Timpa ('w') seluruh isi berkas dinamis metadata_{slug}.json
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(export_records, f, indent=2, ensure_ascii=False)

    print(f" -> Berhasil menyimpan {len(export_records)} rekod ke '{output_file}'.")

    duration = (datetime.now() - start_time).total_seconds()
    print("\n" + "=" * 65)
    print("RINGKASAN EKSEKUSI PIPELINE (MODE STANDALONE)")
    print("=" * 65)
    print(f"- Total Data Mentah Diserap  : {len(raw_records)}")
    print(f"- Lolos Filter (Tahun 2000+) : {len(cleaned_records)}")
    print(f"- Duplikat Dieliminasi       : {final_duplicates_count}")
    print(f"- Total Metadata Diekspor    : {len(export_records)} rekod")
    print(f"- Lokasi Berkas Output       : {output_file.resolve()}")
    print(f"- Durasi Eksekusi            : {duration:.2f} detik")
    print("=" * 65 + "\n")

    return {
        "status": "success",
        "output_file": str(output_file),
        "filename": output_filename,
        "slug": slug,
        "total_records": len(export_records),
        "raw_records": len(raw_records),
        "cleaned_records": len(cleaned_records),
        "duplicates_removed": final_duplicates_count,
        "duration_seconds": duration
    }


def run_pipeline(
    query: str = "Universitas Islam Madura",
    tahun_awal: int = 2000,
    tahun_akhir: int = 2026,
    max_records: int = 300
) -> Dict[str, Any]:
    """
    Fungsi eksekutor sinkron utama.
    Membungkus alur asinkron agar dapat dipanggil secara natif.
    """
    return asyncio.run(_async_run_pipeline(
        query=query,
        tahun_awal=tahun_awal,
        tahun_akhir=tahun_akhir,
        max_records=max_records
    ))


if __name__ == "__main__":
    run_pipeline()