"""Configuración por sitio (`seo.config.json` en la raíz del repo del sitio). Solo biblioteca estándar."""
from __future__ import annotations

import json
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


@dataclass
class Sitio:
    propiedad: str                       # «sc-domain:ejemplo.com» o «https://ejemplo.com/»
    dominio: str                         # «https://ejemplo.com» (sin barra final)
    sitemap: str = "/sitemap.xml"        # ruta; si es un índice se siguen los sitemaps hijos
    umbrales: dict = field(default_factory=lambda: dict(UMBRALES))
    segmentos: dict = field(default_factory=dict)   # nombre -> regex sobre la ruta (idioma, tipo de página…)
    modo: str = "activo"                 # «activo» | «congelado» (solo análisis; los roles de contenido no abren PR)
    idioma_informe: str = "es"           # «es» | «en»
    max_inspeccion: int = 300            # URLs a inspeccionar por exportación (cuota de la API: 2.000/día por propiedad)
    extras: list = field(default_factory=list)  # otras propiedades: [{"propiedad","dominio","carpeta"}]


def cargar(ruta: str | Path = "seo.config.json") -> Sitio:
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    umbrales = {**UMBRALES, **datos.pop("umbrales", {})}
    desconocidas = set(datos) - set(Sitio.__dataclass_fields__)
    if desconocidas:
        raise ValueError(f"Claves desconocidas en {ruta}: {sorted(desconocidas)}")
    datos["dominio"] = datos["dominio"].rstrip("/")
    return Sitio(umbrales=umbrales, **datos)
