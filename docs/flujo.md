# Flujo semanal: quién hace qué

```
 ┌────────────┐   ┌──────────────┐   ┌───────────────────┐   ┌────────────────────┐
 │ 1 EXPORTAR │ → │ 2 HALLAZGOS  │ → │ 3 SESIÓN DEL REPO │ → │ 4 EJECUTAR (si    │
 │ seoloop     │   │ resumen.md   │   │ lee LEEME, política│   │ está permitido)   │
 │ → datos-seo │   │ hallazgos.json│  │ y datos; escribe  │   │ y anotar en       │
 └────────────┘   └──────────────┘   │ el plan           │   │ seo/cambios.jsonl │
   automático        automático      └───────────────────┘   └────────────────────┘
                                          agente de Claude        agente de Claude
```

## Qué es automático y qué no
| Paso | Quién | Dónde corre | Estado |
|---|---|---|---|
| 1 Exportar Search Console a `datos-seo` | `seoloop export` | GitHub Actions (plantilla `workflows/gsc-export.yml`) o, si Actions no está disponible, `scripts/run-local.sh` en tu equipo | Si Actions no está disponible, la sesión del paso 3 exporta y sube ella la rama `datos-seo` |
| 2 Hallazgos etiquetados por política | `seoloop` | mismo job | automático |
| 3 Sesión de análisis y plan | un agente de Claude **por repo** | tarea programada de Claude (nube o local) o sesión abierta a mano | tarot: roles programados (`docs/seo-agentes.md`); asistencia y Cartógrafo: a mano |
| 4 Ejecución | el mismo agente, **solo acciones permitidas** | el repo (PR o commit directo según `politica.ejecucion`) | según repo |

El paquete **nunca** escribe páginas ni abre PRs de contenido: lo hacen los agentes de cada repo, con sus reglas (tono, YMYL, fuentes,
tests) y bajo su política. Un repo congelado (Cartógrafo) llega hasta el paso 3: el plan queda escrito y los hallazgos bloqueados esperan.

## Dónde corre la sesión de Claude (paso 3)
- **Nube** (tareas programadas de Claude): corre aunque tu equipo esté apagado; lee los datos desde GitHub (`datos-seo`), que por eso es una rama y no un fichero local.
- **Local** (tareas programadas de la app de escritorio): solo corre con el equipo encendido y la app abierta.
- Cada repo elige; el estándar es el mismo: la sesión empieza por `seo/LEEME.md`.

## Frecuencia
Semanal por defecto (lunes). Cada repo puede cambiarla: la exportación y la sesión son independientes y pueden tener ritmos distintos
(p. ej. exportar semanalmente y revisar cada dos semanas si el volumen es bajo).
