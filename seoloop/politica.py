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
    "pos_mas_20": "cambiar_cuerpo",
    "sin_impresiones": "podar_o_redirigir",
    "sin_impresiones_reciente": None,  # histórico corto: solo diagnóstico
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
    """Sufijo para el informe en markdown. Vacío si la acción está permitida (la nota se ve en `seoloop politica`)."""
    if ev["estado"] == "permitida":
        return ""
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


EJECUCION_TEXTO = {
    "humano": "Los agentes solo proponen: una persona decide y ejecuta todos los cambios.",
    "agente_con_pr": "Los agentes ejecutan las acciones **permitidas** y las entregan en un PR; un rol integrador (o una persona) lo integra.",
    "agente_directo": "Los agentes ejecutan las acciones **permitidas** con commit directo a la rama principal, tras pasar las comprobaciones del repo.",
}


def indice_md(sitio: Sitio, hoy: dt.date, config_ruta: str, cambios_ruta: str) -> str:
    """Punto de entrada único del contexto SEO de un repo (`seo/LEEME.md`). Generado: no se edita a mano."""
    p = sitio.politica
    L = [f"# SEO de {sitio.dominio}: punto de entrada", "",
         "> Generado por `seoloop indice` a partir de la configuración; **no editar a mano**. Para cambiar algo, edita la configuración y regenera.", "",
         "Toda sesión (persona o agente) que toque el SEO de este sitio empieza aquí.", "",
         "## 1. Dónde está cada cosa", "| Qué | Dónde |", "|---|---|",
         f"| Política (qué se puede hacer hoy) | `{config_ruta}` → `politica`; resumen: `seoloop politica` |",
         f"| Registro de cambios con efecto SEO | `{cambios_ruta}` (una línea JSON por cambio) |",
         "| Datos de Search Console | rama `datos-seo`: `gsc/resumen.md`, `gsc/hallazgos.json`, `gsc/paginas_diario.csv` (`git fetch origin datos-seo && git show origin/datos-seo:gsc/resumen.md`) |"]
    if p.get("documentos"):
        L.append("| Reglas y plan propios del repo (mandan) | " + ", ".join(f"`{d}`" for d in p["documentos"]) + " |")
    L += ["| Estándar común | github.com/0scarrrrr/seo-loop (`docs/politica.md`, `docs/flujo.md`) |", "",
          "## 2. Cómo trabajar (en este orden)",
          "1. Lee los documentos de la tabla: **mandan sobre cualquier hallazgo del análisis**.",
          "2. Mira la política de abajo: lo que no sea `permitida`, o esté en «No tocar», no se ejecuta; se deja anotado con su motivo.",
          "3. Lee los hallazgos de la semana (`resumen.md`). Son ideas, no tareas: prioriza con el plan del repo.",
          f"4. Ejecuta solo lo permitido. {EJECUCION_TEXTO.get(p.get('ejecucion', ''), '')}",
          f"5. Al terminar cualquier cambio con efecto SEO, añade su línea a `{cambios_ruta}`.", ""]
    L.append(resumen_politica_md(sitio, hoy).split("\n", 1)[1].replace("**Documentos que mandan (léelos antes de proponer nada):**", "**Documentos:**").lstrip("\n"))
    return "\n".join(L).replace("\n\n\n", "\n\n")
