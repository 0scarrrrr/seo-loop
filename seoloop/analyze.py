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
        "sin_pagina": "Consultas que hoy recibe la portada (candidatas a página propia)",
        "mas20": "Consultas pasada la posición 20 con página propia (reforzar esa página)",
        "cobertura": "Las consultas cubren {p:.0%} de las impresiones (Google omite las anónimas): los totales y las páginas salen de la serie por página.",
        "sin_impr": "Páginas del sitemap sin impresiones", "no_idx": "Páginas no indexadas",
        "seg": "Por segmento", "ninguna": "_Ninguna._", "paginas": "Páginas con datos", "sitemap": "sitemap",
        "clics": "clics", "impr": "impresiones", "hoy": "hoy", "inspec": "indexación inspeccionada en",
        "poca": "Pocos datos: con estas cifras casi todo es ruido; no sacar conclusiones.",
        "sem": "Todo el sitio, semana a semana", "sem_cab": "| Semana que empieza | Impresiones | Clics | Posición |",
        "caida": "⚠ **Caída general**: la semana del {s} bajó un {p:.0%} en impresiones frente a la anterior. Mirar el sitio entero antes que las páginas sueltas.",
        "pol": "Política del repo", "pol_ok": "accionables hoy", "pol_no": "no accionables hoy", "mas": "y {n} más (ver hallazgos.json)",
    },
    "en": {
        "titulo": "Search Console · automatic summary", "umbrales": "Thresholds",
        "ctr": "First page with low CTR (rewrite title/description)",
        "fuera": "Impressions but off the first page (gain position: expand, link, improve)",
        "pos": "Queries at position 5–20 (expand the page)",
        "sin_pagina": "Queries currently landing on the home page (candidates for their own page)",
        "mas20": "Queries past position 20 that already have a page (strengthen that page)",
        "cobertura": "Queries cover {p:.0%} of impressions (Google omits anonymised ones): totals and pages come from the per-page series.",
        "sin_impr": "Sitemap pages with no impressions", "no_idx": "Pages not indexed",
        "seg": "By segment", "ninguna": "_None._", "paginas": "Pages with data", "sitemap": "sitemap",
        "clics": "clicks", "impr": "impressions", "hoy": "today", "inspec": "indexing inspected on",
        "poca": "Little data: at these volumes almost everything is noise; draw no conclusions.",
        "sem": "Whole site, week by week", "sem_cab": "| Week starting | Impressions | Clicks | Position |",
        "caida": "⚠ **Site-wide drop**: the week of {s} lost {p:.0%} of impressions against the one before. Look at the whole site before single pages.",
        "pol": "Repo policy", "pol_ok": "actionable today", "pol_no": "not actionable today", "mas": "and {n} more (see hallazgos.json)",
    },
}
POCOS_DATOS = 100  # impresiones totales por debajo de las cuales se avisa
PORTADA = re.compile(r"^/([a-z]{2}(-[a-zA-Z]{2})?/)?$")  # «/», «/es/», «/pt-br/»
DIAS_PARA_PODAR = 90  # sin este histórico, «sin impresiones» no justifica retirar nada
SEMANAS = 8
MIN_IMPR_CAIDA = 100  # con menos impresiones en la semana de partida, una caída es ruido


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


def por_pagina_diario(diario: list[dict], dias: int | None = 28) -> dict[str, dict]:
    """Como `por_pagina`, desde `paginas_diario.csv`, que sí incluye las búsquedas anónimas. `dias=None` = todo el histórico."""
    if dias and diario:
        corte = str(dt.date.fromisoformat(max(f["fecha"] for f in diario)) - dt.timedelta(days=dias - 1))
        diario = [f for f in diario if f["fecha"] >= corte]
    return por_pagina([{"page": f["pagina"], "clicks": int(f["clics"]), "impressions": int(f["impresiones"]),
                        "position": float(f["posicion"])} for f in diario])


def por_semanas(diario: list[dict], n: int = SEMANAS) -> list[dict]:
    """Totales del sitio en bloques de 7 días que acaban en el último día con datos. Solo bloques completos."""
    if not diario:
        return []
    fechas = [dt.date.fromisoformat(f["fecha"]) for f in diario]
    primero, ultimo = min(fechas), max(fechas)
    out = []
    for i in range(n - 1, -1, -1):
        fin = ultimo - dt.timedelta(days=7 * i)
        ini = fin - dt.timedelta(days=6)
        if ini < primero:
            continue
        sel = [f for f, d in zip(diario, fechas) if ini <= d <= fin]
        impr = sum(int(f["impresiones"]) for f in sel)
        out.append({"inicio": ini, "impresiones": impr, "clics": sum(int(f["clics"]) for f in sel),
                    "posicion": sum(float(f["posicion"]) * int(f["impresiones"]) for f in sel) / impr if impr else 0.0})
    return out


def caidas(semanas: list[dict]) -> list[tuple]:
    """(inicio de la semana, fracción perdida) cuando las impresiones bajan a menos de la mitad de la semana anterior."""
    return [(s["inicio"], 1 - s["impresiones"] / a["impresiones"]) for a, s in zip(semanas, semanas[1:])
            if a["impresiones"] >= MIN_IMPR_CAIDA and s["impresiones"] < a["impresiones"] / 2]


def paginas_podables(rutas_sitemap, diario) -> set:
    """Páginas sin una sola impresión en un histórico de al menos `DIAS_PARA_PODAR` días."""
    if not diario:
        return set()
    fechas = [dt.date.fromisoformat(f["fecha"]) for f in diario]
    if (max(fechas) - min(fechas)).days + 1 < DIAS_PARA_PODAR:
        return set()
    return set(sin_impresiones(rutas_sitemap, por_pagina_diario(diario, None)))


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


def _principal_por_consulta(filas):
    """La página que más se muestra para cada consulta (a igualdad, la mejor situada)."""
    mejor: dict[str, dict] = {}
    for f in filas:
        m = mejor.get(f["query"])
        if not m or (f["impressions"], -f["position"]) > (m["impressions"], -m["position"]):
            mejor[f["query"]] = f
    return mejor.values()


def sin_pagina(filas, u):
    """Consulta cuya página principal es una portada."""
    out = [f for f in _principal_por_consulta(filas)
           if f["impressions"] >= u["min_impr_pos"] and PORTADA.match(ruta(f["page"]))]
    return sorted(out, key=lambda f: -f["impressions"])


def posicion_mas_20(filas, u):
    """Consulta con página propia pero pasada la posición 20."""
    out = [f for f in _principal_por_consulta(filas)
           if f["impressions"] >= u["min_impr_pos"] and f["position"] > 20 and not PORTADA.match(ruta(f["page"]))]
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


def hallazgos(sitio: Sitio, filas, rutas_sitemap, indexacion, hoy: dt.date, diario: list[dict] | None = None) -> list[dict]:
    """Todos los hallazgos con la acción que implican y su estado según la política (formato estándar `hallazgos.json`)."""
    u, pag = sitio.umbrales, por_pagina_diario(diario) if diario else por_pagina(filas)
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
    for f in posicion_mas_20(filas, u):
        add("pos_mas_20", ruta(f["page"]), {k: f[k] for k in ("impressions", "clicks", "position")}, f["query"])
    podables = paginas_podables(rutas_sitemap, diario)
    for r in sin_impresiones(rutas_sitemap, pag):
        add("sin_impresiones" if r in podables else "sin_impresiones_reciente", r, {})
    for r, e in no_indexadas(indexacion):
        add("no_indexada", r, {"estado": e})
    return out


def resumen_md(sitio: Sitio, fecha: str, filas, rutas_sitemap, indexacion, inspeccionadas: int | None = None,
               diario: list[dict] | None = None) -> str:
    t, u = TEXTOS[sitio.idioma_informe], sitio.umbrales
    hoy = dt.date.fromisoformat(fecha)
    pag = por_pagina_diario(diario) if diario else por_pagina(filas)
    total_impr = sum(d["impressions"] for d in pag.values())
    H = hallazgos(sitio, filas, rutas_sitemap, indexacion, hoy, diario)

    def ev(tipo, ruta_):
        return politica.evaluar(sitio, tipo, ruta_, hoy)

    def m(tipo, ruta_):
        return politica.marca(ev(tipo, ruta_), hoy)

    L = [f"# {t['titulo']} ({fecha})", "",
         f"{t['umbrales']}: CTR ≥ {u['min_impr_ctr']} impr. y < {u['ctr_bajo']:.0%}; pos. 5–20 ≥ {u['min_impr_pos']} impr.", "",
         f"{t['paginas']}: {len(pag)} · {t['sitemap']}: {len(rutas_sitemap)} · {t['clics']}: "
         f"{sum(d['clicks'] for d in pag.values())} · {t['impr']}: {total_impr}", ""]
    if diario and total_impr:
        L += [t["cobertura"].format(p=min(1.0, sum(f["impressions"] for f in filas) / total_impr)), ""]
    if total_impr < POCOS_DATOS:
        L += [f"> {t['poca']}", ""]
    semanas = por_semanas(diario or [])
    if len(semanas) > 1:
        for ini, perdido in caidas(semanas):
            L += [t["caida"].format(s=ini, p=perdido), ""]
        L += [f"## {t['sem']}", t["sem_cab"], "|---|---|---|---|",
              *(f"| {s['inicio']} | {s['impresiones']} | {s['clics']} | {s['posicion']:.1f} |" for s in semanas), ""]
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
    sec(t["mas20"], [f"- «{f['query']}» → `{ruta(f['page'])}` · {f['impressions']} impr. · pos. {f['position']:.1f}{m('pos_mas_20', ruta(f['page']))}" for f in posicion_mas_20(filas, u)[:30]])
    sin = sin_impresiones(rutas_sitemap, pag)
    podables = paginas_podables(rutas_sitemap, diario)
    sec(f"{t['sin_impr']} ({len(sin)})", [f"- `{r}`{m('sin_impresiones' if r in podables else 'sin_impresiones_reciente', r)}" for r in sin[:30]] + ([f"- … {t['mas'].format(n=len(sin) - 30)}"] if len(sin) > 30 else []))
    nota = f" ({t['inspec']} {inspeccionadas})" if inspeccionadas is not None else ""
    noidx = no_indexadas(indexacion)
    sec(f"{t['no_idx']} ({len(noidx)}){nota}", [f"- `{r}` · {e}" for r, e in noidx[:30]] + ([f"- … {t['mas'].format(n=len(noidx) - 30)}"] if len(noidx) > 30 else []))
    if sitio.segmentos:
        seg = por_segmento(pag, sitio.segmentos)
        sec(t["seg"], [f"- **{n}** · {d['paginas']} p. · {d['clicks']} {t['clics']} · {d['impressions']} {t['impr']} · pos. {d['position']:.1f}" for n, d in seg.items()])
    return "\n".join(L)
