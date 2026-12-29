"""seoloop export | analyze | measure RUTA FECHA | politica | validar | importar-cambios | check | geo  (--config seo.config.json)"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from . import analyze, cambios, export, geo, measure, politica
from .config import cargar


def _cmd_export(a) -> int:
    if not os.environ.get("GSC_SERVICE_ACCOUNT_JSON"):
        print("ERROR: falta GSC_SERVICE_ACCOUNT_JSON; no se ha exportado nada.", file=sys.stderr)
        return 1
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
    csv_ = d / "paginas_diario.csv"
    serie = measure.leer_csv(csv_.read_text()) if csv_.exists() else None
    print(analyze.resumen_md(sitio, str(dt.date.today()), filas, export.rutas_sitemap(sitio) if a.sitemap else [], ix, diario=serie))
    return 0


def _leer_serie(a, nombre: str) -> str:
    if a.csv:
        p = Path(a.csv)
        return (p if nombre == "paginas_diario.csv" else p.parent / nombre).read_text(encoding="utf-8")
    return subprocess.run(["git", "show", f"origin/{a.rama}:gsc/{nombre}"], capture_output=True, text=True, check=True).stdout


def _cmd_measure(a) -> int:
    paginas = measure.leer_csv(_leer_serie(a, "paginas_diario.csv"))
    filas = paginas
    if a.consulta:
        try:
            filas = measure.filtrar_consulta(measure.leer_csv(_leer_serie(a, "consultas_diario.csv")), a.consulta)
        except (OSError, subprocess.CalledProcessError):
            print("Falta consultas_diario.csv: ejecuta `seoloop export` con esta versión. No registres este resultado.")
            return 1
    sitio = cargar(a.config)
    u = sitio.umbrales
    dias = a.dias or u["dias_ventana"]
    fecha = dt.date.fromisoformat(a.fecha)
    r = measure.antes_despues(filas, a.ruta, fecha, dias, u["margen_dias"], u["min_impr_medir"], cobertura=paginas)
    for k in ("antes", "despues"):
        v = r[k]
        print(f"{k:8} clics {v['clics']:4} · impr. {v['impresiones']:5} · CTR {v['ctr']:.1%} · pos. {v['posicion']:.1f}")
    if a.ruta != "*":
        for k in ("antes", "despues"):
            v = r[f"resto_{k}"]
            print(f"resto del sitio, {k:8} clics {v['clics']:4} · impr. {v['impresiones']:5} · pos. {v['posicion']:.1f}")
    desde, hasta = r["datos"] or ("—", "—")
    conf = cambios.confusores(cambios.cargar(sitio.raiz / sitio.cambios, estricto=False), a.ruta, fecha, dias, u["margen_dias"], a.ref)
    ok = ("NO CONCLUYENTE: hay otros cambios en la ventana (abajo); no atribuyas la diferencia a este ni reviertas por ella."
          if conf else "Fiable.")
    if r["sitio_movido"]:
        ok = ("NO CONCLUYENTE: el resto del sitio también cambió mucho (menos de la mitad o más del doble de impresiones); "
              "no atribuyas la diferencia a este cambio ni reviertas por ella.")
    print({"ok": ok,
           "pocos_datos": f"Pocas impresiones (< {u['min_impr_medir']} en alguna ventana): es ruido, esperar más datos.",
           "aun_no": f"AÚN NO SE PUEDE MEDIR: la ventana «después» acaba el {r['despues_fin']} y hay datos hasta el {hasta}. "
                     f"Repetir a partir del {r['despues_fin'] + dt.timedelta(days=3)}. No registres este resultado.",
           "sin_historico": f"SIN HISTÓRICO: hacen falta datos desde el {r['antes_ini']} y empiezan el {desde}. "
                            "Si el sitio ya existía, exporta con --desde; si no, este cambio no se puede medir.",
           "sin_datos": "SIN DATOS: ni una impresión en toda la serie. Revisa que la ruta o la consulta estén bien escritas. "
                        "No registres este resultado.",
           "sin_linea_base": "SIN LÍNEA BASE: no había impresiones antes del cambio (¿página nueva?). "
                             "Se puede anotar lo de después, pero no una mejora."}[r["estado"]])
    if conf:
        print(f"Confusores ({len(conf)}): otros cambios en la ventana que pueden explicar la diferencia:")
        for c in conf:
            alcance = (", ".join(c["paginas"]) if len(c["paginas"]) <= 3 else f"{len(c['paginas'])} páginas, incluida esta") if c.get("paginas") else ("alcance desconocido" if c.get("alcance") == "desconocido" else "todo el sitio")
            print(f"  - {c['fecha']} · {alcance} · {c.get('nota', '')}")
    return 0


def _cmd_politica(a) -> int:
    print(politica.resumen_politica_md(cargar(a.config), dt.date.today()))
    return 0


def _cmd_validar(a) -> int:
    sitio = cargar(a.config)  # lanza ValueError si la política es inválida
    n = len(cambios.cargar(sitio.raiz / sitio.cambios))
    print(f"OK {a.config}: política válida, {n} cambios en {sitio.cambios}.")
    return 0


def _cmd_importar(a) -> int:
    texto = Path(a.fichero).read_text(encoding="utf-8")
    lista = {"registro-h2": cambios.desde_registro_h2, "tabla-md": cambios.desde_tabla_md}[a.formato](texto)
    destino = Path(a.salida)
    existentes = cambios.cargar(destino)
    claves = {(c["fecha"], c.get("nota", "")) for c in existentes}
    nuevos = [c for c in lista if (c["fecha"], c.get("nota", "")) not in claves]
    cambios.escribir(destino, existentes + nuevos)
    print(f"{len(nuevos)} cambios añadidos a {destino} ({len(existentes)} ya estaban).")
    return 0


def _cmd_indice(a) -> int:
    sitio = cargar(a.config)
    cfg = os.path.relpath(Path(a.config).resolve(), Path(a.salida).resolve().parent.parent)
    cam = os.path.relpath((sitio.raiz / sitio.cambios).resolve(), Path(a.salida).resolve().parent.parent)
    md = politica.indice_md(sitio, dt.date.today(), cfg, cam)
    destino = Path(a.salida)
    if a.comprobar:
        actual = destino.read_text(encoding="utf-8") if destino.exists() else ""
        ign = lambda t: "\n".join(l for l in t.splitlines() if "(a 20" not in l)  # la fecha del título cambia cada día
        if ign(actual) != ign(md):
            print(f"{destino} está desactualizado: ejecuta `seoloop indice --salida {destino}`")
            return 1
        print(f"OK {destino} al día")
        return 0
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(md, encoding="utf-8")
    print(f"Escrito {destino}")
    return 0


def _cmd_geo(a) -> int:
    sitio = cargar(a.config)
    rutas = geo.rutas_de_muestra(export.muestra(export.rutas_sitemap(sitio), a.paginas))
    hallazgos = geo.auditar(sitio.dominio, rutas)
    print(geo.informe_md(sitio.dominio, hallazgos, len(rutas)))
    return 1 if any(h["gravedad"] == "error" for h in hallazgos) else 0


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
    m.add_argument("--csv"); m.add_argument("--rama", default="datos-seo")
    m.add_argument("--consulta", help="medir una consulta (usa consultas_diario.csv); RUTA «*» = en cualquier página")
    m.add_argument("--ref", help="texto de `ref` o `nota` del cambio medido, si hubo varios ese día"); m.set_defaults(f=_cmd_measure)
    c = sub.add_parser("check"); c.set_defaults(f=_cmd_check)
    g = sub.add_parser("geo"); g.add_argument("--paginas", type=int, default=8); g.set_defaults(f=_cmd_geo)
    sub.add_parser("politica").set_defaults(f=_cmd_politica)
    sub.add_parser("validar").set_defaults(f=_cmd_validar)
    ix = sub.add_parser("indice"); ix.add_argument("--salida", default="seo/LEEME.md"); ix.add_argument("--comprobar", action="store_true"); ix.set_defaults(f=_cmd_indice)
    i = sub.add_parser("importar-cambios"); i.add_argument("fichero"); i.add_argument("--formato", choices=["registro-h2", "tabla-md"], required=True)
    i.add_argument("--salida", default="seo/cambios.jsonl"); i.set_defaults(f=_cmd_importar)
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
