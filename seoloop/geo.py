"""`seoloop geo`: comprobaciones de visibilidad en asistentes de IA (GEO) que no necesitan datos externos.

Solo mira lo que el propio sitio sirve: `robots.txt` (¿entran los bots de IA?), `llms.txt`, y en una muestra de páginas del sitemap
que haya texto en el HTML (no una cáscara de JavaScript), datos estructurados válidos, title, description, canonical, `lang`, y
`dateModified` en los artículos. No mide citas ni visibilidad en los motores (eso necesita sondeos de pago y, con poco tráfico, es ruido).

Las funciones puras reciben texto; `auditar` recibe un `descargar(url) -> (estado, tipo, texto)` para poder probarla sin red.
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib import request
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

# Bots de asistentes de IA y de búsqueda con IA. Los de solo-entrenamiento (CCBot, Google-Extended, Applebot-Extended) no cuentan
# como error si se bloquean: es una decisión legítima del dueño y no afecta a las citas; los demás sí.
BOTS_CITA = ["OAI-SearchBot", "ChatGPT-User", "GPTBot", "ClaudeBot", "Claude-SearchBot", "Claude-User", "PerplexityBot", "Perplexity-User"]
BOTS_ENTRENAMIENTO = ["CCBot", "Google-Extended", "Applebot-Extended"]
MIN_PALABRAS = 120   # texto visible mínimo en el HTML servido; por debajo suele ser una página que solo se rellena con JavaScript
DESAFIO = re.compile(r"just a moment|attention required|cf-chl|enable javascript and cookies", re.I)


def hallazgo(gravedad: str, tipo: str, ruta: str, detalle: str) -> dict:
    return {"gravedad": gravedad, "tipo": tipo, "ruta": ruta, "detalle": detalle}   # gravedad: error | aviso


def revisar_robots(texto: str, dominio: str, bots_cita=BOTS_CITA, bots_entrenamiento=BOTS_ENTRENAMIENTO) -> list[dict]:
    rp = RobotFileParser()
    rp.parse(texto.splitlines())
    raiz = dominio.rstrip("/") + "/"
    out = []
    for bot in bots_cita:
        if not rp.can_fetch(bot, raiz):
            out.append(hallazgo("error", "robots_bloquea_bot_ia", "/robots.txt", f"{bot} no puede entrar en la portada: el sitio no puede salir en sus respuestas"))
    for bot in bots_entrenamiento:
        if not rp.can_fetch(bot, raiz):
            out.append(hallazgo("aviso", "robots_bloquea_entrenamiento", "/robots.txt", f"{bot} bloqueado (solo entrenamiento; no afecta a las citas): confirmar que es intencionado"))
    if "sitemap:" not in texto.lower():
        out.append(hallazgo("aviso", "robots_sin_sitemap", "/robots.txt", "robots.txt no indica el sitemap"))
    return out


def revisar_llms(estado: int, tipo: str, texto: str) -> list[dict]:
    if estado != 200:
        return [hallazgo("aviso", "sin_llms_txt", "/llms.txt", f"/llms.txt responde {estado}")]
    if "text/" not in tipo.lower() or not texto.lstrip().startswith("#"):
        return [hallazgo("aviso", "llms_txt_raro", "/llms.txt", "debería ser texto Markdown que empiece por «# Nombre del sitio»")]
    return []


class _Cabeza(HTMLParser):
    """Recoge lo que se mira de una página: etiquetas de la cabeza, JSON-LD y texto visible."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.descripcion = ""
        self.canonical = ""
        self.lang = ""
        self.h1 = 0
        self.jsonld: list[str] = []
        self.texto: list[str] = []
        self._en: list[str] = []
        self._ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._en.append(tag)
        if tag == "html":
            self.lang = a.get("lang") or ""
        elif tag == "meta" and (a.get("name") or "").lower() == "description":
            self.descripcion = a.get("content") or ""
        elif tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonical = a.get("href") or ""
        elif tag == "h1":
            self.h1 += 1
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._ld = True
            self.jsonld.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._ld = False
        while self._en and self._en.pop() != tag:
            pass

    def handle_data(self, data):
        if self._ld:
            self.jsonld[-1] += data
        elif "title" in self._en and not self.title:
            self.title = data.strip()
        elif not {"script", "style", "noscript", "template"} & set(self._en):
            self.texto.append(data)


def _tipos(nodo) -> list[tuple[str, dict]]:
    """Todos los (tipo, objeto) del JSON-LD, incluido `@graph`."""
    if isinstance(nodo, list):
        return [x for n in nodo for x in _tipos(n)]
    if not isinstance(nodo, dict):
        return []
    out = []
    t = nodo.get("@type")
    for nombre in ([t] if isinstance(t, str) else t or []):
        out.append((nombre, nodo))
    return out + _tipos(nodo.get("@graph", []))


def revisar_pagina(ruta: str, html: str) -> list[dict]:
    p = _Cabeza()
    p.feed(html)
    out = []
    palabras = len(" ".join(p.texto).split())
    if palabras < MIN_PALABRAS:
        out.append(hallazgo("error", "poco_texto_en_html", ruta, f"{palabras} palabras en el HTML servido: los asistentes no ejecutan JavaScript"))
    if not p.title:
        out.append(hallazgo("aviso", "sin_title", ruta, "falta <title>"))
    if not p.descripcion:
        out.append(hallazgo("aviso", "sin_description", ruta, "falta meta description"))
    if not p.canonical:
        out.append(hallazgo("aviso", "sin_canonical", ruta, "falta canonical"))
    if not p.lang:
        out.append(hallazgo("aviso", "sin_lang", ruta, "falta el atributo lang de <html>"))
    if p.h1 != 1:
        out.append(hallazgo("aviso", "h1", ruta, f"hay {p.h1} <h1> (debería haber uno)"))
    objetos = []
    for bruto in p.jsonld:
        try:
            objetos += _tipos(json.loads(bruto))
        except ValueError:
            out.append(hallazgo("error", "jsonld_invalido", ruta, "un bloque JSON-LD no es JSON válido"))
    if not p.jsonld:
        out.append(hallazgo("aviso", "sin_datos_estructurados", ruta, "sin JSON-LD"))
    for tipo, o in objetos:
        if tipo in ("Article", "BlogPosting", "NewsArticle") and not (o.get("datePublished") and o.get("dateModified")):
            out.append(hallazgo("aviso", "articulo_sin_fechas", ruta, f"{tipo} sin datePublished/dateModified"))
    return out


def descargar(url: str, espera: int = 20) -> tuple[int, str, str]:
    req = request.Request(url, headers={"User-Agent": "seoloop-geo/0.1 (+https://github.com/0scarrrrr/seo-loop)"})
    try:
        with request.urlopen(req, timeout=espera) as r:  # noqa: S310  (URL del propio sitio, de la configuración)
            return r.status, r.headers.get("Content-Type", ""), r.read(2_000_000).decode("utf-8", "replace")
    except HTTPError as e:
        return e.code, e.headers.get("Content-Type", "") if e.headers else "", e.read(20_000).decode("utf-8", "replace")
    except (URLError, OSError) as e:
        return 0, "", str(e)


def auditar(dominio: str, rutas: list[str], descargar=descargar) -> list[dict]:
    """Robots, llms.txt y la muestra de páginas. Un desafío anti-bots (p. ej. Cloudflare) no se confunde con un fallo del sitio."""
    d = dominio.rstrip("/")
    out = []
    estado, _, texto = descargar(d + "/robots.txt")
    if estado == 200:
        out += revisar_robots(texto, d)
    elif DESAFIO.search(texto or "") or estado in (403, 429):
        out.append(hallazgo("aviso", "no_verificable", "/robots.txt", f"respuesta {estado} (¿desafío anti-bots?): esta comprobación no puede ver el sitio como un cliente sin verificar; revisar en el panel del CDN"))
        return out
    else:
        out.append(hallazgo("aviso", "sin_robots", "/robots.txt", f"/robots.txt responde {estado}"))
    estado, tipo, texto = descargar(d + "/llms.txt")
    out += revisar_llms(estado, tipo, texto)
    for ruta in rutas:
        estado, _, html = descargar(d + ruta)
        if estado != 200:
            out.append(hallazgo("error" if estado else "aviso", "pagina_no_responde", ruta, f"responde {estado}"))
            continue
        out += revisar_pagina(ruta, html)
    return out


def rutas_de_muestra(rutas: list[str]) -> list[str]:
    """La portada siempre entra en la muestra."""
    return ["/"] + [r for r in rutas if r != "/"]


def informe_md(dominio: str, hallazgos: list[dict], n_paginas: int) -> str:
    host = urlparse(dominio).netloc or dominio
    errores = [h for h in hallazgos if h["gravedad"] == "error"]
    avisos = [h for h in hallazgos if h["gravedad"] == "aviso"]
    L = [f"# GEO · {host}", "", f"{n_paginas} páginas de muestra · {len(errores)} errores · {len(avisos)} avisos", ""]
    for titulo, lista in (("Errores", errores), ("Avisos", avisos)):
        if lista:
            L += [f"## {titulo}", *(f"- `{h['ruta']}` · {h['tipo']} · {h['detalle']}" for h in lista), ""]
    if not hallazgos:
        L.append("_Todo en orden._")
    return "\n".join(L)
