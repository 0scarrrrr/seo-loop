import csv
import datetime as dt

from seoloop import analyze, cambios, cli, export, measure

CAMBIO = dt.date(2026, 11, 26)


def serie(pagina="/a", ini=-40, fin=40, impr=30):
    return [{"fecha": str(CAMBIO + dt.timedelta(days=i)), "pagina": pagina, "clics": "1", "impresiones": str(impr), "posicion": "5"}
            for i in range(ini, fin)]


def test_cambio_del_mismo_dia_es_confusor():
    lista = [{"fecha": str(CAMBIO), "paginas": ["/a"], "nota": "T01"}, {"fecha": str(CAMBIO), "paginas": ["/a"], "nota": "T07"}]
    assert len(cambios.confusores(lista, "/a", CAMBIO, 28, 3)) == 2
    assert [c["nota"] for c in cambios.confusores(lista, "/a", CAMBIO, 28, 3, ref="T01")] == ["T07"]
    assert cambios.confusores(lista[:1], "/a", CAMBIO, 28, 3) == []


def test_caida_general_sale_arriba_del_resumen():
    filas = serie("/a", ini=-28, fin=-7, impr=100) + serie("/a", ini=-7, fin=0, impr=10)
    semanas = analyze.por_semanas(filas)
    assert [s["impresiones"] for s in semanas] == [700, 700, 700, 70]
    assert analyze.caidas(semanas) == [(CAMBIO - dt.timedelta(days=7), 0.9)]
    assert analyze.caidas(analyze.por_semanas(serie(impr=1))) == []


def test_si_cae_todo_el_sitio_no_es_concluyente(tmp_path, capsys):
    (tmp_path / "c.json").write_text('{"propiedad": "p", "dominio": "https://x.com"}')
    filas = serie("/a") + serie("/b", fin=0) + serie("/b", ini=0, impr=2)
    with (tmp_path / "paginas_diario.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fecha", "pagina", "clics", "impresiones", "posicion"])
        w.writeheader()
        w.writerows(filas)
    cli.main(["--config", str(tmp_path / "c.json"), "measure", "/a", str(CAMBIO), "--dias", "28",
              "--csv", str(tmp_path / "paginas_diario.csv")])
    salida = capsys.readouterr().out
    assert "el resto del sitio también cambió" in salida and "Fiable." not in salida


def test_ruta_mal_escrita_y_pagina_nueva_no_son_resultados():
    assert measure.antes_despues(serie(), "/no-existe", CAMBIO, 28)["estado"] == "sin_datos"
    filas = serie() + serie("/nueva", ini=1)
    assert measure.antes_despues(filas, "/nueva", CAMBIO, 28)["estado"] == "sin_linea_base"


def test_medir_consulta(tmp_path, capsys):
    (tmp_path / "c.json").write_text('{"propiedad": "p", "dominio": "https://x.com"}')
    for nombre, campos, extra in (("paginas_diario.csv", [], {}), ("consultas_diario.csv", ["consulta"], {"consulta": "gestoria"})):
        with (tmp_path / nombre).open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["fecha", "pagina", "clics", "impresiones", "posicion", *campos])
            w.writeheader()
            w.writerows({**f, **extra} for f in serie())
    cli.main(["--config", str(tmp_path / "c.json"), "measure", "*", str(CAMBIO), "--dias", "28",
              "--csv", str(tmp_path / "paginas_diario.csv"), "--consulta", "Gestoria"])
    assert "Fiable." in capsys.readouterr().out


def test_variantes_de_url_se_suman(tmp_path):
    f = tmp_path / "d.csv"
    fila = {"date": "2026-12-01", "clicks": 1, "impressions": 10, "position": 3.0}
    export.acumular_csv(f, [{**fila, "page": "https://x.com/a"}, {**fila, "page": "https://www.x.com/a", "position": 5.0}])
    assert f.read_text().splitlines()[1] == "2026-12-01,/a,2,20,4.0"


def test_export_sin_credencial_falla(monkeypatch, tmp_path):
    (tmp_path / "c.json").write_text('{"propiedad": "p", "dominio": "https://x.com"}')
    monkeypatch.delenv("GSC_SERVICE_ACCOUNT_JSON", raising=False)
    assert cli.main(["--config", str(tmp_path / "c.json"), "export", str(tmp_path / "gsc")]) == 1


def test_una_accion_desconocida_no_impide_medir(tmp_path):
    f = tmp_path / "c.jsonl"
    f.write_text('{"fecha": "2026-12-01", "accion": "accion_inventada"}\n')
    assert len(cambios.cargar(f, estricto=False)) == 1
    try:
        cambios.cargar(f)
    except ValueError:
        return
    raise AssertionError


def test_registro_admite_acciones_descriptivas(tmp_path):
    f = tmp_path / "c.jsonl"
    f.write_text('{"fecha": "2026-12-01", "accion": "enlace_interno"}\n{"fecha": "2026-12-02", "accion": "pagina_noindex"}\n')
    assert len(cambios.cargar(f)) == 2


def test_la_pagina_principal_es_la_que_mas_se_muestra():
    filas = [{"query": "q", "page": "https://x.com/principal", "impressions": 200, "clicks": 0, "position": 40.0},
             {"query": "q", "page": "https://x.com/suelta", "impressions": 1, "clicks": 0, "position": 8.0}]
    umbrales = {"min_impr_pos": 10}
    assert [f["page"] for f in analyze.posicion_mas_20(filas, umbrales)] == ["https://x.com/principal"]


class _Sesion:
    def __init__(self, *codigos):
        self.codigos = list(codigos)

    def post(self, url, **kw):
        c = self.codigos.pop(0)
        if c is None:
            raise OSError("red")
        return type("R", (), {"status_code": c})()


def test_reintenta_fallos_pasajeros(monkeypatch):
    esperas = []
    monkeypatch.setattr(export.time, "sleep", esperas.append)
    assert export.publicar(_Sesion(429, None, 200), "u").status_code == 200
    assert esperas == [2, 8]
    assert export.publicar(_Sesion(503, 503, 503, 503), "u").status_code == 503
    assert export.publicar(_Sesion(403), "u").status_code == 403
