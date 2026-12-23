"""Registro de cambios estándar (`seo/cambios.jsonl`): una línea JSON por cambio con efecto SEO.

{"fecha":"2026-11-30","paginas":["/","/es/*"],"accion":"cambiar_snippet","nota":"…","ref":"REGISTRO 2026-11-30"}

`paginas` vacío o ausente = todo el sitio. Una ruta que acaba en `*` es un prefijo. `"alcance": "desconocido"` (lo pone el
importador cuando el registro antiguo no nombra rutas) cuenta como posible confusor pero el aviso lo dice. Sirve para avisar de «confusores»
cuando se mide un experimento: otro cambio en la misma página (o en todo el sitio) dentro de la ventana.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from .config import ACCIONES, ACCIONES_SOLO_REGISTRO


def cargar(ruta: Path, estricto: bool = True) -> list[dict]:
    """Con `estricto=False` una acción fuera del vocabulario no impide medir; `seoloop validar` sí la rechaza."""
    if not ruta.exists():
        return []
    out = []
    for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip():
            continue
        c = json.loads(linea)
        dt.date.fromisoformat(c["fecha"])
        if estricto and c.get("accion") and c["accion"] not in (*ACCIONES, *ACCIONES_SOLO_REGISTRO):
            raise ValueError(f"{ruta}:{n}: acción desconocida «{c['accion']}»")
        out.append(c)
    return out


def afecta(cambio: dict, ruta: str) -> bool:
    paginas = cambio.get("paginas") or []
    if not paginas:
        return True
    return any(ruta.startswith(p[:-1]) if p.endswith("*") else ruta == p for p in paginas)


def el_medido(cambios: list[dict], ruta: str, fecha: dt.date, ref: str | None = None) -> dict | None:
    """La entrada que se está midiendo. Con `ref` (texto de su `ref` o `nota`) o, si no, solo cuando no hay duda."""
    c = [x for x in cambios if dt.date.fromisoformat(x["fecha"]) == fecha and x.get("paginas") and (ruta == "*" or afecta(x, ruta))]
    if ref:
        c = [x for x in c if ref.lower() in f"{x.get('ref', '')} {x.get('nota', '')}".lower()]
    return c[0] if len(c) == 1 else None


def confusores(cambios: list[dict], ruta: str, fecha: dt.date, dias: int, margen: int, ref: str | None = None) -> list[dict]:
    """Cambios que pueden contaminar la medición de `ruta` (cambio en `fecha`): dentro de la ventana, de esa página o de todo el sitio.

    Solo se descarta el propio cambio medido; otro cambio del mismo día en la misma página sí cuenta.
    """
    ini, fin = fecha - dt.timedelta(days=dias), fecha + dt.timedelta(days=margen + dias - 1)
    propio = el_medido(cambios, ruta, fecha, ref)
    out = []
    for c in cambios:
        f = dt.date.fromisoformat(c["fecha"])
        if not (ini <= f <= fin) or not (ruta == "*" or afecta(c, ruta)) or c is propio:
            continue
        out.append(c)
    return sorted(out, key=lambda c: c["fecha"])


# --- Importación única de los registros que los repos ya tenían (después se añade en el formato estándar) ---

def desde_registro_h2(texto: str) -> list[dict]:
    """Formato de asistencia: «## AAAA-MM-DD · TXX · título» y una línea «- Páginas: …» (rutas entre `…` si las hay)."""
    out = []
    for bloque in re.split(r"(?m)^## ", texto)[1:]:
        m = re.match(r"(\d{4}-\d{2}-\d{2}) · ([^·\n]+) · ([^\n]+)", bloque)
        if not m:
            continue
        linea = re.search(r"(?m)^- Páginas:.*", bloque)
        paginas = re.findall(r"`(/[^`]*)`", linea.group(0)) if linea else []
        c = {"fecha": m[1], "paginas": paginas, "nota": f"{m[2].strip()} · {m[3].strip()}"[:200], "ref": "REGISTRO"}
        if not paginas:
            c["alcance"] = "desconocido"
        out.append(c)
    return out


def desde_tabla_md(texto: str) -> list[dict]:
    """Formato de cartografo (`docs/seo.md`, tabla «| fecha | cambio |»): las rutas se toman de lo que esté entre `…`."""
    out = []
    for linea in texto.splitlines():
        m = re.match(r"\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*\|\s*$", linea)
        if m:
            out.append({"fecha": m[1], "paginas": [], "alcance": "desconocido", "nota": m[2][:200], "ref": "docs/seo.md"})
    return out


def escribir(ruta: Path, cambios: list[dict]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in sorted(cambios, key=lambda c: c["fecha"])) + "\n", encoding="utf-8")
