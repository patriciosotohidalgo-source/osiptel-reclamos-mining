"""Generate report figures: solution architecture (Medallion on Databricks) and To-Be process flowchart.

Usage: python make_figures.py <output_dir>
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT.mkdir(parents=True, exist_ok=True)

INK = "#1D2B36"
MUTED = "#5B6770"
COLORS = {
    "source": ("#EDEFF1", "#8A949C"),
    "bronze": ("#F3E1CF", "#B9773B"),
    "silver": ("#E6EBEF", "#7D8B96"),
    "gold": ("#F8EBC2", "#C49A18"),
    "model": ("#DCEAF5", "#0072B2"),
    "viz": ("#FBE0D2", "#D55E00"),
    "human": ("#E2F1EA", "#009E73"),
}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})


def box(ax, x, y, w, h, title, body, kind, title_size=9.5):
    face, edge = COLORS[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=face, ec=edge, lw=1.4))
    ax.text(x + w / 2, y + h - 0.16, title, ha="center", va="top", fontsize=title_size, weight="bold", color=INK)
    if body:
        ax.text(x + w / 2, y + h - 0.47, body, ha="center", va="top", fontsize=7.6, color=MUTED, linespacing=1.35)


def arrow(ax, p, q, color=INK, rad=0.0, label=None, label_offset=(0, 0.1)):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=11, lw=1.2, color=color,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2))
    if label:
        mx, my = (p[0] + q[0]) / 2 + label_offset[0], (p[1] + q[1]) / 2 + label_offset[1]
        ax.text(mx, my, label, ha="center", va="bottom", fontsize=7.6, color=MUTED, style="italic")


# ---------------- Figure: architecture ----------------

def architecture():
    fig, ax = plt.subplots(figsize=(11, 4.9))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 4.9)
    ax.axis("off")

    # Databricks boundary
    ax.add_patch(FancyBboxPatch((1.75, 0.25), 9.05, 4.3, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc="none", ec="#B0B8BF", lw=1.1, ls=(0, (4, 3))))
    ax.text(1.95, 4.38, "Databricks Free Edition · Unity Catalog (workspace.osiptel) · cómputo serverless",
            fontsize=8.3, color=MUTED, va="center")

    w, h, y = 1.55, 1.75, 2.15
    box(ax, 0.1, y, w, h, "Fuente", "Portal Punku\nOSIPTEL\n\nDataset 10.2\n(.xlsx, 27 MB)", "source")
    box(ax, 2.0, y, w, h, "Raw", "Volume\nraw\n\nArchivo tal cual\nse publica", "source")
    box(ax, 3.75, y, w, h, "Bronze", "Delta\n811 163 filas\n\nSin transformar\n+ auditoría", "bronze")
    box(ax, 5.5, y, w, h, "Silver", "Delta\n667 877 filas\n\nLimpio y\nhomologado", "silver")
    box(ax, 7.25, y, w, h, "Gold", "Delta\n148 707\ntransacciones\nponderadas", "gold")
    box(ax, 9.0, y, w + 0.1, h, "Consumo", "AI/BI Dashboard\n\n3 páginas\n+ filtros", "viz")

    for x0 in (1.65, 3.55, 5.3, 7.05, 8.8):
        arrow(ax, (x0, y + h / 2), (x0 + 0.35, y + h / 2))

    # model under gold
    box(ax, 6.55, 0.45, 2.95, 1.25, "Modelado (notebook 04)",
        "FP-Growth ponderado (pyfim)\nreglas · estabilidad · Apriori", "model", title_size=9)
    arrow(ax, (7.55, y), (7.55, 1.72))
    arrow(ax, (9.5, 1.08), (9.35, y), rad=0.3)

    steps = [(2.78, "CLI\nfs cp"), (4.53, "01 · pandas +\ncalamine → Spark"), (6.28, "02 · PySpark"),
             (8.3, "03 · PySpark"), (10.15, "05 · tablas\nde consumo")]
    for x, t in steps:
        ax.text(x, 1.98, t, ha="center", va="top", fontsize=7.2, color="#0072B2")

    ax.text(0.88, 1.75, "Carga periódica\n(NRIP mensual)", ha="center", va="top", fontsize=7.2, color=MUTED)
    ax.text(2.4, 0.95, "Versionado: GitHub + Git folders\nNotebooks en formato fuente (.py)",
            ha="left", va="center", fontsize=7.6, color=MUTED)
    fig.savefig(OUT / "fig_arquitectura.png", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------- Figure: To-Be flowchart ----------------

def to_be():
    fig, ax = plt.subplots(figsize=(11, 5.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 5.6)
    ax.axis("off")

    lanes = [(3.0, 2.5, "Pipeline\nautomatizado\n(Databricks)", "#F4F7FA"),
             (0.15, 2.75, "Supervisor\nOSIPTEL\n(DFI · DAPU\n· TRASU)", "#F3FAF6")]
    for y0, hh, label, fc in lanes:
        ax.add_patch(plt.Rectangle((0.1, y0), 10.8, hh, fc=fc, ec="#C9D1D7", lw=1))
        ax.add_patch(plt.Rectangle((0.1, y0), 1.25, hh, fc="#E3E8EC", ec="#C9D1D7", lw=1))
        ax.text(0.72, y0 + hh / 2, label, ha="center", va="center", fontsize=7.8, weight="bold", color=INK)

    w, h = 1.6, 1.1
    ty = 3.7
    top = [(1.6, "Inicio", "Actualización del\ndataset 10.2 en Punku", "source"),
           (3.45, "Ingesta", "Volume raw →\nBronze (Delta)", "bronze"),
           (5.3, "Preparación", "Limpieza y\nhomologación (Silver)", "silver"),
           (7.15, "Modelado", "Transacciones +\nFP-Growth ponderado", "model"),
           (9.0, "Publicación", "Tablas Gold y\ndashboard actualizados", "viz")]
    for x, t, b, k in top:
        box(ax, x, ty, w, h, t, b, k)
    for i in range(4):
        x = top[i][0] + w
        arrow(ax, (x, ty + h / 2), (x + 0.25, ty + h / 2))

    by = 1.15
    box(ax, 9.0, by, w, h, "Revisión", "KPIs y tendencia\n(Resumen ejecutivo)", "human")
    box(ax, 7.15, by, w, h, "Focalización", "Cruces empresa ×\ndepartamento críticos", "human")
    # decision diamond
    cx, cy = 5.85, by + h / 2
    ax.add_patch(Polygon([(cx, cy + 0.72), (cx + 0.95, cy), (cx, cy - 0.72), (cx - 0.95, cy)],
                         closed=True, fc="#FFF6DD", ec="#C49A18", lw=1.4))
    ax.text(cx, cy, "¿Regla estable\nlo explica?", ha="center", va="center", fontsize=7.8, weight="bold", color=INK)
    box(ax, 3.05, by, w + 0.15, h, "Acción", "Priorizar supervisión\ncon soporte, confianza\ny lift", "human")
    box(ax, 4.95, 0.22, 1.8, 0.62, "Monitorear", "", "human", title_size=8.5)
    ax.text(5.85, 0.4, "en el siguiente ciclo", ha="center", fontsize=7.2, color=MUTED)
    box(ax, 1.5, by + 0.15, 1.2, 0.8, "Fin", "", "human")

    arrow(ax, (9.8, ty), (9.8, by + h))
    arrow(ax, (9.0, by + h / 2), (8.75, by + h / 2))
    arrow(ax, (7.15, by + h / 2), (cx + 0.95, cy))
    arrow(ax, (cx - 0.95, cy), (3.05 + w + 0.15, cy), label="Sí", label_offset=(0, 0.14))
    arrow(ax, (cx, cy - 0.72), (cx, 0.84), label="No", label_offset=(0.18, -0.08))
    arrow(ax, (3.05, cy), (2.7, cy))
    ax.add_patch(FancyArrowPatch((6.75, 0.53), (10.55, 3.7), arrowstyle="-|>", mutation_scale=11, lw=1.0,
                                 color=MUTED, ls=(0, (3, 2)), connectionstyle="angle,angleA=0,angleB=90,rad=8"))
    ax.text(10.62, 2.2, "nuevo ciclo", rotation=90, ha="left", va="center", fontsize=7.2, color=MUTED, style="italic")
    fig.savefig(OUT / "fig_to_be.png", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


architecture()
to_be()
print("ok", sorted(p.name for p in OUT.glob("*.png")))
