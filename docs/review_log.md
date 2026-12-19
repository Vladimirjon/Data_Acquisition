# Registro de revisiones, pruebas y uso de IA

> Registro exigido en las secciones 4, 15 y 16 de [`docs/enunciado.md`](enunciado.md).  
> No incluir secretos, credenciales ni conversaciones completas innecesarias.

## 1. Trazabilidad por módulo (M1–M8)

| Módulo | Responsable (Dev) | Revisor | Issue | PR | Decisión y evidencia de revisión | Suite de pruebas independientes | Commit integrado en `main` |
|---|---|---|---|---|---|---|---|
| M1 — Crawler | A (`Vladimirjon`) | B (`Almejandro04`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| M2 — Downloader | B (`Almejandro04`) | A (`Vladimirjon`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| M3 — Extractor clásico | A (`Vladimirjon`) | B (`Almejandro04`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| M4 — Extractor LLM | B (`Almejandro04`) | A (`Vladimirjon`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| M5 — Validación y robustez | A (`Vladimirjon`) | B (`Almejandro04`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| M6 — Construcción del corpus | B (`Almejandro04`) | A (`Vladimirjon`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| M7 — Motor de búsqueda | A (`Vladimirjon`) | B (`Almejandro04`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| M8 — Evaluación RI | B (`Almejandro04`) | A (`Vladimirjon`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |

## 2. Tareas transversales y datos anotados

| Tarea / Artefacto | Responsable | Revisor | Issue / PR | Evidencia de verificación | Commit en `main` |
|---|---|---|---|---|---|
| Fundación del repo, entorno `uv` y CI | A (`Vladimirjon`) | B (`Almejandro04`) | [#1](https://github.com/Vladimirjon/Data_Acquisition/issues/1) / [#37](https://github.com/Vladimirjon/Data_Acquisition/pull/37) | [CI del PR](https://github.com/Vladimirjon/Data_Acquisition/actions/runs/50118171024) en verde (Ubuntu y Windows): `uv sync --frozen`, `uv lock --check`, `ruff check`, `ruff format --check` y `pytest` (1 prueba de humo, sin red). Revisión de B en el PR #37. | [`2aa65a9`](https://github.com/Vladimirjon/Data_Acquisition/commit/2aa65a9) |
| Documentación base (README, CONTRIBUTING, AGENTS, STATE) | A (`Vladimirjon`) | B (`Almejandro04`) | [#2](https://github.com/Vladimirjon/Data_Acquisition/issues/2) / [#41](https://github.com/Vladimirjon/Data_Acquisition/pull/41) | Comandos de instalación y verificación del README ejecutados en un clon limpio en Windows 11, con los grupos `llm`, `notebook` y `dense`. Revisión de B: `PENDIENTE` | Se añade tras fusionar |
| Exploración del sitio y política de solicitudes | A / B | B / A | Exploración: [#3](https://github.com/Vladimirjon/Data_Acquisition/issues/3) / [#40](https://github.com/Vladimirjon/Data_Acquisition/pull/40). Política: evidencia del 404 y validación offline de la configuración; falta aprobación de A y B | Exploración (Claude Code, 2026-12-17): HTTP y DOM del navegador, ver [`architecture.md` §5](architecture.md); verificación manual de A con DevTools (mismo apartado); inspección propia y aprobación de B en el PR #40. Política: [#4](https://github.com/Vladimirjon/Data_Acquisition/issues/4), propuesta CP-1 pendiente de aprobación | Exploración: [`8bd251a`](https://github.com/Vladimirjon/Data_Acquisition/commit/8bd251a). Política: pendiente de integración |
| `sample_50.csv` y `gold_extraction.csv` | A + B | Cruzada | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| 10 variantes HTML de robustez | B (`Almejandro04`) | A (`Vladimirjon`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `queries.csv` y `qrels_50.csv` | A + B | Cruzada | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| Prueba de integración E2E | A (`Vladimirjon`) | B (`Almejandro04`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `notebooks/experiments.ipynb` y entrega | A (`Vladimirjon`) | B (`Almejandro04`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |

## 3. Registro de uso de herramientas de IA

Documentar cada interacción relevante siguiendo el enfoque de verificación independiente (*The Plausibility Trap*):

| Fecha | Integrante | Módulo / Issue | Prompt resumido (sin secretos) | Sugerencias aceptadas | Sugerencias rechazadas | Errores detectados | Evidencia de verificación independiente |
|---|---|---|---|---|---|---|---|
| 2026-12-17 | A | Fundación / #1 | A pidió a Claude Code, con el enunciado completo, extraer requisitos, crear issues, milestones y Project con reparto entre ambos, y preparar entorno, seguridad y documentación; Antigravity (Gemini) redactó el borrador y Claude Code lo verificó y publicó. | `uv` con pines exactos y `requirements.txt` exportado; CI en Ubuntu y Windows; `REQUISITOS.md` (R1–R92); backlog de 36 issues con módulos 4/4; diagrama Mermaid; `.gitattributes` que conserva los bytes de `data/raw/**`. | Bloquear M7 y M8 hasta terminar los módulos previos (impide trabajar en paralelo con fixtures); etiquetar la reconciliación de qrels como `type:review`. | Antigravity agotó el tiempo (59 min) sin informe final; usuario de B sin sustituir; `README.md` seguía como `readme.md` en el índice de Git (rompería el build en Linux); versión de `uv` sin fijar en CI; `<doc_id>` mal interpretado en Mermaid; este registro quedó sin completar hasta la revisión de B. | Comandos ejecutados por Claude Code en el equipo de A (`uv`, `ruff`, `pytest`, script de validación del backlog); [CI](https://github.com/Vladimirjon/Data_Acquisition/actions/runs/50118171024); revisión independiente de B en el PR #37. |
| 2026-12-17 | A | Exploración del sitio / #3 | A pidió a Claude Code explorar el sitio con pocas solicitudes, comparar HTML y DOM, redactar `architecture.md` §5 y preparar una guía de verificación con DevTools. | Resolver enlaces con `urljoin`, parsear `response.content` como UTF-8, limitar los selectores al contenedor del libro principal y seguir solo `li.next`. | Ninguna señalada por A. | Detectados durante la exploración (del sitio, no de la IA): respuesta sin `charset` y bloque `recently viewed` con precios de otros libros. Errores de la IA en el borrador, señalados por Antigravity (Gemini) y corregidos: `page-3.html` atribuido a la portada, verificación de A descrita como total, página 1 con tres URLs sin advertir, contenedores HTML sin precisar y pruebas del propio asistente presentadas como independientes. | Verificación manual de una muestra por A con DevTools ([`architecture.md` §5](architecture.md)); inspección propia de B con DevTools en el PR #40. Aparte, sin contar como verificación humana: Antigravity contrastó 12 URLs por HTTP y los datos coincidieron. |
| 2026-12-18 | A | Documentación base / #2 | A pidió a Claude Code comprobar y corregir la documentación base según los criterios del #2. | Avisar de que `uv sync` quita los grupos opcionales no indicados; pruebas del revisor mediante PR a la rama del módulo; aclarar en `AGENTS.md` y `CONTRIBUTING.md` que el registro de IA es obligatorio; actualizar `STATE.md` y el estado de la CI. | Ninguna por ahora. | Comandos de los grupos opcionales publicados en la fundación como verificados sin haberlos ejecutado; comando `PATCH` de `github_setup.md` que fallaba con 404. Señalados por Antigravity (Gemini) y corregidos: commits del revisor que invalidarían su aprobación, fechas de milestones sin actualizar en `backlog.md` y nombres de corpus distintos entre `AGENTS.md` y `data_dictionary.md`. | Pendiente de la revisión de B. |
| 2026-12-18 | B | Política CP-1 / #4 | Copilot redactó la política y sus valores por defecto. Codex y Gemini contrastaron el alcance y los casos de error por separado. | Pausa también tras fallos, respeto de la espera más larga y validación del destino de cada redirección. | No usar el 404 como permiso general ni ampliar el alcance a la implementación de M1/M2. | La primera versión describía la pausa solo después de una respuesta; también aplica a intentos que fallan. | Se contrastó la evidencia del GET de robots.txt, se verificaron offline los 12 valores declarados y pasó git diff --check. No se descargó el catálogo. Aprobación de ambos integrantes pendiente. |

## 4. Resumen de contribuciones individuales

- **Integrante A — Johann (`Vladimirjon`):** `PENDIENTE (actualizar antes de la entrega final)`
- **Integrante B — Jorge Torres (`Almejandro04`):** `PENDIENTE (actualizar antes de la entrega final)`
