import json

from seoloop import geo

BUENA = ("<html lang='es'><head><title>T</title><meta name='description' content='d'><link rel='canonical' href='https://x.com/a/'>"
         "<script type='application/ld+json'>" + json.dumps({"@context": "https://schema.org", "@graph": [
             {"@type": "Article", "datePublished": "2026-01-01", "dateModified": "2026-02-01"}]}) + "</script></head>"
         "<body><h1>Hola</h1><p>" + "palabra " * 200 + "</p><script>var x = 'no cuenta';</script></body></html>")


def tipos(h):
    return {x["tipo"] for x in h}


def test_robots_bloqueo_de_bots_de_ia():
    h = geo.revisar_robots("User-agent: GPTBot\nDisallow: /\nUser-agent: CCBot\nDisallow: /\nUser-agent: *\nAllow: /\n", "https://x.com")
    por = {x["detalle"].split()[0]: x["gravedad"] for x in h if x["tipo"].startswith("robots_bloquea")}
    assert por == {"GPTBot": "error", "CCBot": "aviso"}          # un bot de citas bloqueado es error; solo-entrenamiento, aviso
    assert "robots_sin_sitemap" in tipos(h)


def test_robots_comodin_permite_y_con_sitemap_no_da_hallazgos():
    assert geo.revisar_robots("User-agent: *\nDisallow: /api/\nSitemap: https://x.com/sitemap.xml\n", "https://x.com") == []


def test_llms():
    assert geo.revisar_llms(200, "text/plain; charset=utf-8", "# Sitio\n> x") == []
    assert tipos(geo.revisar_llms(404, "text/html", "")) == {"sin_llms_txt"}
    assert tipos(geo.revisar_llms(200, "text/html", "<html>")) == {"llms_txt_raro"}


def test_pagina_buena_no_da_hallazgos():
    assert geo.revisar_pagina("/a/", BUENA) == []


def test_pagina_cascara_js_y_sin_datos():
    h = geo.revisar_pagina("/app/", "<html><head></head><body><div id='root'></div><script>render()</script></body></html>")
    assert {"poco_texto_en_html", "sin_title", "sin_description", "sin_canonical", "sin_lang", "h1", "sin_datos_estructurados"} <= tipos(h)
    assert [x for x in h if x["tipo"] == "poco_texto_en_html"][0]["gravedad"] == "error"


def test_jsonld_invalido_y_articulo_sin_fechas():
    mal = BUENA.replace('"dateModified": "2026-02-01"', '"x": 1')
    assert tipos(geo.revisar_pagina("/a/", mal)) == {"articulo_sin_fechas"}
    roto = BUENA.replace("</head>", "<script type='application/ld+json'>{no es json</script></head>")
    assert "jsonld_invalido" in tipos(geo.revisar_pagina("/a/", roto))


def test_auditar_con_red_simulada():
    paginas = {"https://x.com/robots.txt": (200, "text/plain", "User-agent: *\nAllow: /\nSitemap: https://x.com/s.xml"),
               "https://x.com/llms.txt": (404, "text/html", ""), "https://x.com/": (200, "text/html", BUENA),
               "https://x.com/rota/": (500, "text/html", "")}
    h = geo.auditar("https://x.com", ["/", "/rota/"], descargar=lambda u: paginas[u])
    assert tipos(h) == {"sin_llms_txt", "pagina_no_responde"}


def test_desafio_antibots_no_se_confunde_con_fallo_del_sitio():
    h = geo.auditar("https://x.com", ["/"], descargar=lambda u: (403, "text/html", "<title>Just a moment...</title>"))
    assert tipos(h) == {"no_verificable"} and h[0]["gravedad"] == "aviso"


def test_informe_y_muestra():
    assert "Todo en orden" in geo.informe_md("https://x.com", [], 1)
    assert geo.rutas_de_muestra(["/a/", "/"]) == ["/", "/a/"]
