"""seoloop export SALIDA [--config seo.config.json] [--desde AAAA-MM-DD] | analyze … | measure RUTA FECHA | check"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from . import analyze, export, measure
from .config import cargar


def _cmd_export(a) -> int:
    if not os.environ.get("GSC_SERVICE_ACCOUNT_JSON"):
        print("Sin GSC_SERVICE_ACCOUNT_JSON: nada que hacer.")
        return 0
    sitio, s = cargar(a.config), export.sesion()
    fin = dt.date.today() - dt.timedelta(days=3)  # los datos tardan ~2-3 días
    export.exportar(s, sitio, Path(a.salida), a.desde, fin)
    for extra in sitio.extras:
        try:
            otro = replace(sitio, propiedad=extra["propiedad"], dominio=extra["dominio"].rstrip("/"),
                           sitemap=extra.get("sitemap", sitio.sitemap), extras=[])
            export.exportar(s, otro, Path(a.salida).parent / extra["carpeta"], a.desde, fin)
        except Exception as e:  # noqa: BLE001  una propiedad secundaria no tumba el job
            print(f"Aviso: no se pudo exportar {extra['propiedad']}: {e}")
    return 0


def _cmd_analyze(a) -> int:
    sitio = cargar(a.config)
    d = Path(a.datos)
    filas = json.loads((d / "rendimiento_28d.json").read_text())
    ix = json.loads((d / "indexacion.json").read_text()) if (d / "indexacion.json").exists() else {}
    print(analyze.resumen_md(sitio, str(dt.date.today()), filas, export.rutas_sitemap(sitio) if a.sitemap else [], ix))
    return 0


def _cmd_measure(a) -> int:
    if a.csv:
        texto = Path(a.csv).read_text(encoding="utf-8")
    else:
        texto = subprocess.run(["git", "show", f"origin/{a.rama}:gsc/paginas_diario.csv"], capture_output=True, text=True, check=True).stdout
    sitio = cargar(a.config)
    u = sitio.umbrales
    r = measure.antes_despues(measure.leer_csv(texto), a.ruta, dt.date.fromisoformat(a.fecha),
                              a.dias or u["dias_ventana"], u["margen_dias"], u["min_impr_medir"])
    for k in ("antes", "despues"):
        v = r[k]
        print(f"{k:8} clics {v['clics']:4} · impr. {v['impresiones']:5} · CTR {v['ctr']:.1%} · pos. {v['posicion']:.1f}")
    print("Fiable." if r["fiable"] else f"Pocas impresiones (< {u['min_impr_medir']} en alguna ventana): es ruido, esperar más datos.")
    return 0


def _cmd_check(a) -> int:
    sitio = cargar(a.config)
    s = export.sesion()
    r = s.get(f"{export.API}/webmasters/v3/sites/{export.quote(sitio.propiedad, safe='')}")
    print(f"{sitio.propiedad}: HTTP {r.status_code} {r.json().get('permissionLevel', r.text[:120])}")
    return 0 if r.status_code == 200 else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="seoloop")
    p.add_argument("--config", default="seo.config.json")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export"); e.add_argument("salida"); e.add_argument("--desde"); e.set_defaults(f=_cmd_export)
    an = sub.add_parser("analyze"); an.add_argument("datos"); an.add_argument("--sitemap", action="store_true"); an.set_defaults(f=_cmd_analyze)
    m = sub.add_parser("measure"); m.add_argument("ruta"); m.add_argument("fecha"); m.add_argument("--dias", type=int)
    m.add_argument("--csv"); m.add_argument("--rama", default="datos-seo"); m.set_defaults(f=_cmd_measure)
    c = sub.add_parser("check"); c.set_defaults(f=_cmd_check)
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
