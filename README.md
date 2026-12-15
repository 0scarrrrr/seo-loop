# seoloop

Ciclo SEO medible a partir de Google Search Console: **exportar → analizar → medir**, pensado para que lo trabajen agentes de
Claude (o personas) desde el repo de cada sitio. Extraído de `web-tarot` (tarotyastros.es).

- `seoloop export SALIDA` descarga rendimiento, serie diaria por página y estado de indexación (muestreado) y escribe `resumen.md`.
- `seoloop analyze DATOS` regenera el resumen en local.
- `seoloop measure RUTA AAAA-MM-DD` compara N días antes y después de un cambio y avisa si hay pocas impresiones.
- `seoloop check` comprueba que la cuenta de servicio ve la propiedad.

## Uso en un sitio
1. Copia `examples/<sitio>.seo.config.json` a `seo.config.json` en la raíz del repo del sitio y ajústalo.
2. Añade la cuenta de servicio como usuaria (Restringido basta) en Search Console → Ajustes → Usuarios y permisos.
3. Copia `workflows/gsc-export.yml` a `.github/workflows/seo-gsc.yml` y crea los secretos `GSC_SERVICE_ACCOUNT_JSON` y `SEOLOOP_TOKEN`.
4. Lanza el workflow a mano (con `desde` para rellenar el histórico). Los agentes leen la rama `datos-seo`.

`modo: congelado` en la config significa que los roles de contenido no abren PR (solo análisis y avisos); lo lee el manual de roles.

## Desarrollo
```bash
pip install -e '.[dev]' && pytest
```

## Estado
v0.1: núcleo extraído y con tests; el sitio origen aún usa sus propios scripts. Plan: `docs/plan-paquete-seo.md` de `web-tarot`.
