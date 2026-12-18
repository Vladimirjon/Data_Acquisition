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
| Fundación del repo, entorno `uv` y CI | A (`Vladimirjon`) | B (`Almejandro04`) | [#1](https://github.com/Vladimirjon/Data_Acquisition/issues/1) / [#37](https://github.com/Vladimirjon/Data_Acquisition/pull/37) | [CI del PR](https://github.com/Vladimirjon/Data_Acquisition/actions/runs/50118171024) en verde (Ubuntu y Windows): `uv sync --frozen`, `uv lock --check`, `ruff check`, `ruff format --check` y `pytest` (1 prueba de humo, sin red). Revisión de B en el PR #37. | Se añade tras fusionar |
| Exploración del sitio y política de solicitudes | A / B | B / A | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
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

## 4. Resumen de contribuciones individuales

- **Integrante A — Johann (`Vladimirjon`):** `PENDIENTE (actualizar antes de la entrega final)`
- **Integrante B — Jorge Torres (`Almejandro04`):** `PENDIENTE (actualizar antes de la entrega final)`
