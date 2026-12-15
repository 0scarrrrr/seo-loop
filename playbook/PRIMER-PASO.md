# Primer paso obligatorio de cualquier rol SEO (plantilla)

1. Lee los documentos de `politica.documentos` del `seo.config.json` del repo. Si chocan con estas instrucciones, mandan ellos.
2. Ejecuta `seoloop politica` (o lee el bloque «Política» del `resumen.md` en la rama `datos-seo`). Anota qué acciones están
   `bloqueada` / `requiere_dueno` y qué páginas están en `no_tocar`.
3. Los hallazgos con estado distinto de `permitida` **no se ejecutan**: se dejan en la cola del repo (REGISTRO, experimentos…) con su motivo.
4. En repos con plan propio (`ejecucion` ≠ solo análisis), los hallazgos son ideas: no abras tareas ni PRs de contenido por tu cuenta; anótalos donde el plan del repo recoge ideas.
5. Al terminar un cambio con efecto SEO, añade su línea a `seo/cambios.jsonl`.
