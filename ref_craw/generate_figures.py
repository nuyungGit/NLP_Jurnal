"""
ref_craw/generate_figures.py
============================
Menghasilkan 6 berkas gambar visualisasi artikel ilmiah Jurnal BITS (SINTA 3)
pada folder ref_craw/figures/ dengan resolusi 300 DPI, latar putih bersih,
dan palet akademik seragam (biru langit lembut - navy - slate).

Seluruh data uji lintas kampus pada Gambar 6 dibaca langsung secara read-only
dari berkas JSON aktual di Crawling/output/, sedangkan data audit UIM pada
Gambar 3-5 disinkronkan dengan Crawling/output/hasil_uji_performa_v2.txt dan
Crawling/output/Laporan_Uji_Performa_v2.docx.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np
from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
CRAWLING_OUTPUT = ROOT_DIR / "Crawling" / "output"
FIG_DIR = BASE_DIR / "figures"

# Palet warna akademik seragam (Navy - Sky Blue - Slate)
NAVY = "#1E3A8A"
DARK_SLATE = "#0F172A"
SKY = "#0284C7"
LIGHT_SKY = "#38BDF8"
PALE_SKY = "#E0F2FE"
SOFT_BLUE = "#EFF6FF"
SLATE = "#475569"
MUTED_SLATE = "#94A3B8"
BORDER_SLATE = "#CBD5E1"
BG_CARD = "#F8FAFC"
TEAL = "#0D9488"
PALE_TEAL = "#CCFBF1"
AMBER = "#D97706"
PALE_AMBER = "#FEF3C7"


def fmt_id(val: float, decimals: int = 2) -> str:
    """Memformat angka desimal dengan tanda koma sesuai standar penulisan Indonesia."""
    return f"{val:.{decimals}f}".replace(".", ",")


def configure_style() -> None:
    """Mengatur tipografi sans-serif global yang tajam untuk cetak 300 DPI."""
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "axes.edgecolor": BORDER_SLATE,
        "axes.linewidth": 0.9,
        "axes.labelcolor": DARK_SLATE,
        "xtick.color": SLATE,
        "ytick.color": SLATE,
        "text.color": DARK_SLATE,
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
    })


def draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str = "",
    fc: str = PALE_SKY,
    ec: str = SKY,
    title_color: str = NAVY,
    sub_color: str = DARK_SLATE,
    lw: float = 1.4,
    title_size: float = 8.6,
    sub_size: float = 7.4,
    rounding: float = 0.16,
    linestyle: str = "-",
) -> None:
    """Menggambar kotak berujung membulat dengan judul dan subteks terpusat."""
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.04,rounding_size={rounding}",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
        linestyle=linestyle,
        zorder=3,
    )
    ax.add_patch(patch)
    cx = x + w / 2.0
    cy = y + h / 2.0
    if subtitle:
        title_lines = title.count("\n") + 1
        offset_t = 0.24 if title_lines == 1 else 0.17
        offset_s = -0.18 if title_lines == 1 else -0.24
        ax.text(
            cx,
            cy + h * offset_t,
            title,
            ha="center",
            va="center",
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            linespacing=1.18,
            zorder=4,
        )
        ax.text(
            cx,
            cy + h * offset_s,
            subtitle,
            ha="center",
            va="center",
            fontsize=sub_size,
            color=sub_color,
            linespacing=1.26,
            zorder=4,
        )
    else:
        ax.text(
            cx,
            cy,
            title,
            ha="center",
            va="center",
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            zorder=4,
        )


def draw_arrow(
    ax: plt.Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    color: str = NAVY,
    lw: float = 1.5,
    rad: float = 0.0,
    linestyle: str = "-",
    mutation_scale: float = 13.0,
) -> None:
    """Menggambar panah penghubung antar-komponen."""
    arr = FancyArrowPatch(
        start,
        end,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>",
        mutation_scale=mutation_scale,
        linewidth=lw,
        linestyle=linestyle,
        color=color,
        zorder=5,
    )
    ax.add_patch(arr)


def finalize_symmetric_diagram(
    fig: plt.Figure,
    ax: plt.Axes,
    title_text: str,
    title_fontsize: float = 11.4,
    title_gap_frac: float = 0.08,
    pad_frac_x: float = 0.035,
    pad_frac_y: float = 0.045,
) -> None:
    """
    Menghitung batas koordinat aktual seluruh patch, garis/panah, dan teks pada diagram,
    memusatkan judul secara simetris di atas komposisi keseluruhan, lalu menetapkan
    xlim dan ylim secara simetris agar diagram benar-benar berada di tengah kanvas PNG.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()

    def measure_bounds() -> tuple[float, float, float, float]:
        xs0, xs1, ys0, ys1 = [], [], [], []
        for artist in [*ax.patches, *ax.texts, *ax.lines]:
            if not artist.get_visible():
                continue
            bbox = artist.get_window_extent(renderer=renderer)
            if bbox.width == 0 and bbox.height == 0:
                continue
            pts = inv.transform([[bbox.x0, bbox.y0], [bbox.x1, bbox.y1]])
            xs0.append(min(pts[0, 0], pts[1, 0]))
            xs1.append(max(pts[0, 0], pts[1, 0]))
            ys0.append(min(pts[0, 1], pts[1, 1]))
            ys1.append(max(pts[0, 1], pts[1, 1]))
        return min(xs0), max(xs1), min(ys0), max(ys1)

    xmin, xmax, ymin, ymax = measure_bounds()
    cx = (xmin + xmax) / 2.0
    span_y = ymax - ymin
    title_y = ymax + max(0.32, span_y * title_gap_frac)

    ax.text(
        cx,
        title_y,
        title_text,
        ha="center",
        va="bottom",
        fontsize=title_fontsize,
        fontweight="bold",
        color=DARK_SLATE,
        zorder=6,
    )

    fig.canvas.draw()
    xmin2, xmax2, ymin2, ymax2 = measure_bounds()
    cx2 = (xmin2 + xmax2) / 2.0
    cy2 = (ymin2 + ymax2) / 2.0
    half_w = (xmax2 - xmin2) / 2.0 * (1.0 + 2.0 * pad_frac_x) + 0.18
    half_h = (ymax2 - ymin2) / 2.0 * (1.0 + 2.0 * pad_frac_y) + 0.14
    ax.set_xlim(cx2 - half_w, cx2 + half_w)
    ax.set_ylim(cy2 - half_h, cy2 + half_h)


def generate_fig1_crisp_mlq() -> Path:
    """Gambar 1: Diagram alur 6 fase CRISP-ML(Q) dengan siklus Rule Refinement."""
    fig, ax = plt.subplots(figsize=(12.8, 5.4), dpi=300)
    ax.set_xlim(-1.0, 18.0)
    ax.set_ylim(-0.5, 6.4)
    ax.axis("off")

    bw, bh = 4.15, 1.48
    xs = [0.20, 4.85, 9.50]
    y_top = 3.10
    y_bot = 0.50

    # Baris atas (Kiri -> Kanan): Fase 1 -> 2 -> 3
    draw_box(
        ax, xs[0], y_top, bw, bh,
        "1. Business & Data Understanding",
        "Observasi kurasi UIM, pemetaan derau\nOpenAlex/Crossref, & target 14 KPI",
        fc=SOFT_BLUE, ec=NAVY, title_color=NAVY, title_size=8.0, sub_size=7.1,
    )
    draw_box(
        ax, xs[1], y_top, bw, bh,
        "2. Data Engineering",
        "Konektor httpx/asyncio (5,0 req/s),\nstaging JSONL, & modul DataCleaner",
        fc=PALE_SKY, ec=SKY, title_color=NAVY, title_size=8.0, sub_size=7.1,
    )
    draw_box(
        ax, xs[2], y_top, bw, bh,
        "3. Rule-Based NLP Modeling",
        "AuthorNormalizer (Permendikbud 50/2024\n& spaCy), MetadataNormalizer, Dedup",
        fc=PALE_SKY, ec=SKY, title_color=NAVY, title_size=8.0, sub_size=7.0,
    )

    # Baris bawah (Kanan -> Kiri): Fase 4 -> 5 -> 6
    draw_box(
        ax, xs[2], y_bot, bw, bh,
        "4. Quality Assurance & Evaluation",
        "60 unit test, audit 30+5 NER, 15 cek,\nE2E UIM, FastAPI, & uji 4 kampus",
        fc=PALE_AMBER, ec=AMBER, title_color="#92400E", title_size=8.0, sub_size=7.1,
    )
    draw_box(
        ax, xs[1], y_bot, bw, bh,
        "5. Deployment",
        "Integrasi orkestrator pipeline.py &\ndasbor lokal FastAPI/Uvicorn",
        fc=PALE_TEAL, ec=TEAL, title_color="#115E59", title_size=8.0, sub_size=7.1,
    )
    draw_box(
        ax, xs[0], y_bot, bw, bh,
        "6. Monitoring & Maintenance",
        "Pembaruan kamus leksikal, kode ISO,\n& pola regex tanpa retraining GPU",
        fc=BG_CARD, ec=SLATE, title_color=DARK_SLATE, title_size=8.0, sub_size=7.1,
    )

    # Panah antar-fase utama
    draw_arrow(ax, (xs[0] + bw + 0.06, y_top + bh / 2), (xs[1] - 0.06, y_top + bh / 2), color=NAVY)
    draw_arrow(ax, (xs[1] + bw + 0.06, y_top + bh / 2), (xs[2] - 0.06, y_top + bh / 2), color=NAVY)
    draw_arrow(ax, (xs[2] + bw / 2, y_top - 0.06), (xs[2] + bw / 2, y_bot + bh + 0.06), color=NAVY)
    draw_arrow(ax, (xs[2] - 0.06, y_bot + bh / 2), (xs[1] + bw + 0.06, y_bot + bh / 2), color=TEAL)
    draw_arrow(ax, (xs[1] - 0.06, y_bot + bh / 2), (xs[0] + bw + 0.06, y_bot + bh / 2), color=SLATE)

    # Panah umpan balik melengkung dari Fase 4 kembali ke Fase 3 di sisi kanan
    draw_arrow(
        ax,
        (xs[2] + bw + 0.08, y_bot + bh * 0.65),
        (xs[2] + bw + 0.08, y_top + bh * 0.35),
        color=AMBER,
        lw=1.9,
        rad=0.42,
        linestyle="-",
        mutation_scale=14,
    )
    ax.text(
        xs[2] + bw + 0.95,
        (y_top + y_bot + bh) / 2.0,
        "Siklus Rule Refinement\n(Patch Gelar Vokasi\nS.Tr.* / M.Tr.*,\nZero-Retraining)",
        ha="left",
        va="center",
        fontsize=7.8,
        fontweight="bold",
        color="#B45309",
        bbox=dict(boxstyle="round,pad=0.38", facecolor="#FFFBEB", edgecolor=AMBER, lw=1.0),
    )

    finalize_symmetric_diagram(
        fig,
        ax,
        "Adaptasi Enam Fase CRISP-ML(Q) pada Pipeline ETL–Rule-Based NLP",
        title_fontsize=11.4,
    )

    out = FIG_DIR / "fig1_crisp_mlq.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.28)
    plt.close(fig)
    return out


def generate_fig2_arsitektur_etl_nlp() -> Path:
    """Gambar 2: Diagram arsitektur lengkap Standalone ETL–Rule-Based NLP."""
    fig, ax = plt.subplots(figsize=(12.2, 7.6), dpi=300)
    ax.set_xlim(-0.5, 13.0)
    ax.set_ylim(-0.4, 8.2)
    ax.axis("off")

    # Baris 1: Sumber API Eksternal (simetris terhadap x = 6.20)
    draw_box(
        ax, 1.15, 6.25, 4.30, 0.85,
        "OpenAlex REST API",
        "institutions.id / search & abstract_inverted_index",
        fc=SOFT_BLUE, ec=NAVY, title_color=NAVY, title_size=9.0, sub_size=7.6,
    )
    draw_box(
        ax, 6.95, 6.25, 4.30, 0.85,
        "Crossref Polite Pool API",
        "query.affiliation, offset pagination, & metadata penerbit",
        fc=SOFT_BLUE, ec=NAVY, title_color=NAVY, title_size=9.0, sub_size=7.6,
    )

    # Baris 2: Fase EXTRACT + Staging (simetris terhadap x = 6.20: kiri 0.85, kanan 11.55)
    draw_box(
        ax, 0.85, 4.75, 6.10, 1.02,
        "FASE EXTRACT: BaseHarvester\n(OpenAlexHarvester & CrossrefHarvester)",
        "httpx.AsyncClient, TokenBucketRateLimiter (5,0 req/s), Full Jitter Backoff",
        fc=PALE_SKY, ec=SKY, title_color=NAVY, title_size=8.6, sub_size=7.5,
    )
    draw_box(
        ax, 7.95, 4.82, 3.60, 0.88,
        "Staging Raw JSONL",
        "storage/raw/<tgl>_<sumber>.jsonl",
        fc=BG_CARD, ec=SLATE, title_color=DARK_SLATE, title_size=8.8, sub_size=7.4,
    )

    # Wadah Zona TRANSFORM (simetris terhadap x = 6.20: 0.45 s.d. 11.95)
    tr_frame = FancyBboxPatch(
        (0.45, 2.55),
        11.50,
        1.68,
        boxstyle="round,pad=0.05,rounding_size=0.14",
        facecolor="#F8FAFC",
        edgecolor=SKY,
        linewidth=1.2,
        linestyle="--",
        zorder=1,
    )
    ax.add_patch(tr_frame)
    ax.text(
        6.20,
        4.04,
        "FASE TRANSFORM DETERMINISTIK (CPU Lokal — Tanpa GPU & Tanpa LLM Generatif)",
        ha="center",
        va="center",
        fontsize=8.3,
        fontweight="bold",
        color=SKY,
        zorder=2,
    )

    tw, th = 2.52, 1.12
    txs = [0.66, 3.51, 6.36, 9.21]
    ty = 2.70
    draw_box(
        ax, txs[0], ty, tw, th,
        "T1: DataCleaner",
        "Mojibake (34 pola), Word CSS,\nHTML, \\xa0, tahun, & afiliasi",
        fc=PALE_SKY, ec=SKY, title_size=8.6, sub_size=7.3,
    )
    draw_box(
        ax, txs[1], ty, tw, th,
        "T2: AuthorNormalizer",
        "NFN, NIM, superskrip, Permen\n50/2024, & spaCy id_core_news_sm",
        fc=PALE_SKY, ec=SKY, title_size=8.6, sub_size=7.2,
    )
    draw_box(
        ax, txs[2], ty, tw, th,
        "T3: MetadataNormalizer",
        "4 tipe dokumen, bahasa ISO,\nhlm., 11 fokus ilmu, & Keyword",
        fc=PALE_SKY, ec=SKY, title_size=8.6, sub_size=7.3,
    )
    draw_box(
        ax, txs[3], ty, tw, th,
        "T4: SemanticDeduplicator",
        "Lapis 1: DOI Hash Set;\nLapis 2: Levenshtein >= 88%",
        fc=PALE_SKY, ec=SKY, title_size=8.6, sub_size=7.3,
    )

    # Baris 4: Fase LOAD (Pydantic v2) -> Ekspor JSON / Dashboard & Mock Server (simetris 0.66 s.d. 11.74)
    draw_box(
        ax, 0.66, 0.35, 3.45, 1.22,
        "FASE LOAD: Validasi Pydantic v2",
        "PublicationItem (18 Atribut Katalogisasi\n& Teknis); exclude={'status'}",
        fc=PALE_TEAL, ec=TEAL, title_color="#115E59", title_size=8.7, sub_size=7.4,
    )
    draw_box(
        ax, 4.64, 1.05, 3.22, 0.72,
        "Ekspor JSON Dinamis",
        "output/metadata_{slug}.json",
        fc=SOFT_BLUE, ec=NAVY, title_color=NAVY, title_size=8.7, sub_size=7.5,
    )
    draw_box(
        ax, 8.29, 1.05, 3.45, 0.72,
        "Dashboard Lokal FastAPI/Uvicorn",
        "GET /, POST /api/crawl, GET /download-json",
        fc=SOFT_BLUE, ec=NAVY, title_color=NAVY, title_size=8.5, sub_size=7.3,
    )
    draw_box(
        ax, 4.64, 0.15, 7.10, 0.66,
        "Mock Server Endpoint (Simulasi Pengiriman Batch Terisolasi)",
        "POST /api/crawling/import (Bearer Token Auth, Batch <= 100, status='pending')",
        fc=BG_CARD, ec=SLATE, title_color=SLATE, title_size=8.3, sub_size=7.3, linestyle="--",
    )

    # Panah antar blok
    draw_arrow(ax, (3.30, 6.20), (3.65, 5.83), color=NAVY)
    draw_arrow(ax, (9.10, 6.20), (5.65, 5.83), color=NAVY)
    draw_arrow(ax, (7.01, 5.26), (7.89, 5.26), color=SLATE, linestyle="--")
    # EXTRACT -> T1 vertikal lurus di x=1.92
    draw_arrow(ax, (1.92, 4.70), (1.92, 3.88), color=NAVY)

    # Panah T1 -> T2 -> T3 -> T4
    for idx in range(3):
        draw_arrow(ax, (txs[idx] + tw + 0.05, ty + th / 2), (txs[idx + 1] - 0.05, ty + th / 2), color=NAVY, mutation_scale=11)

    # Routing ortogonal bersih T4 -> FASE LOAD pada kanal y = 2.12
    channel_y = 2.12
    x_t4 = txs[3] + tw / 2
    x_load = 2.385
    ax.plot([x_t4, x_t4, x_load], [ty - 0.05, channel_y, channel_y], color=TEAL, linewidth=1.6, zorder=5)
    draw_arrow(ax, (x_load, channel_y), (x_load, 1.63), color=TEAL, lw=1.6)

    # LOAD -> Ekspor JSON -> Dashboard
    draw_arrow(ax, (4.17, 1.25), (4.58, 1.40), color=NAVY)
    draw_arrow(ax, (7.92, 1.41), (8.23, 1.41), color=NAVY)
    # LOAD -.-> Mock Server
    draw_arrow(ax, (4.17, 0.58), (4.58, 0.48), color=SLATE, linestyle="--")

    finalize_symmetric_diagram(
        fig,
        ax,
        "Arsitektur Pipeline Standalone ETL Asinkron dan Modul Transform Rule-Based NLP v2.0",
        title_fontsize=11.2,
    )

    out = FIG_DIR / "fig2_arsitektur_etl_nlp.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.28)
    plt.close(fig)
    return out


def generate_fig3_audit_uim() -> Path:
    """Gambar 3: Audit dataset UIM 2020-2026 (3 panel)."""
    fig, axes = plt.subplots(1, 3, figsize=(11.8, 4.9), dpi=300, constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.14, h_pad=0.16, wspace=0.09, hspace=0.08)

    fig.suptitle(
        "Hasil Audit End-to-End Dataset Utama UIM (Rentang 2020–2026, n = 339 Unik)",
        fontsize=11.3,
        fontweight="bold",
        color=DARK_SLATE,
    )

    # Panel (a): Alur penyaringan volume data
    ax0 = axes[0]
    stages = ["Mentah\n(OA+CR)", "Pasca-\nCleaner", "Duplikat\nDibuang", "Unik\nFinal"]
    x_pos = np.arange(len(stages))
    ax0.bar(x_pos[0], 300, width=0.55, color=SKY, label="OpenAlex (300)")
    ax0.bar(x_pos[0], 83, bottom=300, width=0.55, color=SLATE, label="Crossref (83)")
    ax0.bar(x_pos[1], 358, width=0.55, color=NAVY)
    ax0.bar(x_pos[2], 18, width=0.55, color=AMBER, label="DOI (18) + Fuzzy (1)")
    ax0.bar(x_pos[2], 1, bottom=18, width=0.55, color="#F59E0B")
    ax0.bar(x_pos[3], 339, width=0.55, color=TEAL)

    totals_a = [383, 358, 19, 339]
    subnotes_a = ["300+83", "-25 filter", "18+1", "100% valid"]
    for idx, (val, note) in enumerate(zip(totals_a, subnotes_a)):
        ax0.text(x_pos[idx], val + 10, f"{val}\n({note})", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=DARK_SLATE)

    ax0.set_xticks(x_pos)
    ax0.set_xticklabels(stages, fontsize=8.0)
    ax0.set_ylim(0, 565)
    ax0.set_ylabel("Jumlah Dokumen / Entri", fontsize=8.5)
    ax0.set_title("(a) Alur Penyaringan Volume Data", fontsize=9.4, fontweight="bold", color=NAVY, pad=10)
    ax0.grid(axis="y", linestyle=":", alpha=0.5)
    ax0.spines["top"].set_visible(False)
    ax0.spines["right"].set_visible(False)
    ax0.legend(loc="upper right", fontsize=7.1, frameon=True, facecolor="#FFFFFF", edgecolor=BORDER_SLATE)

    # Panel (b): Distribusi tipe dokumen
    ax1 = axes[1]
    dtypes = ["Jurnal", "Prosiding"]
    dcounts = [310, 29]
    dpcts = [91.45, 8.55]
    bars1 = ax1.bar(dtypes, dcounts, width=0.45, color=[SKY, NAVY])
    for bar, cnt, pct in zip(bars1, dcounts, dpcts):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            cnt + 9,
            f"{cnt}\n({fmt_id(pct)}%)",
            ha="center",
            va="bottom",
            fontsize=8.3,
            fontweight="bold",
            color=DARK_SLATE,
        )
    ax1.set_ylim(0, 415)
    ax1.set_ylabel("Jumlah Dokumen Unik", fontsize=8.5)
    ax1.set_title("(b) Distribusi Tipe Dokumen (n = 339)", fontsize=9.4, fontweight="bold", color=NAVY, pad=10)
    ax1.grid(axis="y", linestyle=":", alpha=0.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel (c): Kelengkapan 4 atribut katalogisasi
    ax2 = axes[2]
    fields = ["journal_focus", "language", "physical_desc", "publisher"]
    fcounts = [276, 287, 288, 316]
    fpcts = [81.42, 84.66, 84.96, 93.22]
    y_pos = np.arange(len(fields))
    bars2 = ax2.barh(y_pos, fpcts, height=0.50, color=[LIGHT_SKY, SKY, SKY, NAVY])
    for bar, cnt, pct in zip(bars2, fcounts, fpcts):
        ax2.text(
            pct + 1.8,
            bar.get_y() + bar.get_height() / 2,
            f"{fmt_id(pct)}% ({cnt})",
            ha="left",
            va="center",
            fontsize=7.9,
            fontweight="bold",
            color=DARK_SLATE,
        )
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(fields, fontsize=8.1)
    ax2.set_xlim(0, 136)
    ax2.set_xlabel("Kelengkapan (%)", fontsize=8.5)
    ax2.set_title("(c) Cakupan Atribut Katalogisasi", fontsize=9.4, fontweight="bold", color=NAVY, pad=10)
    ax2.grid(axis="x", linestyle=":", alpha=0.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    out = FIG_DIR / "fig3_audit_uim.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.28)
    plt.close(fig)
    return out


def generate_fig4_rule_refinement() -> Path:
    """Gambar 4: Evaluasi AuthorNormalizer sebelum vs sesudah Rule Refinement & modul NLP."""
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.8), dpi=300, constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.14, h_pad=0.16, wspace=0.10, hspace=0.08)

    fig.suptitle(
        "Dampak Siklus Rule Refinement Gelar Vokasi dan Tingkat Kelulusan Modul NLP",
        fontsize=11.3,
        fontweight="bold",
        color=DARK_SLATE,
    )

    # Panel (a): Sebelum vs Sesudah Rule Refinement (AuthorNormalizer, 30 Korpus)
    ax0 = axes[0]
    metrics = ["Precision", "Recall", "F1-Score"]
    x = np.arange(len(metrics))
    w = 0.34
    before_vals = [96.67, 96.67, 96.67]
    after_vals = [100.00, 100.00, 100.00]

    b1 = ax0.bar(x - w / 2, before_vals, width=w, color=AMBER, label="Sebelum Patch (29/30)")
    b2 = ax0.bar(x + w / 2, after_vals, width=w, color=TEAL, label="Sesudah Rule Refinement (30/30)")

    for bar, v in zip(b1, before_vals):
        ax0.text(bar.get_x() + bar.get_width() / 2, v + 0.32, f"{fmt_id(v)}%", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#92400E")
    for bar, v in zip(b2, after_vals):
        ax0.text(bar.get_x() + bar.get_width() / 2, v + 0.32, f"{fmt_id(v)}%", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#115E59")

    ax0.set_xticks(x)
    ax0.set_xticklabels(metrics, fontsize=8.5)
    ax0.set_ylim(89, 108.5)
    ax0.set_ylabel("Skor Evaluasi (%)", fontsize=8.5)
    ax0.set_title("(a) AuthorNormalizer: Sebelum vs Sesudah Patch", fontsize=9.4, fontweight="bold", color=NAVY, pad=10)
    ax0.grid(axis="y", linestyle=":", alpha=0.5)
    ax0.spines["top"].set_visible(False)
    ax0.spines["right"].set_visible(False)
    ax0.legend(loc="upper center", ncol=2, fontsize=7.2, frameon=True, facecolor="#FFFFFF", edgecolor=BORDER_SLATE)

    # Panel (b): Kelulusan Pengujian Seluruh Modul Transformasi
    ax1 = axes[1]
    modules = [
        "SemanticDeduplicator\n(0 False Positives)",
        "DataCleaner &\nMetadataNormalizer",
        "Kasus Tepi Vokasi,\nNIM, Unicode, Hubung",
        "AuthorNormalizer\n(Korpus Berlapis)",
    ]
    pass_pcts = [100.0, 100.0, 100.0, 100.0]
    labels_b = ["4/4 (100%)", "15/15 (100%)", "5/5 (100%)", "30/30 (100%)"]
    y_pos = np.arange(len(modules))

    bars = ax1.barh(y_pos, pass_pcts, height=0.50, color=[NAVY, SKY, LIGHT_SKY, TEAL])
    for bar, lbl in zip(bars, labels_b):
        ax1.text(
            bar.get_width() - 3.0,
            bar.get_y() + bar.get_height() / 2,
            lbl,
            ha="right",
            va="center",
            fontsize=8.2,
            fontweight="bold",
            color="#FFFFFF",
        )
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(modules, fontsize=8.0)
    ax1.set_xlim(0, 110)
    ax1.set_xlabel("Tingkat Kelulusan Uji (%)", fontsize=8.5)
    ax1.set_title("(b) Rekap Kelulusan Audit Modul Transformasi", fontsize=9.4, fontweight="bold", color=NAVY, pad=10)
    ax1.grid(axis="x", linestyle=":", alpha=0.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    out = FIG_DIR / "fig4_rule_refinement.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.28)
    plt.close(fig)
    return out


def generate_fig5_profiling_etl_fastapi() -> Path:
    """Gambar 5: Profiling durasi ETL (40,4692 s) & latensi TestClient FastAPI."""
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.8), dpi=300, constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.14, h_pad=0.16, wspace=0.10, hspace=0.08)

    fig.suptitle(
        "Pemrofilan Durasi Eksekusi Pipeline ETL UIM dan Responsivitas Server FastAPI",
        fontsize=11.3,
        fontweight="bold",
        color=DARK_SLATE,
    )

    # Panel (a): Proporsi durasi per fase ETL
    ax0 = axes[0]
    phases = ["3. Load\n(Pydantic + JSON)", "2. Transform\n(4 Modul NLP)", "1. Extract\n(OpenAlex + Crossref)"]
    durations = [0.0902, 1.5888, 38.7901]
    notes = ["0,0902 s (0,22%)", "1,5888 s (3,93% | 4,438 ms/dok)", "38,7901 s (95,85%)"]
    y_pos = np.arange(len(phases))

    bars0 = ax0.barh(y_pos, durations, height=0.50, color=[SLATE, TEAL, NAVY])
    for bar, d_val, note in zip(bars0, durations, notes):
        if d_val > 25:
            ax0.text(d_val - 1.2, bar.get_y() + bar.get_height() / 2, note, ha="right", va="center", fontsize=8.0, fontweight="bold", color="#FFFFFF")
        else:
            ax0.text(d_val + 0.8, bar.get_y() + bar.get_height() / 2, note, ha="left", va="center", fontsize=8.0, fontweight="bold", color=DARK_SLATE)

    ax0.set_yticks(y_pos)
    ax0.set_yticklabels(phases, fontsize=8.1)
    ax0.set_xlim(0, 45.5)
    ax0.set_xlabel("Durasi Eksekusi (detik)", fontsize=8.5)
    ax0.set_title("(a) Durasi per Fase Pipeline (Total 40,4692 s)", fontsize=9.4, fontweight="bold", color=NAVY, pad=10)
    ax0.grid(axis="x", linestyle=":", alpha=0.5)
    ax0.spines["top"].set_visible(False)
    ax0.spines["right"].set_visible(False)
    ax0.text(
        26.5,
        0.52,
        "Peak Heap RAM (tracemalloc): 34,65 MB",
        ha="center",
        va="center",
        fontsize=7.9,
        fontweight="bold",
        color=NAVY,
        bbox=dict(boxstyle="round,pad=0.38", facecolor=PALE_SKY, edgecolor=SKY, lw=1.0),
    )

    # Panel (b): Latensi FastAPI TestClient (Mean vs P95)
    ax1 = axes[1]
    endpoints = ["GET /\n(Web Dashboard)", "GET /download-json\n(Payload 156,84 KB)"]
    x = np.arange(len(endpoints))
    w = 0.34
    mean_ms = [18.32, 17.36]
    p95_ms = [22.70, 21.88]

    bm = ax1.bar(x - w / 2, mean_ms, width=w, color=SKY, label="Rerata (Mean)")
    bp = ax1.bar(x + w / 2, p95_ms, width=w, color=NAVY, label="Persentil ke-95 (P95)")

    for bar, v in zip(bm, mean_ms):
        ax1.text(bar.get_x() + bar.get_width() / 2, v - 1.4, f"{fmt_id(v)} ms", ha="center", va="top", fontsize=8.0, fontweight="bold", color="#FFFFFF")
    for bar, v in zip(bp, p95_ms):
        ax1.text(bar.get_x() + bar.get_width() / 2, v - 1.4, f"{fmt_id(v)} ms", ha="center", va="top", fontsize=8.0, fontweight="bold", color="#FFFFFF")

    ax1.axhline(23.0, color=TEAL, linestyle="--", linewidth=1.3, label="Ambang Respons < 23 ms")
    ax1.set_xticks(x)
    ax1.set_xticklabels(endpoints, fontsize=8.3)
    ax1.set_ylim(0, 34.0)
    ax1.set_ylabel("Latensi (milidetik)", fontsize=8.5)
    ax1.set_title("(b) Latensi FastAPI TestClient (10 Iterasi, HTTP 200)", fontsize=9.4, fontweight="bold", color=NAVY, pad=10)
    ax1.grid(axis="y", linestyle=":", alpha=0.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper right", fontsize=7.4, frameon=True, facecolor="#FFFFFF", edgecolor=BORDER_SLATE)

    out = FIG_DIR / "fig5_profiling_etl_fastapi.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.28)
    plt.close(fig)
    return out


def generate_fig6_generalisasi_4kampus() -> Path:
    """Gambar 6: Grafik generalisasi lintas 4 kampus langsung dari JSON Crawling/output/."""
    campuses = [
        ("UIM\n(v2.0, n=304)", CRAWLING_OUTPUT / "metadata_universitas_islam_madura.json"),
        ("UTM\n(v1.0, n=323)", CRAWLING_OUTPUT / "metadata_universitas_trunojoyo_madura.json"),
        ("UNAIR\n(v2.0, n=282)", CRAWLING_OUTPUT / "metadata_universitas_airlangga.json"),
        ("UGM\n(v2.0, n=265)", CRAWLING_OUTPUT / "metadata_universitas_gadjah_mada.json"),
    ]

    stats = []
    for label, path in campuses:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        n = len(data)
        src = Counter(d.get("source") for d in data)
        dtype = Counter(d.get("document_type") for d in data)
        stats.append({
            "label": label,
            "n": n,
            "oa_pct": src.get("OpenAlex", 0) / n * 100.0,
            "cr_pct": src.get("Crossref", 0) / n * 100.0,
            "jurnal_pct": dtype.get("jurnal", 0) / n * 100.0,
            "prosiding_pct": dtype.get("prosiding", 0) / n * 100.0,
            "buku_pct": dtype.get("buku", 0) / n * 100.0,
            "skripsi_pct": dtype.get("skripsi", 0) / n * 100.0,
            "abs_pct": sum(1 for d in data if d.get("abstract")) / n * 100.0,
            "doi_pct": sum(1 for d in data if d.get("doi")) / n * 100.0,
            "aff_pct": sum(1 for d in data if d.get("affiliations")) / n * 100.0,
            "kw_pct": sum(1 for d in data if d.get("keywords")) / n * 100.0,
        })

    fig, axes = plt.subplots(1, 3, figsize=(12.2, 4.9), dpi=300, constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.14, h_pad=0.16, wspace=0.08, hspace=0.08)

    fig.suptitle(
        "Hasil Uji Generalisasi Pipeline Lintas Empat Perguruan Tinggi Indonesia",
        fontsize=11.3,
        fontweight="bold",
        color=DARK_SLATE,
    )

    labels = [s["label"] for s in stats]
    x = np.arange(len(stats))

    # Panel (a): Proporsi OpenAlex vs Crossref (%)
    ax0 = axes[0]
    oa = np.array([s["oa_pct"] for s in stats])
    cr = np.array([s["cr_pct"] for s in stats])
    ax0.bar(x, oa, width=0.52, color=SKY, label="OpenAlex")
    ax0.bar(x, cr, bottom=oa, width=0.52, color=SLATE, label="Crossref")
    for idx in range(len(stats)):
        ax0.text(x[idx], oa[idx] / 2, f"{fmt_id(oa[idx], 1)}%", ha="center", va="center", fontsize=7.6, fontweight="bold", color="#FFFFFF")
        ax0.text(x[idx], oa[idx] + cr[idx] / 2, f"{fmt_id(cr[idx], 1)}%", ha="center", va="center", fontsize=7.6, fontweight="bold", color="#FFFFFF")
    ax0.set_xticks(x)
    ax0.set_xticklabels(labels, fontsize=7.8)
    ax0.set_ylim(0, 124)
    ax0.set_ylabel("Proporsi Sumber (%)", fontsize=8.4)
    ax0.set_title("(a) Sumber Akuisisi OpenAlex vs Crossref", fontsize=9.3, fontweight="bold", color=NAVY, pad=10)
    ax0.spines["top"].set_visible(False)
    ax0.spines["right"].set_visible(False)
    ax0.legend(loc="upper center", ncol=2, fontsize=7.5, frameon=True, facecolor="#FFFFFF", edgecolor=BORDER_SLATE)

    # Panel (b): Sebaran 4 Tipe Dokumen (%)
    ax1 = axes[1]
    j_p = np.array([s["jurnal_pct"] for s in stats])
    p_p = np.array([s["prosiding_pct"] for s in stats])
    b_p = np.array([s["buku_pct"] for s in stats])
    s_p = np.array([s["skripsi_pct"] for s in stats])
    ax1.bar(x, j_p, width=0.52, color=SKY, label="Jurnal")
    ax1.bar(x, p_p, bottom=j_p, width=0.52, color=NAVY, label="Prosiding")
    ax1.bar(x, b_p, bottom=j_p + p_p, width=0.52, color=AMBER, label="Buku")
    ax1.bar(x, s_p, bottom=j_p + p_p + b_p, width=0.52, color=TEAL, label="Skripsi")
    for idx in range(len(stats)):
        ax1.text(x[idx], j_p[idx] / 2, f"{fmt_id(j_p[idx], 1)}%", ha="center", va="center", fontsize=7.5, fontweight="bold", color="#FFFFFF")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=7.8)
    ax1.set_ylim(0, 124)
    ax1.set_ylabel("Proporsi Tipe Dokumen (%)", fontsize=8.4)
    ax1.set_title("(b) Distribusi 4 Tipe Dokumen", fontsize=9.3, fontweight="bold", color=NAVY, pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper center", ncol=4, fontsize=7.0, frameon=True, facecolor="#FFFFFF", edgecolor=BORDER_SLATE, columnspacing=0.8)

    # Panel (c): Kelengkapan Atribut Utama (%)
    ax2 = axes[2]
    w = 0.19
    aff_v = [s["aff_pct"] for s in stats]
    doi_v = [s["doi_pct"] for s in stats]
    abs_v = [s["abs_pct"] for s in stats]
    kw_v = [s["kw_pct"] for s in stats]
    ax2.bar(x - 1.5 * w, aff_v, width=w, color=NAVY, label="affiliations")
    ax2.bar(x - 0.5 * w, doi_v, width=w, color=TEAL, label="doi")
    ax2.bar(x + 0.5 * w, abs_v, width=w, color=SKY, label="abstract")
    ax2.bar(x + 1.5 * w, kw_v, width=w, color=MUTED_SLATE, label="keywords")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=7.8)
    ax2.set_ylim(0, 128)
    ax2.set_ylabel("Kelengkapan Atribut (%)", fontsize=8.4)
    ax2.set_title("(c) Kelengkapan 4 Atribut Kunci", fontsize=9.3, fontweight="bold", color=NAVY, pad=10)
    ax2.grid(axis="y", linestyle=":", alpha=0.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper center", ncol=4, fontsize=6.9, frameon=True, facecolor="#FFFFFF", edgecolor=BORDER_SLATE, columnspacing=0.7)

    out = FIG_DIR / "fig6_generalisasi_4kampus.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.28)
    plt.close(fig)
    return out


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    configure_style()

    outputs = [
        generate_fig1_crisp_mlq(),
        generate_fig2_arsitektur_etl_nlp(),
        generate_fig3_audit_uim(),
        generate_fig4_rule_refinement(),
        generate_fig5_profiling_etl_fastapi(),
        generate_fig6_generalisasi_4kampus(),
    ]

    print(f"Berhasil menghasilkan {len(outputs)} gambar di: {FIG_DIR}")
    for path in outputs:
        with Image.open(path) as img:
            w_px, h_px = img.size
            dpi = img.info.get("dpi", (0, 0))
        size_kb = path.stat().st_size / 1024.0
        print(f" - {path.name:<34} | {w_px}x{h_px} px | DPI={dpi} | {size_kb:.2f} KB")


if __name__ == "__main__":
    main()
