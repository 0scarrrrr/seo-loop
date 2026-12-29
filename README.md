# seoloop

Ciclo SEO medible a partir de Google Search Console: **exportar → analizar → medir**, pensado para que lo trabajen agentes de
Claude (o personas) desde el repo de cada sitio. Extraído de `web-tarot` (tarotyastros.es).

- `seoloop export SALIDA` descarga rendimiento, serie diaria por página y estado de indexación (muestreado) y escribe `resumen.md`.
- `seoloop analyze DATOS` regenera el resumen en local.
- `seoloop measure RUTA AAAA-MM-DD` compara N días antes y después de un cambio; avisa si hay pocas impresiones o si el resto del sitio se movió igual.
- `resumen.md` incluye el sitio entero semana a semana y avisa de caídas generales.
- `seoloop check` comprueba que la cuenta de servicio ve la propiedad.
- `seoloop geo [--paginas N]` comprueba la visibilidad en asistentes de IA con lo que el sitio sirve (sin datos externos): `robots.txt` (bots de IA permitidos), `llms.txt`, y en una muestra del sitemap texto en el HTML, JSON-LD válido, title/description/canonical/`lang`/un H1 y fechas en los artículos. Sale con código 1 si hay errores. No mide citas en los motores: con poco tráfico sería ruido.
- `seoloop politica` imprime qué acciones se pueden hacer hoy; `seoloop validar` comprueba la configuración; `seoloop importar-cambios` siembra `seo/cambios.jsonl` desde registros antiguos.

## Uso en un sitio
1. Copia `examples/<sitio>.seo.config.json` a `seo.config.json` en la raíz del repo del sitio y ajústalo.
2. Añade la cuenta de servicio como usuaria (Restringido basta) en Search Console → Ajustes → Usuarios y permisos.
3. Copia `workflows/gsc-export.yml` a `.github/workflows/seo-gsc.yml` y crea el secreto `GSC_SERVICE_ACCOUNT_JSON`.
4. Lanza el workflow a mano (con `desde` para rellenar el histórico). Los agentes leen la rama `datos-seo`.

**Política y registro de cambios**: cada repo declara qué se puede hacer hoy (`politica`) y registra sus cambios (`seo/cambios.jsonl`); el paquete etiqueta los hallazgos y avisa de confusores al medir. Estándar: [docs/politica.md](docs/politica.md); primer paso de los agentes: [playbook/PRIMER-PASO.md](playbook/PRIMER-PASO.md).

## Desarrollo
```bash
pip install -e '.[dev]' && pytest
```

## Estado
Núcleo extraído y con tests; el sitio origen aún usa sus propios scripts. Instala una versión fija (`…seo-loop.git@<etiqueta o SHA>`), no la punta de `main`. Plan: `docs/plan-paquete-seo.md` de `web-tarot`.

## Cómo leer los números
- Totales y páginas salen de `paginas_diario.csv` (incluye las búsquedas anónimas); las consultas solo cubren una parte.
- `export` descarga 120 días de serie diaria para que `measure` tenga el periodo anterior al cambio.
- `measure` no concluye si la ventana posterior no ha terminado (`aun_no`) o falta el periodo anterior (`sin_historico`).
- «Sin impresiones» solo implica poda con 90 días o más de histórico.
- Con otros cambios en la ventana el resultado es «NO CONCLUYENTE», no «Fiable». `--ref` dice cuál de los cambios del día se mide.
- `sin_datos` (ruta o consulta mal escrita) y `sin_linea_base` (página nueva) no son resultados.
- `measure RUTA FECHA --consulta "texto"` mide una consulta (`consultas_diario.csv`); con RUTA `'*'`, en cualquier página.
- `export` sale con error sin credencial, y avisa en `resumen.md` si fallan inspecciones de indexación.
