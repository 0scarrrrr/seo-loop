"""Mide un experimento: N días antes frente a N días después de un cambio, sobre `paginas_diario.csv`."""
from __future__ import annotations

import csv
import datetime as dt

from .config import UMBRALES


MIN_IMPR_RESTO = 100


def ventana(filas, ruta, ini, fin):
    sel = [f for f in filas if f["pagina"] == ruta and ini <= dt.date.fromisoformat(f["fecha"]) <= fin]
    impr = sum(int(f["impresiones"]) for f in sel)
    clics = sum(int(f["clics"]) for f in sel)
    pos = sum(float(f["posicion"]) * int(f["impresiones"]) for f in sel) / impr if impr else 0.0
    return {"clics": clics, "impresiones": impr, "ctr": clics / impr if impr else 0.0, "posicion": pos}


def filtrar_consulta(filas, consulta):
    """Serie de una consulta (`consultas_diario.csv`), en cualquier página."""
    c = consulta.strip().lower()
    return [f for f in filas if f["consulta"].lower() == c]


def antes_despues(filas, ruta, cambio, dias=None, margen=None, min_impr=None, cobertura=None):
    dias = dias or UMBRALES["dias_ventana"]
    margen = UMBRALES["margen_dias"] if margen is None else margen
    min_impr = min_impr or UMBRALES["min_impr_medir"]
    # ruta "*" = en cualquier página. `cobertura` = filas que dicen hasta dónde llegan los datos.
    propias = [{**f, "pagina": ruta} for f in filas if ruta == "*" or f["pagina"] == ruta]
    a = ventana(propias, ruta, cambio - dt.timedelta(days=dias), cambio - dt.timedelta(days=1))
    d = ventana(propias, ruta, cambio + dt.timedelta(days=margen), cambio + dt.timedelta(days=margen + dias - 1))
    fechas = [dt.date.fromisoformat(f["fecha"]) for f in (cobertura or filas)]  # cobertura de los datos, de todo el sitio
    antes_ini, despues_fin = cambio - dt.timedelta(days=dias), cambio + dt.timedelta(days=margen + dias - 1)
    if not propias:
        estado = "sin_datos"
    elif not fechas or max(fechas) < despues_fin:
        estado = "aun_no"
    elif min(fechas) > antes_ini:
        estado = "sin_historico"
    elif not a["impresiones"]:
        estado = "sin_linea_base"
    elif a["impresiones"] < min_impr or d["impresiones"] < min_impr:
        estado = "pocos_datos"
    else:
        estado = "ok"
    # El resto del sitio en las mismas ventanas: si cayó o subió parecido, el cambio de la página no lo explica.
    resto = [{**f, "pagina": "resto"} for f in filas if ruta != "*" and f["pagina"] != ruta]
    ra = ventana(resto, "resto", cambio - dt.timedelta(days=dias), cambio - dt.timedelta(days=1))
    rd = ventana(resto, "resto", cambio + dt.timedelta(days=margen), cambio + dt.timedelta(days=margen + dias - 1))
    sitio_movido = ra["impresiones"] >= MIN_IMPR_RESTO and not 0.5 <= rd["impresiones"] / ra["impresiones"] <= 2
    return {"resto_antes": ra, "resto_despues": rd, "sitio_movido": sitio_movido, "antes": a, "despues": d, "fiable": estado == "ok", "estado": estado, "antes_ini": antes_ini,
            "despues_fin": despues_fin, "datos": (min(fechas), max(fechas)) if fechas else None}


def leer_csv(texto: str):
    return list(csv.DictReader(texto.splitlines()))
