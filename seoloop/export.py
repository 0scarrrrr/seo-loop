"""Descarga de Search Console (API oficial, cuenta de servicio de solo lectura) a un directorio de salida.

Salida: rendimiento_28d.json, paginas_diario.csv (se acumula entre ejecuciones), indexacion.json, resumen.md.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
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


def consulta(s, propiedad, inicio, fin, dims):
    filas, start = [], 0
    while True:
        r = s.post(f"{API}/webmasters/v3/sites/{quote(propiedad, safe='')}/searchAnalytics/query",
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
            r = s.post(f"{API}/v1/urlInspection/index:inspect", timeout=60,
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


def acumular_csv(ruta_csv: Path, diario: list[dict]) -> None:
    previo = {}
    if ruta_csv.exists():
        with ruta_csv.open() as fh:
            for f in csv.DictReader(fh):
                previo[(f["fecha"], f["pagina"])] = f
    for f in diario:
        p = urlparse(f["page"]).path
        previo[(f["date"], p)] = {"fecha": f["date"], "pagina": p, "clics": f["clicks"],
                                  "impresiones": f["impressions"], "posicion": round(f["position"], 2)}
    with ruta_csv.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fecha", "pagina", "clics", "impresiones", "posicion"])
        w.writeheader()
        w.writerows(sorted(previo.values(), key=lambda x: (x["fecha"], x["pagina"])))


def exportar(s, sitio: Sitio, salida: Path, desde: str | None, fin: dt.date, propiedad: str | None = None) -> None:
    propiedad = propiedad or sitio.propiedad
    salida.mkdir(parents=True, exist_ok=True)
    filas = consulta(s, propiedad, str(fin - dt.timedelta(days=27)), str(fin), ["query", "page"])
    (salida / "rendimiento_28d.json").write_text(json.dumps(filas, ensure_ascii=False, indent=0))
    diario = consulta(s, propiedad, desde or str(fin - dt.timedelta(days=DIAS_SERIE - 1)), str(fin), ["date", "page"])
    acumular_csv(salida / "paginas_diario.csv", diario)
    rutas = rutas_sitemap(sitio)
    elegidas = muestra(rutas, sitio.max_inspeccion)
    ix = inspeccionar(s, sitio, propiedad, elegidas)
    (salida / "indexacion.json").write_text(json.dumps(ix, ensure_ascii=False, indent=0))
    hoy = dt.date.today()
    serie = measure.leer_csv((salida / "paginas_diario.csv").read_text())
    (salida / "resumen.md").write_text(analyze.resumen_md(sitio, str(hoy), filas, rutas, ix, len(elegidas), serie))
    (salida / "hallazgos.json").write_text(json.dumps(analyze.hallazgos(sitio, filas, rutas, ix, hoy, serie), ensure_ascii=False, indent=0))
    print(f"OK {propiedad}: {len(filas)} filas, {len(rutas)} URLs del sitemap, {len(ix)} inspeccionadas.")
