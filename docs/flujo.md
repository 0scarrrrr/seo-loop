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

## Reglas comunes de la sesión (paso 3)

**Autonomía total (decisión del dueño, 29-dic-2026).** Los agentes deciden, escriben y publican también las entradas nuevas que tengan sentido
(datos de búsqueda, cambio real o calendario), sin pedir aprobación. Sin fuente fiable no se publica el dato. El dueño recibe el aviso de lo
publicado, con **el enlace de cada página publicada o cambiada**, y da su opinión después.
Valen para todos los sitios; cada repo añade las suyas (tono, fuentes, control antes de publicar) y no copia estas.
1. **Primero el sitio entero, luego las páginas.** Leer la tabla semana a semana de `resumen.md`. Si avisa de una caída general,
   no se revierte ni se culpa a un cambio de página por ella, y la semana se dedica a entenderla.
2. **Una vez al mes, mirar la estrategia**: qué tipo de página e idioma rinde, qué parar y qué viene en las próximas 8 semanas.
   **Y la demanda de fuera**, no solo Search Console (que solo enseña donde ya se aparece): qué se busca más, también en temas sin página
   (tendencias, sugerencias de Google, búsqueda web, calendario), con fuente y sin inventar volúmenes.
   Con un solo agente lo hace él; con varios roles, uno de ellos (director) manda sobre los demás.
3. **Nada se queda esperando una aprobación.** Lo permitido por la política se ejecuta; lo que es del dueño se le pide una vez y con claridad.
4. **Vigilar resultados, no entregas**: que exista un informe o un PR no basta; lo decidido tiene que estar publicado.
5. **Mensaje final al dueño**: primera línea `OK`, `NO OK` o `NECESITA ACCIÓN TUYA`, con « · » y una frase. `OK`: hecho o nada que
   hacer. `NO OK`: algo falló y lo arreglan los agentes. `NECESITA ACCIÓN TUYA`: solo si únicamente él puede hacerlo. Después,
   como máximo 5 líneas sin jerga.

## Dónde corre la sesión de Claude (paso 3)
- **Nube** (tareas programadas de Claude): corre aunque tu equipo esté apagado; lee los datos desde GitHub (`datos-seo`), que por eso es una rama y no un fichero local.
- **Local** (tareas programadas de la app de escritorio): solo corre con el equipo encendido y la app abierta.
- Cada repo elige; el estándar es el mismo: la sesión empieza por `seo/LEEME.md`.

## Frecuencia
Semanal por defecto (lunes). Cada repo puede cambiarla: la exportación y la sesión son independientes y pueden tener ritmos distintos
(p. ej. exportar semanalmente y revisar cada dos semanas si el volumen es bajo).
