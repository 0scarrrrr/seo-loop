"""Mide un experimento: N días antes frente a N días después de un cambio, sobre `paginas_diario.csv`."""
from __future__ import annotations

import csv
import datetime as dt

from .config import UMBRALES


def ventana(filas, ruta, ini, fin):
    sel = [f for f in filas if f["pagina"] == ruta and ini <= dt.date.fromisoformat(f["fecha"]) <= fin]
    impr = sum(int(f["impresiones"]) for f in sel)
    clics = sum(int(f["clics"]) for f in sel)
    pos = sum(float(f["posicion"]) * int(f["impresiones"]) for f in sel) / impr if impr else 0.0
    return {"clics": clics, "impresiones": impr, "ctr": clics / impr if impr else 0.0, "posicion": pos}


def antes_despues(filas, ruta, cambio, dias=None, margen=None, min_impr=None):
    dias = dias or UMBRALES["dias_ventana"]
    margen = UMBRALES["margen_dias"] if margen is None else margen
    min_impr = min_impr or UMBRALES["min_impr_medir"]
    a = ventana(filas, ruta, cambio - dt.timedelta(days=dias), cambio - dt.timedelta(days=1))
    d = ventana(filas, ruta, cambio + dt.timedelta(days=margen), cambio + dt.timedelta(days=margen + dias - 1))
    return {"antes": a, "despues": d, "fiable": a["impresiones"] >= min_impr and d["impresiones"] >= min_impr}


def leer_csv(texto: str):
    return list(csv.DictReader(texto.splitlines()))
