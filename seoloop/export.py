"""Descarga de Search Console (API oficial, cuenta de servicio de solo lectura) a un directorio de salida.

Salida: rendimiento_28d.json, paginas_diario.csv (se acumula entre ejecuciones), indexacion.json, resumen.md.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlparse

from . import analyze, measure
from .config import Sitio

API = "https://searchconsole.googleapis.com"
DIAS_SERIE = 120  # histórico mínimo por descarga: `measure` necesita los días anteriores al cambio
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"


def sesion(info_json: str | None = None):
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account
    info = json.loads(info_json or os.environ["GSC_SERVICE_ACCOUNT_JSON"])
    return AuthorizedSession(service_account.Credentials.from_service_account_info(info, scopes=[SCOPE]))


ESPERAS = (2, 8, 30)  # segundos entre reintentos
REINTENTABLES = (429, 500, 502, 503, 504)


def publicar(s, url, **kw):
    """POST con reintentos ante fallos pasajeros (cuota por minuto, errores 5xx, red)."""
    for espera in (*ESPERAS, None):
        try:
            r = s.post(url, timeout=60, **kw)
        except OSError:
            if espera is None:
                raise
        else:
            if r.status_code not in REINTENTABLES or espera is None:
                return r
        time.sleep(espera)


def consulta(s, propiedad, inicio, fin, dims):
    filas, start = [], 0
    while True:
        r = publicar(s, f"{API}/webmasters/v3/sites/{quote(propiedad, safe='')}/searchAnalytics/query",
                   json={"startDate": inicio, "endDate": fin, "dimensions": dims, "rowLimit": 25000, "startRow": start})
        r.raise_for_status()
        lote = r.json().get("rows", [])
        filas += [dict(zip(dims, x["keys"]), clicks=x["clicks"], impressions=x["impressions"],
                       ctr=x["ctr"], position=x["position"]) for x in lote]
        if len(lote) < 25000:
            return filas
        start += 25000


def _locs(url: str) -> list[str]:
    req = urllib.request.Request(url, headers={"User-Agent": "seoloop/0.1 (+https://github.com/0scarrrrr/seo-loop)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.read().decode())


def rutas_sitemap(sitio: Sitio, max_hijos: int = 50) -> list[str]:
    """Rutas del sitemap; si es un índice (sus <loc> son otros .xml) sigue hasta `max_hijos` sitemaps hijos."""
    locs = _locs(sitio.dominio + sitio.sitemap)
    if locs and all(u.endswith(".xml") for u in locs):
        locs = [u for hijo in locs[:max_hijos] for u in _locs(hijo)]
    return sorted({urlparse(u).path or "/" for u in locs})


def muestra(rutas: list[str], n: int) -> list[str]:
    """Muestra repartida de forma uniforme y estable (misma entrada → misma muestra)."""
    if len(rutas) <= n:
        return rutas
    paso = len(rutas) / n
    return [rutas[int(i * paso)] for i in range(n)]


def inspeccionar(s, sitio: Sitio, propiedad, rutas, hilos=8):
    """URL Inspection API (cuota 2.000/día y 600/min por propiedad)."""
    def una(r_):
        try:
            r = publicar(s, f"{API}/v1/urlInspection/index:inspect",
                         json={"inspectionUrl": sitio.dominio + r_, "siteUrl": propiedad})
        except OSError as e:
            print(f"Sin inspeccionar {r_}: {type(e).__name__}", flush=True)
            return r_, None
        if r.status_code != 200:
            print(f"Sin inspeccionar {r_}: HTTP {r.status_code}", flush=True)
            return r_, None
        ix = r.json().get("inspectionResult", {}).get("indexStatusResult", {})
        return r_, {"veredicto": ix.get("verdict"), "estado": ix.get("coverageState"), "ultimo_rastreo": ix.get("lastCrawlTime")}

    with ThreadPoolExecutor(max_workers=hilos) as g:
        return {r_: d for r_, d in g.map(una, rutas) if d}


def acumular_csv(ruta_csv: Path, diario: list[dict], consultas: bool = False) -> None:
    """Acumula la serie diaria por página (o por consulta y página). Variantes de una URL con la misma ruta
    (www, http, #ancla) se suman; lo descargado ahora sustituye a lo que hubiera de esa fecha y ruta."""
    claves = ["fecha", "consulta", "pagina"] if consultas else ["fecha", "pagina"]
    previo = {}
    if ruta_csv.exists():
        with ruta_csv.open(encoding="utf-8") as fh:
            for f in csv.DictReader(fh):
                previo[tuple(f[k] for k in claves)] = f
    nuevo: dict = {}
    for f in diario:
        fila = {"fecha": f["date"], "pagina": urlparse(f["page"]).path or "/"}
        if consultas:
            fila["consulta"] = f["query"]
        k = tuple(fila[c] for c in claves)
        a = nuevo.setdefault(k, {**fila, "clics": 0, "impresiones": 0, "pos_x_impr": 0.0})
        a["clics"] += f["clicks"]
        a["impresiones"] += f["impressions"]
        a["pos_x_impr"] += f["position"] * f["impressions"]
    for k, a in nuevo.items():
        pos = a.pop("pos_x_impr")
        a["posicion"] = round(pos / a["impresiones"], 2) if a["impresiones"] else 0.0
        previo[k] = a
    with ruta_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=claves + ["clics", "impresiones", "posicion"])
        w.writeheader()
        w.writerows(sorted(previo.values(), key=lambda x: tuple(x[c] for c in claves)))


def exportar(s, sitio: Sitio, salida: Path, desde: str | None, fin: dt.date, propiedad: str | None = None) -> None:
    propiedad = propiedad or sitio.propiedad
    salida.mkdir(parents=True, exist_ok=True)
    filas = consulta(s, propiedad, str(fin - dt.timedelta(days=27)), str(fin), ["query", "page"])
    (salida / "rendimiento_28d.json").write_text(json.dumps(filas, ensure_ascii=False, indent=0))
    inicio = desde or str(fin - dt.timedelta(days=DIAS_SERIE - 1))
    acumular_csv(salida / "paginas_diario.csv", consulta(s, propiedad, inicio, str(fin), ["date", "page"]))
    acumular_csv(salida / "consultas_diario.csv", consulta(s, propiedad, inicio, str(fin), ["date", "query", "page"]), consultas=True)
    rutas = rutas_sitemap(sitio)
    elegidas = muestra(rutas, sitio.max_inspeccion)
    ix = inspeccionar(s, sitio, propiedad, elegidas)
    fallidas = len(elegidas) - len(ix)
    if ix or not elegidas:  # si fallan todas, se conserva la inspección anterior
        (salida / "indexacion.json").write_text(json.dumps(ix, ensure_ascii=False, indent=0))
    hoy = dt.date.today()
    serie = measure.leer_csv((salida / "paginas_diario.csv").read_text())
    md = analyze.resumen_md(sitio, str(hoy), filas, rutas, ix, len(ix), serie)
    if fallidas:
        titulo, resto = md.split("\n", 1)
        md = f"{titulo}\n\n> ⚠ Inspección de indexación fallida en {fallidas} de {len(elegidas)} URLs: «no indexadas» está incompleto.\n{resto}"
    (salida / "resumen.md").write_text(md)
    (salida / "hallazgos.json").write_text(json.dumps(analyze.hallazgos(sitio, filas, rutas, ix, hoy, serie), ensure_ascii=False, indent=0))
    print(f"OK {propiedad}: {len(filas)} filas, {len(rutas)} URLs del sitemap, {len(ix)} inspeccionadas.")
