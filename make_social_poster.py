#!/usr/bin/env python3
"""Overlay missing grid infrastructure onto a published grid2poster PNG.

The poster is reused as-is from the grid2poster gallery. Its map placement is
rebuilt from grid2poster's layout rule (EPSG:3857, region bounds plus
--padding, centred, fitted to the page), so points land on the right pixels.
On top go three layers of infrastructure still missing in OpenStreetMap:
unfinished transmission lines (Osmose), wind turbines and hydro power plants.

    python make_social_poster.py --poster south_asia_grid_aurora_grid_20260518_230448.png \
        --region ~/aimount/grid2poster/regions/south_asia.geojson

Needs geopandas, matplotlib and Pillow (the grid2poster venv has them all).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from PIL import Image

HERE = Path(__file__).resolve().parent
CRS = "EPSG:3857"

# Colors of the gap layers: kept off aurora_grid's line palette (cyan, green,
# violet, yellow) so they read as a separate layer.
C_UNFINISHED = "#FF3D6E"
C_WIND = "#F1F7FF"
C_HYDRO = "#FF9F1C"
C_TEXT = "#EAF4FF"
C_SUBTEXT = "#8FB7D8"
TEXT_COLORS = ((234, 244, 255), (143, 183, 216))


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--poster", type=Path, required=True, help="grid2poster PNG to draw on")
    p.add_argument("--region", type=Path, required=True, help="Boundary GeoJSON the poster was rendered with")
    p.add_argument("--padding", type=float, default=0.10, help="--padding the poster was rendered with")
    p.add_argument("--fade-bottom", type=float, default=0.28, help="Height of the poster's bottom fade")
    p.add_argument("--unfinished", type=Path, default=HERE / "data/osmose_unfinished_200kv_and_above.geojson")
    p.add_argument("--wind", type=Path, default=HERE / "data/missing-wind-turbines.geojson")
    p.add_argument("--hydro", type=Path, default=HERE / "data/missing-hydro-glohydrores.geojson")
    p.add_argument("--min-kv", type=float, default=200.0)
    p.add_argument("--output", type=Path, default=HERE / "posters/south_asia_missing_grid_aurora_grid.png")
    p.add_argument("--social-width", type=int, default=2160, help="Width of the 4:5 LinkedIn JPG")
    p.add_argument("--check", action="store_true", help="Also draw the region outline in red to check alignment")
    return p.parse_args()


def poster_extent(region: gpd.GeoDataFrame, width: int, height: int, padding: float) -> tuple[float, float, float, float]:
    """grid2poster's set_country_extent, without shifts."""
    minx, miny, maxx, maxy = region.total_bounds
    xspan = max(maxx - minx, 1.0) * (1 + padding)
    yspan = max(maxy - miny, 1.0) * (1 + padding)
    if xspan / yspan > width / height:
        yspan = xspan / (width / height)
    else:
        xspan = yspan * (width / height)
    xmid, ymid = (minx + maxx) / 2, (miny + maxy) / 2
    return xmid - xspan / 2, xmid + xspan / 2, ymid - yspan / 2, ymid + yspan / 2


def main() -> int:
    args = parse_args()
    poster = Image.open(args.poster).convert("RGBA")
    W, H = poster.size
    dpi = 300
    region = gpd.read_file(args.region).to_crs(CRS)
    x0, x1, y0, y1 = poster_extent(region, W, H, args.padding)

    area = region.dissolve().to_crs("EPSG:6933").buffer(20_000).to_crs("EPSG:4326").iloc[0]

    def inside(path: Path) -> gpd.GeoDataFrame:
        gdf = gpd.read_file(path)
        gdf = gdf[gdf.geometry.notna()].to_crs("EPSG:4326")
        return gdf[gdf.within(area)].to_crs(CRS)

    unfinished = inside(args.unfinished)
    unfinished = unfinished[unfinished["max_voltage_kv"].fillna(0) >= args.min_kv]
    wind = inside(args.wind)
    hydro = inside(args.hydro)
    hydro_gw = hydro["capacity_mw"].sum() / 1000.0
    print(f"In region: {len(unfinished)} unfinished lines ≥{args.min_kv:g} kV, "
          f"{len(wind)} wind turbines, {len(hydro)} hydro plants ({hydro_gw:.1f} GW)")

    # --- Map layer: transparent, same pixel grid as the poster ---------------
    fig = plt.figure(figsize=(W / dpi, H / dpi), dpi=dpi)
    fig.patch.set_alpha(0)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.axis("off")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)

    if args.check:
        region.boundary.plot(ax=ax, color="red", linewidth=0.6)

    ax.scatter(wind.geometry.x, wind.geometry.y, s=22, c=C_WIND, alpha=0.10, linewidths=0, zorder=3)
    ax.scatter(wind.geometry.x, wind.geometry.y, s=7, c=C_WIND, alpha=0.95, linewidths=0, zorder=3)

    cap = hydro["capacity_mw"].fillna(10).clip(lower=5)
    size = 14 + 230 * (cap / 1000.0) ** 0.5
    ax.scatter(hydro.geometry.x, hydro.geometry.y, s=size * 3.5, c=C_HYDRO, alpha=0.2, marker="D", linewidths=0, zorder=4)
    ax.scatter(hydro.geometry.x, hydro.geometry.y, s=size, c=C_HYDRO, alpha=0.95, marker="D",
               edgecolors="#07111F", linewidths=0.6, zorder=5)

    kv = unfinished["max_voltage_kv"].fillna(args.min_kv)
    base = 12 + 50 * ((kv - args.min_kv).clip(lower=0) / (765 - args.min_kv)).clip(upper=1)
    for mult, alpha in ((6, 0.05), (3, 0.12), (1.8, 0.25)):
        ax.scatter(unfinished.geometry.x, unfinished.geometry.y, s=base * mult, c=C_UNFINISHED,
                   alpha=alpha, linewidths=0, zorder=6)
    ax.scatter(unfinished.geometry.x, unfinished.geometry.y, s=base, c=C_UNFINISHED,
               edgecolors="white", linewidths=0.5, zorder=7)

    fig.canvas.draw()
    layer = np.asarray(fig.canvas.buffer_rgba()).copy()
    plt.close(fig)

    # Fade the layer like the poster's bottom gradient, so it sinks under the title.
    rows_from_bottom = (H - 1 - np.arange(H)) / H
    # Fully hidden behind the title block (bottom 9 %), then fading in up to the gradient top.
    title_top = 0.09
    fade = np.clip((rows_from_bottom - title_top) / max(args.fade_bottom - title_top, 1e-6), 0, 1)
    layer[..., 3] = (layer[..., 3] * fade[:, None]).astype(np.uint8)

    out = Image.alpha_composite(poster, Image.fromarray(layer, "RGBA"))

    # Keep the poster's title and subtitle on top of the overlay.
    src = np.asarray(poster.convert("RGB")).astype(int)
    text = np.zeros((H, W), bool)
    band = slice(int(H * 0.80), H)
    for color in TEXT_COLORS:
        text[band] |= np.abs(src[band] - np.array(color)).sum(-1) < 60
    merged = np.asarray(out).copy()
    merged[text] = np.asarray(poster)[text]
    out = Image.fromarray(merged, "RGBA")

    # --- Text layer: headline and legend in the empty sea areas --------------
    fig = plt.figure(figsize=(W / dpi, H / dpi), dpi=dpi)
    fig.patch.set_alpha(0)
    head = FontProperties(family="DejaVu Sans", weight="bold", size=30)
    sub = FontProperties(family="DejaVu Sans", size=13)
    leg = FontProperties(family="DejaVu Sans", size=12.5)
    small = FontProperties(family="DejaVu Sans", size=7)

    fig.text(0.035, 0.945, "WHAT'S STILL\nMISSING?", ha="left", va="top", color=C_TEXT,
             fontproperties=head, linespacing=1.05)
    fig.text(0.035, 0.835, "Gaps in South Asia's open grid map\nthat volunteers can close today",
             ha="left", va="top", color=C_SUBTEXT, fontproperties=sub, linespacing=1.35)

    handles = [
        Line2D([], [], ls="", marker="o", ms=12, mfc=C_UNFINISHED, mec="white", mew=0.8),
        Line2D([], [], ls="", marker="o", ms=5, mfc=C_WIND, mec="none"),
        Line2D([], [], ls="", marker="D", ms=10, mfc=C_HYDRO, mec="#07111F", mew=0.6),
    ]
    labels = [
        f"{len(unfinished):,} unfinished power lines ≥{args.min_kv:g} kV",
        f"{len(wind):,} wind turbines not yet mapped",
        f"{len(hydro):,} hydro plants not yet mapped ({hydro_gw:,.1f} GW)",
    ]
    lg = fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(0.705, 0.43), frameon=False,
                    prop=leg, labelcolor=C_TEXT, handletextpad=0.7, labelspacing=0.9,
                    title="MISSING IN OPENSTREETMAP", title_fontproperties=FontProperties(
                        family="DejaVu Sans", weight="bold", size=11))
    lg._legend_box.align = "left"
    lg.get_title().set_color(C_SUBTEXT)
    fig.text(0.712, 0.29, "Help close the gaps → mapyourgrid.org", ha="left", va="top",
             color=C_TEXT, fontproperties=FontProperties(family="DejaVu Sans", weight="bold", size=12.5))
    fig.text(0.985, 0.040,
             "Gaps: Osmose QA (unfinished lines), GloHydroRes (hydro), wind turbine detections",
             ha="right", va="bottom", color=C_SUBTEXT, alpha=0.85, fontproperties=small)

    map_only = out
    fig.canvas.draw()
    text_layer = Image.fromarray(np.asarray(fig.canvas.buffer_rgba()).copy(), "RGBA")
    plt.close(fig)
    out = Image.alpha_composite(out, text_layer)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    out.convert("RGB").save(args.output, optimize=True)

    jpg = args.output.with_name(args.output.stem + "_linkedin.jpg")
    linkedin_portrait(map_only, handles, labels, args.social_width).save(jpg, quality=92)
    print(f"Saved {args.output} and {jpg}")
    return 0


def linkedin_portrait(map_img: Image.Image, handles: list, labels: list[str], width: int) -> Image.Image:
    """4:5 portrait for the LinkedIn feed: headline, map with the poster title, legend."""
    W, H = map_img.size
    # The map plus the poster's own title block, without its credit line.
    crop = map_img.crop((int(W * 0.141), int(H * 0.045), int(W * 0.859), int(H * 0.966)))
    height = round(width * 5 / 4)
    dpi = 300
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor="#07111F")
    s = width / 2160  # font sizes are tuned for 2160 px wide

    top, bottom = 0.155, 0.135  # header and footer bands, as figure fractions
    map_h = 1 - top - bottom
    map_w = map_h * height / width * crop.width / crop.height
    ax = fig.add_axes(((1 - map_w) / 2, bottom, map_w, map_h))
    ax.imshow(crop.convert("RGB"), interpolation="lanczos")
    ax.axis("off")

    fig.text(0.5, 0.955, "WHAT'S STILL MISSING?", ha="center", va="top", color=C_TEXT,
             fontproperties=FontProperties(family="DejaVu Sans", weight="bold", size=25 * s))
    fig.text(0.5, 0.885, "Gaps in South Asia's open power grid map that volunteers can close today",
             ha="center", va="top", color=C_SUBTEXT, fontproperties=FontProperties(family="DejaVu Sans", size=10.5 * s))

    lg = fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.150), frameon=False,
                    prop=FontProperties(family="DejaVu Sans", size=10.5 * s), labelcolor=C_TEXT,
                    handletextpad=0.7, labelspacing=0.55)
    lg._legend_box.align = "left"
    fig.text(0.5, 0.040, "Help close the gaps → mapyourgrid.org", ha="center", va="center", color=C_TEXT,
             fontproperties=FontProperties(family="DejaVu Sans", weight="bold", size=11.5 * s))
    fig.text(0.5, 0.010,
             "© OpenStreetMap contributors · Osmose QA · GloHydroRes · wind turbine detections · "
             "MapYourGrid · Open Energy Transition · CC BY 4.0",
             ha="center", va="bottom", color=C_SUBTEXT, alpha=0.85,
             fontproperties=FontProperties(family="DejaVu Sans", size=5.6 * s))

    fig.canvas.draw()
    img = Image.fromarray(np.asarray(fig.canvas.buffer_rgba()).copy(), "RGBA").convert("RGB")
    plt.close(fig)
    return img


if __name__ == "__main__":
    raise SystemExit(main())
