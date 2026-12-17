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
| Fundación del repo, entorno `uv` y CI | A (`Vladimirjon`) | B (`Almejandro04`) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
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
| `YYYY-MM-DD` | `A / B` | `Mx / #NN` | `Resumen del prompt y especificación entregada` | `Qué se adoptó` | `Qué se descartó y por qué` | `Defectos encontrados al contrastar` | `Comando ejecutado, HTML real o cálculo manual` |

## 4. Resumen de contribuciones individuales

- **Integrante A — Johann (`Vladimirjon`):** `PENDIENTE (actualizar antes de la entrega final)`
- **Integrante B — Jorge Torres (`Almejandro04`):** `PENDIENTE (actualizar antes de la entrega final)`
