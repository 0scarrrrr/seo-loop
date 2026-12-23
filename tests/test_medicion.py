import csv
import datetime as dt

from seoloop import cambios, cli, export, measure

CAMBIO = dt.date(2026, 11, 26)


def serie(pagina="/a", ini=-40, fin=40, impr=30):
    return [{"fecha": str(CAMBIO + dt.timedelta(days=i)), "pagina": pagina, "clics": "1", "impresiones": str(impr), "posicion": "5"}
            for i in range(ini, fin)]


def test_cambio_del_mismo_dia_es_confusor():
    lista = [{"fecha": str(CAMBIO), "paginas": ["/a"], "nota": "T01"}, {"fecha": str(CAMBIO), "paginas": ["/a"], "nota": "T07"}]
    assert len(cambios.confusores(lista, "/a", CAMBIO, 28, 3)) == 2
    assert [c["nota"] for c in cambios.confusores(lista, "/a", CAMBIO, 28, 3, ref="T01")] == ["T07"]
    assert cambios.confusores(lista[:1], "/a", CAMBIO, 28, 3) == []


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
    f.write_text('{"fecha": "2026-12-01", "accion": "enlace_interno"}\n')
    assert len(cambios.cargar(f, estricto=False)) == 1
    try:
        cambios.cargar(f)
    except ValueError:
        return
    raise AssertionError
