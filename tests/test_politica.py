import datetime as dt
import json

import pytest

from seoloop import analyze, cambios, config, politica

HOY = dt.date(2026, 12, 15)
POL = {
    "documentos": ["CLAUDE.md"], "ejecucion": "agente_directo",
    "acciones": {"cambiar_snippet": {"estado": "bloqueada", "motivo": "congelación", "revision": "2027-01-15"},
                 "crear_url": {"estado": "requiere_dueno", "motivo": "lista Never"},
                 "cambiar_cuerpo": {"estado": "permitida", "nota": "un despliegue al día"}},
    "no_tocar": [{"patron": "^/es/medicion", "hasta": "2027-01-30", "motivo": "en medición"}],
}
FILAS = [
    {"query": "a", "page": "https://x.com/es/uno", "clicks": 0, "impressions": 100, "ctr": 0, "position": 6.0},
    {"query": "a", "page": "https://x.com/es/medicion", "clicks": 0, "impressions": 100, "ctr": 0, "position": 30.0},
]


def sitio(**kw):
    return config.Sitio(propiedad="sc-domain:x.com", dominio="https://x.com", politica=POL, **kw)


def test_evaluar_estados():
    s = sitio()
    assert politica.evaluar(s, "ctr_bajo", "/es/uno", HOY)["estado"] == "bloqueada"
    assert politica.evaluar(s, "sin_pagina", "/", HOY)["estado"] == "requiere_dueno"
    assert politica.evaluar(s, "pos_5_20", "/es/uno", HOY) == {"accion": "cambiar_cuerpo", "estado": "permitida", "motivo": "un despliegue al día", "revision": ""}
    assert politica.evaluar(s, "pos_5_20", "/es/medicion", HOY)["estado"] == "no_tocar"
    assert politica.evaluar(s, "no_indexada", "/es/uno", HOY)["accion"] is None


def test_no_tocar_caduca():
    assert politica.evaluar(sitio(), "pos_5_20", "/es/medicion", dt.date(2027, 2, 1))["estado"] == "permitida"


def test_hallazgos_y_resumen_etiquetados():
    s = sitio()
    H = analyze.hallazgos(s, FILAS, ["/es/uno"], {}, HOY)
    assert {h["tipo"] for h in H} >= {"ctr_bajo", "pos_5_20", "fuera_primera"}
    md = analyze.resumen_md(s, str(HOY), FILAS, ["/es/uno"], {})
    assert "⛔ bloqueada (congelación; revisión 2027-01-15)" in md
    assert "🔒 no tocar (en medición" in md
    assert "`cambiar_snippet`: 1 bloqueada" in md and "`cambiar_cuerpo`:" in md


def test_revision_vencida_se_avisa():
    ev = politica.evaluar(sitio(), "ctr_bajo", "/es/uno", dt.date(2027, 2, 1))
    assert "VENCIDA" in politica.marca(ev, dt.date(2027, 2, 1))


def test_validar_politica_rechaza_errores():
    errs = config.validar_politica({"acciones": {"inventada": {"estado": "permitida"}, "crear_url": {"estado": "bloqueada"}},
                                    "no_tocar": [{"patron": "(", "hasta": "ayer"}], "ejecucion": "nadie", "otra": 1})
    texto = "\n".join(errs)
    for esperado in ("inventada", "falta «motivo»", "no_tocar[0]", "ejecucion", "otra"):
        assert esperado in texto


def test_resumen_politica_lista_todas_las_acciones():
    md = politica.resumen_politica_md(sitio(), HOY)
    for a in config.ACCIONES:
        assert f"`{a}`" in md
    assert "No tocar ahora" in md and "CLAUDE.md" in md


def test_confusores_y_alcance(tmp_path):
    f = tmp_path / "c.jsonl"
    cambios.escribir(f, [
        {"fecha": "2026-12-01", "paginas": ["/es/*"], "nota": "prefijo"},
        {"fecha": "2026-12-02", "paginas": [], "nota": "todo el sitio"},
        {"fecha": "2026-12-03", "paginas": ["/otra/"], "nota": "otra página"},
        {"fecha": "2026-12-10", "paginas": ["/es/uno"], "nota": "el experimento"},
        {"fecha": "2026-10-01", "paginas": [], "nota": "fuera de ventana"},
    ])
    c = cambios.confusores(cambios.cargar(f), "/es/uno", dt.date(2026, 12, 10), 14, 3)
    assert [x["nota"] for x in c] == ["prefijo", "todo el sitio"]


def test_cambios_rechaza_accion_desconocida(tmp_path):
    f = tmp_path / "c.jsonl"
    f.write_text(json.dumps({"fecha": "2026-12-01", "accion": "magia"}) + "\n")
    with pytest.raises(ValueError):
        cambios.cargar(f)


def test_importar_formatos():
    h2 = "# R\n\n## 2026-11-30 · T05 · Guía X\n- Páginas: `/es/guias/x/`, `/guias/x/`\n- Cambios: …\n\n## 2026-11-26 · Encargo · Inicio\n- Páginas (ca/es/en): inicio\n"
    L = cambios.desde_registro_h2(h2)
    assert L[0]["paginas"] == ["/es/guias/x/", "/guias/x/"] and L[1]["paginas"] == [] and L[1]["fecha"] == "2026-11-26"
    tabla = "| Date | Change |\n|---|---|\n| 2026-11-17 | Only 8 languages indexed. |\n"
    assert cambios.desde_tabla_md(tabla)[0]["fecha"] == "2026-11-17"


def test_cargar_valida_y_resuelve_raiz(tmp_path):
    p = tmp_path / "seo.config.json"
    p.write_text(json.dumps({"propiedad": "p", "dominio": "https://x.com", "politica": POL}))
    s = config.cargar(p)
    assert s.raiz == tmp_path.resolve() and s.politica["ejecucion"] == "agente_directo"
    p.write_text(json.dumps({"propiedad": "p", "dominio": "https://x.com", "politica": {"acciones": {"x": {}}}}))
    with pytest.raises(ValueError):
        config.cargar(p)


def test_importado_sin_rutas_marca_alcance_desconocido():
    L = cambios.desde_registro_h2("## 2026-11-26 · T01 · Algo\n- Páginas: inicio\n")
    assert L[0]["alcance"] == "desconocido" and L[0]["paginas"] == []
    assert "alcance" not in cambios.desde_registro_h2("## 2026-11-26 · T01 · Algo\n- Páginas: `/a/`\n")[0]
    assert cambios.desde_tabla_md("| 2026-11-17 | x |\n")[0]["alcance"] == "desconocido"


def test_permitida_no_ensucia_el_informe():
    md = analyze.resumen_md(sitio(), str(HOY), FILAS, ["/es/uno"], {})
    assert "un despliegue al día" not in md


def test_muchos_hallazgos_se_resumen():
    rutas = [f"/p{i}" for i in range(200)]
    md = analyze.resumen_md(sitio(), str(HOY), FILAS, rutas, {})
    assert "(200)" in md and "y 170 más" in md


def test_indice_generado_y_comprobable(tmp_path):
    from seoloop import cli
    cfg = tmp_path / "seo.config.json"
    cfg.write_text(json.dumps({"propiedad": "p", "dominio": "https://x.com", "politica": POL}))
    out = tmp_path / "seo" / "LEEME.md"
    assert cli.main(["--config", str(cfg), "indice", "--salida", str(out)]) == 0
    md = out.read_text()
    assert "punto de entrada" in md and "`CLAUDE.md`" in md and "datos-seo" in md and "`crear_url`" in md
    assert "Los agentes ejecutan las acciones **permitidas** con commit directo" in md
    assert cli.main(["--config", str(cfg), "indice", "--salida", str(out), "--comprobar"]) == 0
    out.write_text(md + "\nmanual")
    assert cli.main(["--config", str(cfg), "indice", "--salida", str(out), "--comprobar"]) == 1
