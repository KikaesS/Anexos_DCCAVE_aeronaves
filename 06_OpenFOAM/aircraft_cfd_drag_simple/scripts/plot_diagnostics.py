"""Plot the cruise diagnostics from the saved tables using only Python."""
import argparse
import csv
from html import escape
import json
import math
from pathlib import Path

from analyze import reference_drag


COLORS = ("#126c9b", "#a74c18", "#236f58", "#7543a2", "#93515b")


def chart(path, title, x_label, y_label, series, invert_y=False):
    width, height = 850, 480
    x0, x1, y0, y1 = 85, 640, 55, 408
    values = [point for _, points, _ in series for point in points]
    if not values:
        return
    xs, ys = zip(*values)
    lo, hi = min(xs), max(xs)
    low, high = min(ys), max(ys)
    if lo == hi:
        lo, hi = lo-1, hi+1
    span = high-low or 1
    low, high = low-0.05*span, high+0.05*span

    def sx(x):
        return x0 + (x-lo)/(hi-lo)*(x1-x0)

    def sy(y):
        f = (y-low)/(high-low)
        return y0+f*(y1-y0) if invert_y else y1-f*(y1-y0)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="sans-serif" font-size="13" fill="#233246">',
        f'<text x="{x0}" y="29" font-size="20">{escape(title)}</text>',
    ]
    for i in range(6):
        x, y = lo+i*(hi-lo)/5, low+i*(high-low)/5
        xx, yy = sx(x), sy(y)
        svg.extend([
            f'<path d="M{xx:.1f} {y0}V{y1} M{x0} {yy:.1f}H{x1}" stroke="#dde4eb" fill="none"/>',
            f'<text x="{xx:.1f}" y="{y1+20}" text-anchor="middle">{x:.3g}</text>',
            f'<text x="{x0-10}" y="{yy+4:.1f}" text-anchor="end">{y:.3g}</text>',
        ])
    svg.extend([
        f'<rect x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" fill="none" stroke="#708398"/>',
        f'<text x="{(x0+x1)/2}" y="{y1+47}" text-anchor="middle">{escape(x_label)}</text>',
        f'<text transform="translate(21 {(y0+y1)/2}) rotate(-90)" text-anchor="middle">{escape(y_label)}</text>',
    ])
    for i, (label, points, dashed) in enumerate(series):
        if not points:
            continue
        color = COLORS[(i//2 if invert_y else i) % len(COLORS)]
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        coords = " ".join(f"{sx(x):.2f},{sy(y):.2f}" for x, y in points)
        if len(points) == 1:
            x, y = points[0]
            svg.append(f'<circle cx="{sx(x):.2f}" cy="{sy(y):.2f}" r="5" fill="{color}"/>')
        else:
            svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2"{dash}/>')
        legend_y = y0+12+i*20
        svg.append(f'<path d="M{x1+17} {legend_y}h21" stroke="{color}" stroke-width="2"{dash}/>')
        svg.append(f'<text x="{x1+44}" y="{legend_y+5}">{escape(label)}</text>')
    svg.extend(["</g>", "</svg>"])
    path.write_text("\n".join(svg)+"\n", encoding="utf-8")


def rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def plots(result):
    residuals = rows(result/"residuals.csv")
    fields = ("p", "Ux", "h", "k", "omega")
    series = []
    for field in fields:
        values = [(float(r["iteration"]), math.log10(float(r[f"{field}_initial"]))) for r in residuals
                  if r.get(f"{field}_initial") and float(r[f"{field}_initial"]) > 0]
        series.append((field, values, False))
    chart(result/"residuals.svg", "Residuales iniciales de las ecuaciones", "Iteración SIMPLE",
          "log₁₀ del residual", series)

    if (result/"wing_cp.csv").is_file():
        cp = rows(result/"wing_cp.csv")
        series = []
        for y in sorted({float(r["y_m"]) for r in cp}):
            for side, name in (("upper", "extradós"), ("lower", "intradós")):
                points = sorted((float(r["x_over_chord"]), float(r["Cp"])) for r in cp
                                if r["side"] == side and float(r["y_m"]) == y)
                series.append((f"{y:g} m · {name}", points, side == "lower"))
        chart(result/"wing_cp.svg", "Presión sobre el ala exterior", "x / cuerda local", "Cp", series, invert_y=True)

    comparisons = rows(result/"comparisons.csv")
    if comparisons:
        summary = json.loads((result/"summary.json").read_text(encoding="utf-8"))
        area = float(comparisons[0]["CFD_area_m2"])
        mach = float(comparisons[0]["Mach"])
        curves = {}
        for i in range(20, 71):
            cl = i/100
            for row in reference_drag(mach, cl, area):
                curves.setdefault((row["source"], row["variant"]), []).append((cl, row["reference_CD"]))
        series = [(f'{name} · {"limpia" if var == "base" else "con onda"}', curve, var != "base")
                  for (name, var), curve in curves.items()]
        series.append(("CFD", [(summary["last"]["Cl"], summary["last"]["Cd"])], False))
        chart(result/"reference_drag.svg", "Resistencia frente a las polares del B748",
              f"CL con Sref de {area:g} m²", f"CD con Sref de {area:g} m²", series)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    plots(parser.parse_args().results)
