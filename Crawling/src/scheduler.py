"""
src/scheduler.py
================
Modul Penjadwalan Otomatis (Automated Scheduler) berbasis BlockingScheduler (APScheduler).
Menjalankan alur ETL publikasi ilmiah UIM secara mandiri dan berkala (Background Job).

Konfigurasi pengujian: run_pipeline dieksekusi otomatis setiap 1 menit (interval).
"""

import sys
import os
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler

# Pastikan direktori root proyek terbaca di sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pipeline import run_pipeline


def job_wrapper():
    """Wrapper fungsi pekerjaan untuk logging waktu trigger scheduler."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n[SCHEDULER TRIGGER] Memulai eksekusi terjadwal pada: {now_str}")
    try:
        run_pipeline()
        print(f"[SCHEDULER SUCCESS] Eksekusi selesai. Menunggu interval 1 menit berikutnya...")
    except Exception as exc:
        print(f"[SCHEDULER ERROR] Terjadi kesalahan saat eksekusi pipeline: {exc}")


def start_scheduler():
    """
    Inisialisasi dan jalankan scheduler berbasis BlockingScheduler.
    """
    scheduler = BlockingScheduler()

    # Konfigurasi interval 1 menit untuk pengujian cepat
    scheduler.add_job(
        job_wrapper,
        trigger="interval",
        minutes=1,
        id="uim_auto_etl_job",
        name="UIM Auto ETL Pipeline Job"
    )

    print("=" * 65)
    print("PENJADWALAN OTOMATIS ETL PUBLIKASI UIM (AUTONOMOUS SCHEDULER)")
    print("=" * 65)
    print("- Library Engine : APScheduler (BlockingScheduler)")
    print("- Interval Uji   : Setiap 1 Menit (minutes=1)")
    print("- Fungsi Target  : pipeline.run_pipeline()")
    print("- Target Endpoint: http://127.0.0.1:8000/api/crawling/import")
    print("=" * 65)
    print("Memulai Scheduler... Menunggu jadwal eksekusi berikutnya.")
    print("Tekan CTRL + C di terminal kapan saja untuk menghentikan scheduler.\n")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("\n[SCHEDULER STOP] Scheduler dihentikan oleh pengguna (Shutdown).")
        scheduler.shutdown()


if __name__ == "__main__":
    start_scheduler()
