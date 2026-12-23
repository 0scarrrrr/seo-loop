# Estándar de política y registro de cambios

**El paquete observa y propone; la política del repo manda.** `seoloop` nunca ejecuta cambios de contenido ni abre PRs de contenido
en un repo que tenga su propio plan SEO. Lo que produce son *hallazgos*, y cada repo decide qué hacer con ellos.

## 1. Cuatro capas
| Capa | Qué es | Quién la escribe |
|---|---|---|
| Hechos | Datos de Search Console, indexación, series diarias | `seoloop export` (automático) |
| Hallazgos | Observaciones con la acción que implican (`hallazgos.json`, `resumen.md`) | `seoloop` |
| Política | Qué acciones se pueden hacer hoy y por qué no (`seo.config.json` → `politica`) | el dueño del repo |
| Ejecución | Plan, tareas, reglas de contenido, YMYL, tono (PLAYBOOK, CLAUDE.md, docs/seo.md…) | cada repo; el paquete no las conoce |

Regla de precedencia: **política y documentos del repo > hallazgos del paquete**. Si chocan, gana el repo y el hallazgo queda
etiquetado, no borrado (así se acumula una cola para cuando se levante el bloqueo).

## 2. Vocabulario cerrado de acciones
`crear_url`, `cambiar_snippet` (title/description/H1), `cambiar_cuerpo`, `mejorar_enlaces`, `podar_o_redirigir`, `idioma_nuevo`.
El registro de cambios admite además `enlace_interno` y `pagina_noindex` (describen lo hecho; la política no las regula).
Cada tipo de hallazgo implica una (p. ej. CTR bajo → `cambiar_snippet`; consulta sin página → `crear_url`). Sin diagnóstico: `no_indexada`.

## 3. `politica` en `seo.config.json`
```json
"politica": {
  "documentos": ["CLAUDE.md", "docs/seo.md"],          // lo que manda; los agentes lo leen antes de proponer nada
  "ejecucion": "humano | agente_con_pr | agente_directo",
  "acciones": {
    "crear_url": {"estado": "bloqueada", "motivo": "congelación de recuperación", "revision": "2027-01-15"},
    "cambiar_cuerpo": {"estado": "permitida", "nota": "un despliegue al día"}
  },
  "no_tocar": [{"patron": "^/es/$", "hasta": "2027-01-30", "motivo": "en medición"}],
  "notas": ["Datos fiscales: solo con fuente oficial (PLAYBOOK §3.5)"]
}
```
- Estados: `permitida` (por defecto si no se nombra), `bloqueada` (con `motivo`, y `revision` si hay fecha), `requiere_dueno`.
- `no_tocar`: páginas que no deben cambiarse hasta una fecha (en medición, publicación programada…). Gana sobre el estado de la acción.
- `revision` vencida se avisa en el informe: un bloqueo sin fecha de revisión se olvida.
- `seoloop validar` comprueba todo esto; `seoloop politica` imprime «qué se puede hacer hoy» (primer paso de cualquier agente).

## 4. Registro de cambios: `seo/cambios.jsonl`
Una línea por cambio con efecto SEO (los agentes y personas lo añaden al hacer el cambio):
```json
{"fecha":"2026-11-30","paginas":["/","/es/*"],"accion":"cambiar_snippet","nota":"enfoque del inicio","ref":"REGISTRO 2026-11-30"}
```
`paginas` vacío = todo el sitio; `*` final = prefijo. Con él, `seoloop measure RUTA FECHA` avisa de **confusores**: otros cambios, en
esa página o en todo el sitio, dentro de la ventana de medición. Es la mitad de la honestidad de un experimento.
Para sembrarlo desde registros antiguos: `seoloop importar-cambios FICHERO --formato registro-h2|tabla-md`.

## 5. Qué añade cada repo a su propio proceso (una frase)
> Al hacer un cambio con efecto SEO, añade una línea a `seo/cambios.jsonl`. Antes de proponer o hacer nada, lee `seoloop politica`
> (o la rama `datos-seo`: `gsc/resumen.md` y `gsc/hallazgos.json`). Los hallazgos son ideas: se priorizan con el plan del repo.
