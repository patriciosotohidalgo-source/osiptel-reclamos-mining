"""Choropleth maps of Peru by department (OSIPTEL PUNKU data).

Draws GeoJSON polygons with plain matplotlib (no geopandas needed).
OSIPTEL reports Lima and Callao as one region ("LIMA Y CALLAO"), so both
polygons receive the same value.
"""
import json
import os

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Polygon
from matplotlib.collections import PatchCollection
import matplotlib.patheffects as pe

HERE = os.path.dirname(os.path.abspath(__file__))
GEOJSON = os.path.join(HERE, "geo", "peru_departamental_simple.geojson")

SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#e3eefc", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
NO_DATA = "#d9d8d4"
MERGED = {"LIMA": "LIMA Y CALLAO", "CALLAO": "LIMA Y CALLAO"}
LAT_SCALE = 1 / np.cos(np.radians(9.5))  # equirectangular correction at Peru's mid-latitude


def load_departments(path=GEOJSON):
    """Return list of (department_name, [ring arrays]) from the GeoJSON."""
    with open(path, encoding="utf-8") as f:
        gj = json.load(f)
    out = []
    for feat in gj["features"]:
        name = feat["properties"]["NOMBDEP"]
        geom = feat["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        rings = [np.asarray(p[0]) for p in polys]  # outer ring of each polygon
        out.append((name, rings))
    return out


ACCENTED = {"ANCASH": "Áncash", "APURIMAC": "Apurímac", "HUANUCO": "Huánuco", "JUNIN": "Junín",
            "SAN MARTIN": "San Martín"}


def pretty(name):
    """'MADRE DE DIOS' -> 'Madre de Dios', 'HUANUCO' -> 'Huánuco'."""
    if name in ACCENTED:
        return ACCENTED[name]
    return " ".join(w.lower() if w in {"DE", "Y"} else w.capitalize() for w in name.split())


def save_map(fig, path):
    fig.savefig(path, dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.show()


def dep_key(name):
    return MERGED.get(name, name)


def choropleth(ax, values, title, cbar_label, fmt="{:.1f}", top_n=3, vmin=None, vmax=None, cmap=SEQ,
               labels=None, colorbar=True):
    """Fill each department by values[dep_key] and label some departments.

    labels: dep_keys to label (the ones the text cites); default = top_n highest plus the lowest.
    colorbar: False to skip the per-axis colorbar (e.g. small multiples sharing one bar).
    Returns the ScalarMappable so callers can draw a shared colorbar.
    """
    deps = load_departments()
    vals = pd.Series(values, dtype=float)
    norm = Normalize(vmin=vals.min() if vmin is None else vmin, vmax=vals.max() if vmax is None else vmax)
    patches, colors = [], []
    centroids = {}
    for name, rings in deps:
        v = vals.get(dep_key(name), np.nan)
        color = NO_DATA if np.isnan(v) else cmap(norm(v))
        biggest = max(rings, key=len)
        for ring in rings:
            patches.append(Polygon(ring, closed=True))
            colors.append(color)
        centroids[name] = biggest.mean(axis=0)
    pc = PatchCollection(patches, facecolors=colors, edgecolors=SURFACE, linewidths=0.8)
    ax.add_collection(pc)
    ax.autoscale_view()
    ax.set_aspect(LAT_SCALE)
    ax.set_axis_off()
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold", color=INK)

    # Direct labels (white halo), so the reading never depends on color alone.
    ranked = vals.dropna().sort_values(ascending=False)
    if labels is None:
        picks = list(dict.fromkeys(list(ranked.index[:top_n]) + list(ranked.index[-1:])))
    else:
        picks = [k for k in labels if k in ranked.index]
    for key in picks:
        name = "LIMA" if key == "LIMA Y CALLAO" else key
        x, y = centroids[name]
        label = "Lima y Callao" if key == "LIMA Y CALLAO" else pretty(key)
        ax.text(x, y, f"{label}\n{fmt.format(ranked[key])}", fontsize=7.5, color=INK, ha="center",
                va="center", fontweight="bold",
                path_effects=[pe.withStroke(linewidth=2.5, foreground=SURFACE)])
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    if colorbar:
        add_colorbar(ax.figure, sm, ax, cbar_label)
    return sm


def add_colorbar(fig, sm, axes, label, shrink=0.55):
    cb = fig.colorbar(sm, ax=axes, shrink=shrink, pad=0.01)
    cb.set_label(label, color=INK2, fontsize=8)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=7, colors=INK2)
    return cb


def department_metrics(con, year):
    """Per-department indicators for one year from the x_departamento_anio mart."""
    df = pd.read_sql_query(
        f"""SELECT * FROM x_departamento_anio WHERE anio = {int(year)}
            AND dep_key NOT IN ('NO IDENTIFICADO', 'OTROS DEPARTAMENTOS')""", con)
    fixed = df.internet_fijo.fillna(0) + df.tv_paga.fillna(0) + df.lineas_fijas.fillna(0)
    df["averias_x1000_accesos_fijos"] = 1000 * df.reclamos_averias / fixed.replace(0, np.nan)
    df["internet_fijo_x100_lineas_moviles"] = 100 * df.internet_fijo / df.lineas_moviles
    return df.set_index("dep_key")
