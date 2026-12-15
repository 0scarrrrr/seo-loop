"""Política del repo aplicada a los hallazgos: ¿puede hacerse hoy lo que el análisis sugiere?

Regla de oro: el paquete observa y propone; la política del repo manda. Nada de aquí ejecuta cambios.
"""
from __future__ import annotations

import datetime as dt
import re

from .config import ACCIONES, Sitio

# Acción que implica cada tipo de hallazgo (vocabulario cerrado de config.ACCIONES). None = diagnóstico, sin acción.
ACCION_DE = {
    "ctr_bajo": "cambiar_snippet",
    "fuera_primera": "cambiar_cuerpo",
    "pos_5_20": "cambiar_cuerpo",
    "sin_pagina": "crear_url",
    "sin_impresiones": "podar_o_redirigir",
    "no_indexada": None,
}

ETIQUETA = {"permitida": "", "bloqueada": "⛔ bloqueada", "requiere_dueno": "👤 requiere al dueño", "no_tocar": "🔒 no tocar"}


def evaluar(sitio: Sitio, tipo: str, ruta: str | None, hoy: dt.date) -> dict:
    """→ {accion, estado, motivo, revision}. `no_tocar` (página en medición, etc.) gana sobre el estado de la acción."""
    accion = ACCION_DE.get(tipo)
    if ruta:
        for n in sitio.politica.get("no_tocar", []):
            if dt.date.fromisoformat(n["hasta"]) >= hoy and re.search(n["patron"], ruta):
                return {"accion": accion, "estado": "no_tocar", "motivo": n["motivo"], "revision": n["hasta"]}
    if accion is None:
        return {"accion": None, "estado": "permitida", "motivo": "", "revision": ""}
    a = sitio.politica.get("acciones", {}).get(accion, {"estado": "permitida"})
    return {"accion": accion, "estado": a["estado"], "motivo": a.get("nota", "") if a["estado"] == "permitida" else a.get("motivo", ""),
            "revision": a.get("revision", "")}


def marca(ev: dict, hoy: dt.date) -> str:
    """Sufijo para el informe en markdown, vacío si no hay nada que avisar."""
    if ev["estado"] == "permitida":
        return f" · _{ev['motivo']}_" if ev["motivo"] else ""
    rev = ""
    if ev["revision"]:
        vencida = dt.date.fromisoformat(ev["revision"]) < hoy
        rev = f"; revisión {'VENCIDA ' if vencida else ''}{ev['revision']}"
    return f" · {ETIQUETA[ev['estado']]} ({ev['motivo']}{rev})"


def resumen_politica_md(sitio: Sitio, hoy: dt.date) -> str:
    """Lo primero que debe leer un agente: qué se puede hacer hoy en este repo."""
    p = sitio.politica
    L = [f"# Política SEO de {sitio.dominio} (a {hoy})", ""]
    if p.get("documentos"):
        L += ["**Documentos que mandan (léelos antes de proponer nada):** " + ", ".join(f"`{d}`" for d in p["documentos"]), ""]
    if p.get("ejecucion"):
        L += [f"**Quién ejecuta:** {p['ejecucion']}", ""]
    L += ["| Acción | Estado | Detalle |", "|---|---|---|"]
    for nombre, desc in ACCIONES.items():
        a = p.get("acciones", {}).get(nombre, {"estado": "permitida"})
        det = a.get("motivo") or a.get("nota") or ""
        if a.get("revision"):
            det += f" (revisión {a['revision']})"
        L.append(f"| `{nombre}` — {desc} | {a['estado']} | {det} |")
    activos = [n for n in p.get("no_tocar", []) if dt.date.fromisoformat(n["hasta"]) >= hoy]
    if activos:
        L += ["", "**No tocar ahora:**"] + [f"- `{n['patron']}` hasta {n['hasta']}: {n['motivo']}" for n in activos]
    if p.get("notas"):
        L += ["", "**Reglas del repo que el paquete no conoce pero que mandan:**"] + [f"- {n}" for n in p["notas"]]
    return "\n".join(L) + "\n"
