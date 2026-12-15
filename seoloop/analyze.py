"""Datos de Search Console → resumen con las reglas de poda y mejora. Funciones puras, sin red.

Fila de rendimiento: {"query", "page", "clicks", "impressions", "ctr", "position"} (la API da ctr 0-1).
"""
from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from urllib.parse import urlparse

from . import politica
from .config import Sitio

TEXTOS = {
    "es": {
        "titulo": "Search Console · resumen automático", "umbrales": "Umbrales",
        "ctr": "Primera página con CTR bajo (reescribir title/description)",
        "fuera": "Con impresiones pero fuera de la primera página (ganar posición: ampliar, enlazar, mejorar)",
        "pos": "Consultas en posición 5–20 (ampliar la página)",
        "sin_pagina": "Consultas sin página propia (candidatas a crear)",
        "sin_impr": "Páginas del sitemap sin impresiones", "no_idx": "Páginas no indexadas",
        "seg": "Por segmento", "ninguna": "_Ninguna._", "paginas": "Páginas con datos", "sitemap": "sitemap",
        "clics": "clics", "impr": "impresiones", "hoy": "hoy", "inspec": "indexación inspeccionada en",
        "poca": "Pocos datos: con estas cifras casi todo es ruido; no sacar conclusiones.",
        "pol": "Política del repo", "pol_ok": "accionables hoy", "pol_no": "no accionables hoy", "mas": "y {n} más (ver hallazgos.json)",
    },
    "en": {
        "titulo": "Search Console · automatic summary", "umbrales": "Thresholds",
        "ctr": "First page with low CTR (rewrite title/description)",
        "fuera": "Impressions but off the first page (gain position: expand, link, improve)",
        "pos": "Queries at position 5–20 (expand the page)",
        "sin_pagina": "Queries without their own page (candidates to create)",
        "sin_impr": "Sitemap pages with no impressions", "no_idx": "Pages not indexed",
        "seg": "By segment", "ninguna": "_None._", "paginas": "Pages with data", "sitemap": "sitemap",
        "clics": "clicks", "impr": "impressions", "hoy": "today", "inspec": "indexing inspected on",
        "poca": "Little data: at these volumes almost everything is noise; draw no conclusions.",
        "pol": "Repo policy", "pol_ok": "actionable today", "pol_no": "not actionable today", "mas": "and {n} more (see hallazgos.json)",
    },
}
POCOS_DATOS = 100  # impresiones totales por debajo de las cuales se avisa


def ruta(url: str) -> str:
    return urlparse(url).path or "/"


def por_pagina(filas: list[dict]) -> dict[str, dict]:
    acc: dict[str, dict] = defaultdict(lambda: {"clicks": 0, "impressions": 0, "pos_x_impr": 0.0})
    for f in filas:
        a = acc[ruta(f["page"])]
        a["clicks"] += f["clicks"]
        a["impressions"] += f["impressions"]
        a["pos_x_impr"] += f["position"] * f["impressions"]
    return {r: {"clicks": a["clicks"], "impressions": a["impressions"],
                "ctr": a["clicks"] / a["impressions"] if a["impressions"] else 0.0,
                "position": a["pos_x_impr"] / a["impressions"] if a["impressions"] else 0.0}
            for r, a in acc.items()}


def ctr_bajo(pag, u):
    out = [(r, d) for r, d in pag.items() if d["impressions"] >= u["min_impr_ctr"]
           and d["ctr"] < u["ctr_bajo"] and d["position"] <= u["pos_max_ctr"]]
    return sorted(out, key=lambda x: -x[1]["impressions"])


def fuera_primera(pag, u):
    out = [(r, d) for r, d in pag.items() if d["impressions"] >= u["min_impr_ctr"]
           and d["ctr"] < u["ctr_bajo"] and d["position"] > u["pos_max_ctr"]]
    return sorted(out, key=lambda x: -x[1]["impressions"])


def posicion_5_20(filas, u):
    out = [f for f in filas if 5 <= f["position"] <= 20 and f["impressions"] >= u["min_impr_pos"]]
    return sorted(out, key=lambda f: -f["impressions"])


def sin_pagina(filas, u):
    """Consulta cuya mejor página es la portada o está pasada la posición 20."""
    mejor: dict[str, dict] = {}
    for f in filas:
        if f["query"] not in mejor or f["position"] < mejor[f["query"]]["position"]:
            mejor[f["query"]] = f
    out = [f for f in mejor.values()
           if f["impressions"] >= u["min_impr_pos"] and (ruta(f["page"]) == "/" or f["position"] > 20)]
    return sorted(out, key=lambda f: -f["impressions"])


def sin_impresiones(rutas_sitemap, pag):
    return sorted(r for r in rutas_sitemap if pag.get(r, {}).get("impressions", 0) == 0)


def no_indexadas(indexacion):
    return sorted((r, d.get("estado", "")) for r, d in indexacion.items() if d.get("veredicto") != "PASS")


def por_segmento(pag: dict, segmentos: dict[str, str]) -> dict[str, dict]:
    """Suma de cada segmento (regex sobre la ruta). Una página cuenta en cada segmento que case."""
    out = {}
    for nombre, patron in segmentos.items():
        rx = re.compile(patron)
        sel = [d for r, d in pag.items() if rx.search(r)]
        impr = sum(d["impressions"] for d in sel)
        out[nombre] = {"paginas": len(sel), "clicks": sum(d["clicks"] for d in sel), "impressions": impr,
                       "position": sum(d["position"] * d["impressions"] for d in sel) / impr if impr else 0.0}
    return out


def hallazgos(sitio: Sitio, filas, rutas_sitemap, indexacion, hoy: dt.date) -> list[dict]:
    """Todos los hallazgos con la acción que implican y su estado según la política (formato estándar `hallazgos.json`)."""
    u, pag = sitio.umbrales, por_pagina(filas)
    out = []

    def add(tipo, ruta_, datos, consulta=None):
        out.append({"tipo": tipo, "ruta": ruta_, "consulta": consulta, "datos": datos, **politica.evaluar(sitio, tipo, ruta_, hoy)})

    for r, d in ctr_bajo(pag, u):
        add("ctr_bajo", r, d)
    for r, d in fuera_primera(pag, u):
        add("fuera_primera", r, d)
    for f in posicion_5_20(filas, u):
        add("pos_5_20", ruta(f["page"]), {k: f[k] for k in ("impressions", "clicks", "position")}, f["query"])
    for f in sin_pagina(filas, u):
        add("sin_pagina", ruta(f["page"]), {k: f[k] for k in ("impressions", "clicks", "position")}, f["query"])
    for r in sin_impresiones(rutas_sitemap, pag):
        add("sin_impresiones", r, {})
    for r, e in no_indexadas(indexacion):
        add("no_indexada", r, {"estado": e})
    return out


def resumen_md(sitio: Sitio, fecha: str, filas, rutas_sitemap, indexacion, inspeccionadas: int | None = None) -> str:
    t, u = TEXTOS[sitio.idioma_informe], sitio.umbrales
    hoy = dt.date.fromisoformat(fecha)
    pag = por_pagina(filas)
    total_impr = sum(d["impressions"] for d in pag.values())
    H = hallazgos(sitio, filas, rutas_sitemap, indexacion, hoy)

    def ev(tipo, ruta_):
        return politica.evaluar(sitio, tipo, ruta_, hoy)

    def m(tipo, ruta_):
        return politica.marca(ev(tipo, ruta_), hoy)

    L = [f"# {t['titulo']} ({fecha})", "",
         f"{t['umbrales']}: CTR ≥ {u['min_impr_ctr']} impr. y < {u['ctr_bajo']:.0%}; pos. 5–20 ≥ {u['min_impr_pos']} impr.", "",
         f"{t['paginas']}: {len(pag)} · {t['sitemap']}: {len(rutas_sitemap)} · {t['clics']}: "
         f"{sum(d['clicks'] for d in pag.values())} · {t['impr']}: {total_impr}", ""]
    if total_impr < POCOS_DATOS:
        L += [f"> {t['poca']}", ""]
    if sitio.politica:
        # Por acción y estado, sin contar los diagnósticos: un sitio con miles de páginas sin impresiones no debe tapar lo demás.
        cuenta: dict = defaultdict(lambda: defaultdict(int))
        for h in H:
            if h["accion"]:
                cuenta[h["accion"]][h["estado"]] += 1
        partes = [f"`{a}`: " + ", ".join(f"{n} {e}" for e, n in sorted(es.items())) for a, es in sorted(cuenta.items())]
        L += [f"**{t['pol']}** (`seoloop politica`): " + ("; ".join(partes) or t["ninguna"].strip("_")), ""]

    def sec(titulo, filas_md):
        L.extend([f"## {titulo}", *(filas_md or [t["ninguna"]]), ""])

    sec(t["ctr"], [f"- `{r}` · {d['impressions']} impr. · CTR {d['ctr']:.1%} · pos. {d['position']:.1f}{m('ctr_bajo', r)}" for r, d in ctr_bajo(pag, u)[:20]])
    sec(t["fuera"], [f"- `{r}` · {d['impressions']} impr. · pos. {d['position']:.1f}{m('fuera_primera', r)}" for r, d in fuera_primera(pag, u)[:20]])
    sec(t["pos"], [f"- «{f['query']}» → `{ruta(f['page'])}` · {f['impressions']} impr. · pos. {f['position']:.1f}{m('pos_5_20', ruta(f['page']))}" for f in posicion_5_20(filas, u)[:30]])
    sec(t["sin_pagina"], [f"- «{f['query']}» · {f['impressions']} impr. · pos. {f['position']:.1f} · {t['hoy']}: `{ruta(f['page'])}`{m('sin_pagina', ruta(f['page']))}" for f in sin_pagina(filas, u)[:30]])
    sin = sin_impresiones(rutas_sitemap, pag)
    sec(f"{t['sin_impr']} ({len(sin)})", [f"- `{r}`{m('sin_impresiones', r)}" for r in sin[:30]] + ([f"- … {t['mas'].format(n=len(sin) - 30)}"] if len(sin) > 30 else []))
    nota = f" ({t['inspec']} {inspeccionadas})" if inspeccionadas is not None else ""
    noidx = no_indexadas(indexacion)
    sec(f"{t['no_idx']} ({len(noidx)}){nota}", [f"- `{r}` · {e}" for r, e in noidx[:30]] + ([f"- … {t['mas'].format(n=len(noidx) - 30)}"] if len(noidx) > 30 else []))
    if sitio.segmentos:
        seg = por_segmento(pag, sitio.segmentos)
        sec(t["seg"], [f"- **{n}** · {d['paginas']} p. · {d['clicks']} {t['clics']} · {d['impressions']} {t['impr']} · pos. {d['position']:.1f}" for n, d in seg.items()])
    return "\n".join(L)
