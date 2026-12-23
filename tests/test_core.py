import datetime as dt
import json

from seoloop import analyze, config, export, measure


def sitio(**kw):
    return config.Sitio(propiedad="sc-domain:x.com", dominio="https://x.com", **kw)


FILAS = [
    {"query": "a", "page": "https://x.com/es/uno", "clicks": 0, "impressions": 100, "ctr": 0, "position": 6.0},
    {"query": "b", "page": "https://x.com/en/dos", "clicks": 1, "impressions": 40, "ctr": 0.025, "position": 30.0},
    {"query": "c", "page": "https://x.com/", "clicks": 0, "impressions": 20, "ctr": 0, "position": 8.0},
]


def test_resumen_con_segmentos_e_idioma():
    s = sitio(segmentos={"es": "^/es/", "en": "^/en/"}, idioma_informe="en")
    md = analyze.resumen_md(s, "2026-12-15", FILAS, ["/es/uno", "/en/dos", "/nuevo"], {})
    assert "First page with low CTR" in md and "`/es/uno`" in md
    assert "**es** · 1 p." in md
    assert "`/nuevo`" in md  # sin impresiones
    assert "Little data" not in md


def test_aviso_pocos_datos():
    md = analyze.resumen_md(sitio(), "2026-12-15", FILAS[:1][:0] or [{**FILAS[0], "impressions": 5}], [], {})
    assert "casi todo es ruido" in md


def test_config_rechaza_claves_desconocidas(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"propiedad": "p", "dominio": "https://x.com/", "typo": 1}))
    try:
        config.cargar(p)
    except ValueError as e:
        assert "typo" in str(e)
    else:
        raise AssertionError


def test_config_mezcla_umbrales(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"propiedad": "p", "dominio": "https://x.com/", "umbrales": {"ctr_bajo": 0.05}}))
    s = config.cargar(p)
    assert s.dominio == "https://x.com" and s.umbrales["ctr_bajo"] == 0.05 and s.umbrales["min_impr_ctr"] == 30


def test_muestra_estable_y_acotada():
    rutas = [f"/p{i}" for i in range(1000)]
    m = export.muestra(rutas, 100)
    assert len(m) == 100 and m == export.muestra(rutas, 100) and m[0] == "/p0"
    assert export.muestra(rutas[:5], 100) == rutas[:5]


def test_acumular_csv_no_duplica(tmp_path):
    f = tmp_path / "d.csv"
    fila = [{"date": "2026-12-01", "page": "https://x.com/a", "clicks": 1, "impressions": 10, "position": 3.0}]
    export.acumular_csv(f, fila)
    export.acumular_csv(f, fila)
    assert len(f.read_text().strip().splitlines()) == 2


def test_medir_ventanas():
    cambio = dt.date(2026, 12, 15)
    filas = [{"fecha": str(cambio - dt.timedelta(days=i)), "pagina": "/a", "clics": 1, "impresiones": 10, "posicion": 5}
             for i in range(1, 15)]
    filas += [{"fecha": str(cambio + dt.timedelta(days=3 + i)), "pagina": "/a", "clics": 2, "impresiones": 10, "posicion": 4}
              for i in range(14)]
    r = measure.antes_despues(filas, "/a", cambio)
    assert r["antes"]["impresiones"] == 140 and r["despues"]["clics"] == 28 and r["fiable"]


def test_extra_usa_su_propio_dominio(monkeypatch, tmp_path):
    from seoloop import cli
    llamadas = []
    monkeypatch.setenv("GSC_SERVICE_ACCOUNT_JSON", "{}")
    monkeypatch.setattr(cli.export, "sesion", lambda: object())
    monkeypatch.setattr(cli.export, "exportar", lambda s, sit, salida, desde, fin: llamadas.append((sit.propiedad, sit.dominio, salida.name)))
    c = tmp_path / "c.json"
    c.write_text(json.dumps({"propiedad": "sc-domain:a.es", "dominio": "https://a.es",
                             "extras": [{"propiedad": "sc-domain:b.com", "dominio": "https://b.com", "carpeta": "gsc-en"}]}))
    cli.main(["--config", str(c), "export", str(tmp_path / "gsc")])
    assert llamadas == [("sc-domain:a.es", "https://a.es", "gsc"), ("sc-domain:b.com", "https://b.com", "gsc-en")]


def _serie(fin, dias, pagina="/es/uno", impr=10, clics=1):
    return [{"fecha": str(fin - dt.timedelta(days=i)), "pagina": pagina, "clics": str(clics), "impresiones": str(impr),
             "posicion": "8"} for i in range(dias)]


def test_totales_salen_de_la_serie_por_pagina():
    serie = _serie(dt.date(2026, 12, 12), 40)
    md = analyze.resumen_md(sitio(), "2026-12-15", FILAS, ["/es/uno"], {}, diario=serie)
    assert "clics: 28 · impresiones: 280" in md and "Google omite las anónimas" in md


def test_podar_solo_con_historico_largo():
    s, hoy = sitio(), dt.date(2026, 12, 15)
    for dias, tipo in ((40, "sin_impresiones_reciente"), (100, "sin_impresiones")):
        H = analyze.hallazgos(s, FILAS, ["/nueva"], {}, hoy, _serie(dt.date(2026, 12, 12), dias))
        assert [h["tipo"] for h in H if h["ruta"] == "/nueva"] == [tipo]


def test_consultas_con_pagina_propia_no_piden_url_nueva():
    assert {f["query"] for f in analyze.sin_pagina(FILAS, sitio().umbrales)} == {"c"}
    assert {f["query"] for f in analyze.posicion_mas_20(FILAS, sitio().umbrales)} == {"b"}


def test_medir_no_concluye_con_ventana_incompleta_o_sin_historico():
    cambio = dt.date(2026, 11, 26)
    corta = _serie(cambio + dt.timedelta(days=16), 60, "/a")
    assert measure.antes_despues(corta, "/a", cambio, 28)["estado"] == "aun_no"
    reciente = _serie(cambio + dt.timedelta(days=30), 40, "/a")
    r = measure.antes_despues(reciente, "/a", cambio, 28)
    assert r["estado"] == "sin_historico" and not r["fiable"]
