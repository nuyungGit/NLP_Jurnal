"""
cli.py
======
Unified Command Line Interface (CLI) untuk Modul Ekstraksi Metadata Publikasi UIM.
Menyediakan perintah operasional terpadu bagi administrator, pustakawan, dan pengembang.
"""

import click
import asyncio
import os
import uvicorn
import pytest


@click.group()
def main():
    """Modul Ekstraksi Metadata Publikasi Ilmiah (ETL & NLP) - UIM Digital Library"""
    pass


@main.command()
@click.option("--query", default="Universitas Islam Madura", help="Kueri nama kampus atau kata kunci pencarian")
@click.option("--limit", default=20, help="Jumlah maksimal data yang diambil per sumber pangkalan data")
@click.option("--year", default=None, type=int, help="Filter tahun publikasi spesifik")
def run(query, limit, year):
    """Menjalankan siklus lengkap pipeline ETL (Extract -> Transform -> Load)."""
    from src.pipeline import ETLPublicationPipeline

    async def _execute():
        pipeline = ETLPublicationPipeline()
        report = await pipeline.execute(query=query, limit_per_source=limit, year=year)
        return report

    asyncio.run(_execute())


@main.command()
def test():
    """Menjalankan seluruh rangkaian pengujian otomatis (unit & integration tests)."""
    click.echo("Menjalankan pytest pada direktori tests/...")
    exit_code = pytest.main(["-v", "tests/"])
    if exit_code == 0:
        click.secho("\n[SUKSES] Seluruh pengujian berhasil lolos 100%!", fg="green", bold=True)
    else:
        click.secho(f"\n[GAGAL] Terdapat pengujian yang gagal (kode: {exit_code})", fg="red", bold=True)


@main.command()
def benchmark():
    """Menjalankan evaluasi kuantitatif F1-Score NER, akurasi dedup, dan latensi."""
    from benchmark import run_full_benchmark
    run_full_benchmark()


@main.command()
@click.option("--host", default="127.0.0.1", help="Host IP server mock")
@click.option("--port", default=8000, help="Port server mock")
@click.option("--reload/--no-reload", default=True, help="Otomatis reload jika kode berubah")
def server(host, port, reload):
    """Menyalakan Mock Server Laravel untuk simulasi endpoint API import."""
    click.echo(f"Menyalakan Mock API Server Laravel di http://{host}:{port}...")
    uvicorn.run("mock_server.app:app", host=host, port=port, reload=reload)


@main.command()
@click.option("--cron", default="0 0 * * 0", help="Ekspresi jadwal cron (default: mingguan)")
@click.option("--run-now", is_flag=True, help="Jalankan pipeline satu kali sekarang sebelum scheduler aktif")
def schedule(cron, run_now):
    """Menjalankan background scheduler untuk penarikan data berkala otomatis."""
    from src.scheduler import start_scheduler
    import sys
    sys.argv = ["scheduler.py", "--cron", cron]
    if run_now:
        sys.argv.append("--run-now")
    start_scheduler()


if __name__ == "__main__":
    main()

