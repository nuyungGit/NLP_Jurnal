"""
generate_charts.py
==================
Menghasilkan 3 grafik visualisasi performa beresolusi tinggi (300 DPI)
dengan tema modern, elegan, dan profesional untuk skripsi/laporan ilmiah.
"""

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker

# Buat direktori output/charts jika belum ada
output_charts_dir = Path("output/charts")
output_charts_dir.mkdir(parents=True, exist_ok=True)

# Konfigurasi gaya visual global
plt.rcParams.update({
    "font.sans-serif": ["Segoe UI", "DejaVu Sans", "Arial", "sans-serif"],
    "font.family": "sans-serif",
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
    "text.color": "#1E293B",
    "axes.labelcolor": "#1E293B",
    "xtick.color": "#475569",
    "ytick.color": "#475569",
})

# ==============================================================================
# 1. PIE CHART: KOMPOSISI SUMBER DATA AKHIR
# ==============================================================================
def create_pie_sumber_data():
    labels = ["OpenAlex", "Crossref"]
    counts = [299, 59]
    colors = ["#0284C7", "#F59E0B"]  # Academic Sky Blue & Warm Amber
    explode = (0.03, 0.05)

    fig, ax = plt.subplots(figsize=(7, 5.5), dpi=300)

    wedges, texts, autotexts = ax.pie(
        counts,
        labels=labels,
        autopct=lambda pct: f"{pct:.2f}%\n({int(round(pct * sum(counts) / 100))} dok)",
        startangle=140,
        colors=colors,
        explode=explode,
        shadow=False,
        textprops={"fontsize": 11, "fontweight": "500", "color": "#0F172A"},
        wedgeprops={"edgecolor": "#FFFFFF", "linewidth": 2.5, "antialiased": True}
    )

    # Styling persentase di dalam slice
    for autotext in autotexts:
        autotext.set_color("#FFFFFF")
        autotext.set_fontsize(10.5)
        autotext.set_fontweight("bold")

    ax.set_title(
        "Komposisi Sumber Data Publikasi Ilmiah\n(Dataset Akhir Universitas Islam Madura — Total: 358 Dokumen)",
        fontsize=12.5,
        fontweight="bold",
        pad=18,
        color="#0F172A"
    )

    # Tambahkan legenda di bawah
    ax.legend(
        wedges,
        [f"{l}: {c} dokumen ({c/sum(counts)*100:.2f}%)" for l, c in zip(labels, counts)],
        title="Pangkalan Data",
        loc="lower center",
        bbox_to_anchor=(0.5, -0.1),
        ncol=2,
        frameon=True,
        facecolor="#F8FAFC",
        edgecolor="#E2E8F0"
    )

    plt.tight_layout()
    chart_path = output_charts_dir / "pie_sumber_data.png"
    plt.savefig(chart_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f" -> Berhasil membuat: {chart_path}")


# ==============================================================================
# 2. PIE CHART: HASIL UJI AKURASI AUTHOR NER
# ==============================================================================
def create_pie_akurasi_ner():
    labels = ["Valid (Sempurna)", "Belum Terdaftar (S.Tr.Keb.)"]
    counts = [29, 1]
    colors = ["#10B981", "#F43F5E"]  # Emerald Green & Rose Coral
    explode = (0, 0.12)

    fig, ax = plt.subplots(figsize=(7, 5.5), dpi=300)

    wedges, texts, autotexts = ax.pie(
        counts,
        labels=labels,
        autopct=lambda pct: f"{pct:.2f}%\n({int(round(pct * sum(counts) / 100))} kasus)",
        startangle=75,
        colors=colors,
        explode=explode,
        shadow=False,
        textprops={"fontsize": 10.5, "fontweight": "500", "color": "#0F172A"},
        wedgeprops={"edgecolor": "#FFFFFF", "linewidth": 2.5, "antialiased": True}
    )

    for autotext in autotexts:
        autotext.set_color("#FFFFFF")
        autotext.set_fontsize(10)
        autotext.set_fontweight("bold")

    ax.set_title(
        "Hasil Pengujian Akurasi Modul Author NER\n(Evaluasi 30 Kasus Uji Beranotasi Gelar Akademik & Profesi Indonesia)",
        fontsize=12.5,
        fontweight="bold",
        pad=18,
        color="#0F172A"
    )

    ax.legend(
        wedges,
        [
            f"Valid: 29 kasus (96.67%)\n[Akademik, Medis Spesialis, Agama]",
            f"Belum Terdaftar: 1 kasus (3.33%)\n[Vokasi Terapan S.Tr.Keb.]"
        ],
        title="Status Evaluasi",
        loc="lower center",
        bbox_to_anchor=(0.5, -0.15),
        ncol=2,
        frameon=True,
        facecolor="#F8FAFC",
        edgecolor="#E2E8F0"
    )

    plt.tight_layout()
    chart_path = output_charts_dir / "pie_akurasi_ner.png"
    plt.savefig(chart_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f" -> Berhasil membuat: {chart_path}")


# ==============================================================================
# 3. BAR CHART: PERFORMA WAKTU EKSEKUSI ETL ANTAR SKALA
# ==============================================================================
def create_bar_performa_etl():
    scales = ["Skala Kecil\n(Limit 20)", "Skala Sedang\n(Limit 50)", "Skala Penuh\n(Limit 300)"]
    durations = [6.64, 25.21, 44.15]
    raw_counts = [40, 100, 379]
    clean_counts = [40, 100, 358]
    colors = ["#38BDF8", "#0284C7", "#1E3A8A"]  # Light Blue to Deep Academic Navy

    fig, ax = plt.subplots(figsize=(8, 5.5), dpi=300)

    bars = ax.bar(
        scales,
        durations,
        color=colors,
        width=0.48,
        edgecolor="#0F172A",
        linewidth=1.2,
        zorder=3
    )

    # Tambahkan garis grid horizontal halus di latar belakang
    ax.yaxis.grid(True, linestyle="--", alpha=0.3, color="#94A3B8", zorder=0)
    ax.set_axisbelow(True)

    # Label sumbu dan batas
    ax.set_ylabel("Total Waktu Eksekusi (Detik)", fontsize=11, fontweight="600", labelpad=10)
    ax.set_ylim(0, 52)
    ax.yaxis.set_major_locator(ticker.MultipleLocator(10))

    # Berikan label angka di atas masing-masing bar
    for bar, duration, raw, clean in zip(bars, durations, raw_counts, clean_counts):
        height = bar.get_height()
        ax.annotate(
            f"{duration:.2f} s\n({raw} mentah → {clean} unik)",
            xy=(bar.get_x() + bar.get_width() / 2, height),
            xytext=(0, 6),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=10,
            fontweight="bold",
            color="#0F172A"
        )

    ax.set_title(
        "Perbandingan Waktu Eksekusi End-to-End Pipeline ETL\n(Kueri: 'Universitas Islam Madura' — OpenAlex + Crossref)",
        fontsize=12.5,
        fontweight="bold",
        pad=18,
        color="#0F172A"
    )

    # Styling spine / border
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    for spine in ["left", "bottom"]:
        ax.spines[spine].set_color("#94A3B8")
        ax.spines[spine].set_linewidth(1.0)

    plt.tight_layout()
    chart_path = output_charts_dir / "bar_performa_etl.png"
    plt.savefig(chart_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f" -> Berhasil membuat: {chart_path}")


if __name__ == "__main__":
    print("Memulai pembuatan 3 grafik visualisasi performa (300 DPI)...")
    create_pie_sumber_data()
    create_pie_akurasi_ner()
    create_bar_performa_etl()
    print("Semua grafik berhasil dibuat di folder 'output/charts/'!")
