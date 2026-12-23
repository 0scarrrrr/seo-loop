"""Configuración por sitio (`seo.config.json` en la raíz del repo del sitio). Solo biblioteca estándar.

Estándar de política (ver docs/politica.md): el paquete observa y propone; la política del repo manda.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

UMBRALES = {
    "min_impr_ctr": 30,      # impresiones mínimas para juzgar el CTR de una página
    "ctr_bajo": 0.02,
    "pos_max_ctr": 10.5,     # pasada esta posición el CTR bajo lo explica la posición, no el snippet
    "min_impr_pos": 10,      # impresiones mínimas para listar una consulta en posición 5-20
    "min_impr_medir": 50,    # por debajo, un experimento no concluye nada
    "dias_ventana": 14,
    "margen_dias": 3,        # retraso de Search Console tras el cambio
}

# Vocabulario cerrado de acciones que un hallazgo puede pedir. Todos los repos usan estos nombres.
ACCIONES = {
    "crear_url": "crear una página nueva indexable",
    "cambiar_snippet": "cambiar title, description o H1 de una página existente",
    "cambiar_cuerpo": "ampliar o reescribir el texto de una página existente",
    "mejorar_enlaces": "cambiar enlaces internos",
    "podar_o_redirigir": "fusionar, redirigir (301) o retirar una página",
    "idioma_nuevo": "abrir un idioma o mercado nuevo",
}
# Admitidas además en el registro de cambios: describen lo que se hizo, pero ningún hallazgo las pide ni la política las regula.
ACCIONES_SOLO_REGISTRO = ("enlace_interno", "pagina_noindex")
ESTADOS = ("permitida", "bloqueada", "requiere_dueno")
EJECUCION = ("humano", "agente_con_pr", "agente_directo")


@dataclass
class Sitio:
    propiedad: str                       # «sc-domain:ejemplo.com» o «https://ejemplo.com/»
    dominio: str                         # «https://ejemplo.com» (sin barra final)
    sitemap: str = "/sitemap.xml"        # ruta; si es un índice se siguen los sitemaps hijos
    umbrales: dict = field(default_factory=lambda: dict(UMBRALES))
    segmentos: dict = field(default_factory=dict)   # nombre -> regex sobre la ruta (idioma, tipo de página…)
    politica: dict = field(default_factory=dict)    # ver `validar_politica`
    cambios: str = "seo/cambios.jsonl"   # registro de cambios; ruta relativa al fichero de configuración
    idioma_informe: str = "es"           # «es» | «en»
    max_inspeccion: int = 300            # URLs a inspeccionar por exportación (cuota de la API: 2.000/día por propiedad)
    extras: list = field(default_factory=list)  # otras propiedades: [{"propiedad","dominio","carpeta"}]
    raiz: Path = field(default_factory=Path, repr=False)  # carpeta del fichero de configuración


def validar_politica(p: dict) -> list[str]:
    """Lista de errores (vacía si es válida). Claves: documentos, acciones, no_tocar, ejecucion, notas."""
    errores = []
    for k in set(p) - {"documentos", "acciones", "no_tocar", "ejecucion", "notas"}:
        errores.append(f"política: clave desconocida «{k}»")
    for nombre, a in p.get("acciones", {}).items():
        if nombre not in ACCIONES:
            errores.append(f"política: acción desconocida «{nombre}» (válidas: {', '.join(ACCIONES)})")
        if a.get("estado") not in ESTADOS:
            errores.append(f"política.acciones.{nombre}: estado debe ser uno de {ESTADOS}")
        if "revision" in a:
            try:
                dt.date.fromisoformat(a["revision"])
            except ValueError:
                errores.append(f"política.acciones.{nombre}.revision: fecha AAAA-MM-DD")
        if a.get("estado") in ("bloqueada", "requiere_dueno") and not a.get("motivo"):
            errores.append(f"política.acciones.{nombre}: falta «motivo»")
    for i, n in enumerate(p.get("no_tocar", [])):
        try:
            re.compile(n["patron"])
            dt.date.fromisoformat(n["hasta"])
        except (KeyError, re.error, ValueError):
            errores.append(f"política.no_tocar[{i}]: hacen falta «patron» (regex) y «hasta» (AAAA-MM-DD)")
        if not n.get("motivo"):
            errores.append(f"política.no_tocar[{i}]: falta «motivo»")
    if p.get("ejecucion") and p["ejecucion"] not in EJECUCION:
        errores.append(f"política.ejecucion: debe ser uno de {EJECUCION}")
    return errores


def cargar(ruta: str | Path = "seo.config.json") -> Sitio:
    ruta = Path(ruta)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    umbrales = {**UMBRALES, **datos.pop("umbrales", {})}
    desconocidas = set(datos) - set(Sitio.__dataclass_fields__)
    if desconocidas:
        raise ValueError(f"Claves desconocidas en {ruta}: {sorted(desconocidas)}")
    datos["dominio"] = datos["dominio"].rstrip("/")
    errores = validar_politica(datos.get("politica", {}))
    if errores:
        raise ValueError(f"Política inválida en {ruta}:\n- " + "\n- ".join(errores))
    return Sitio(umbrales=umbrales, raiz=ruta.resolve().parent, **datos)
