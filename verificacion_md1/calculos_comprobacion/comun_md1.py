"""Entradas y utilidades numéricas reutilizadas en la comprobación MD-1."""

import csv
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
from zipfile import ZipFile

G = 9.80665
R = 287.05287
ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[1]
ARCHIVE = ROOT / "aerodinamica_13.zip"
CASE = "aerodinamica_13/casos/MD1_ih30/"
GEAR = WORKSPACE / "sizing_tren_aterrizaje/resultados/md1_final"
STABILITY = WORKSPACE / "estabilidad/campana_md1_final"


class Case:
    def __init__(self, archive):
        self.archive = archive
        self.digests = {}

    def data(self, name, *, root=False):
        member = ("aerodinamica_13/" if root else CASE) + name
        data = self.archive.read(member)
        self.digests[member] = sha256(data).hexdigest()
        return data

    def json(self, name, *, root=False):
        return json.loads(self.data(name, root=root))

    def plot(self, name):
        return self.json("plots/" + name + ".json")["panels"]


def atmosphere(altitude_m, delta_isa=0.):
    """ISA por tramos, presión del nivel barométrico y temperatura local."""
    h = max(0., altitude_m)
    t11 = 216.65
    if h <= 11000:
        tstd = 288.15 - .0065 * h
        p = 101325 * (tstd / 288.15) ** (G / (R * .0065))
    else:
        from math import exp
        tstd = t11
        p11 = 101325 * (t11 / 288.15) ** (G / (R * .0065))
        p = p11 * exp(-G * (h - 11000) / (R * t11))
    temperature = tstd + delta_isa
    return p / (R * temperature), sqrt(1.4 * R * temperature), temperature


def trapz(xs, ys):
    return sum((b-a)*(u+v)*.5 for a,b,u,v in zip(xs, xs[1:], ys, ys[1:]))


def interp(xs, ys, x):
    from bisect import bisect_left
    if len(xs) != len(ys) or len(xs) < 2 or not xs[0] <= x <= xs[-1]:
        raise ValueError(f"Interpolación fuera de dominio: {x}, [{xs[0]}, {xs[-1]}]")
    i = bisect_left(xs, x)
    if i == 0 or xs[i] == x:
        return ys[i]
    blend = (x - xs[i-1]) / (xs[i] - xs[i-1])
    return ys[i-1] + blend * (ys[i] - ys[i-1])


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        fieldnames = list(dict.fromkeys(key for row in rows for key in row))
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                    encoding="utf-8")
