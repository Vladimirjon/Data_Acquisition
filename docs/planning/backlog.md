# Backlog del proyecto — Books to Scrape (RI)

Fuente estructurada: [`docs/planning/backlog.json`](backlog.json).  
Integrantes: **Johann** (Integrante A, GitHub `Vladimirjon`) y **Jorge Torres** ("Alejandro", Integrante B, GitHub `Almejandro04`).  
Fechas de milestones (`due`): it0 18-dic, it1 19-dic, it2 21-dic, it3 22-dic, it4 23-dic y entrega interna 24-dic-2026 (fuente: `backlog.json`).

---

## Iteración 0 — Fundación y exploración (`it0`)

| Key | Título | Responsable | Revisor | Puntos | Dependencias |
|---|---|---|---|---:|---|
| `setup-repo-env` | Configuración del repositorio, entorno uv, CI y seguridad | `Vladimirjon` | `Almejandro04` | 5 | — |
| `docs-repo-guides` | Documentación base del repositorio (README, CONTRIBUTING, AGENTS, STATE) | `Vladimirjon` | `Almejandro04` | 3 | `setup-repo-env` |
| `site-exploration-arch` | Exploración inicial de Books to Scrape y completar docs/architecture.md | `Vladimirjon` | `Almejandro04` | 3 | `setup-repo-env` |
| `crawl-policy-robots` | Revisión de robots.txt y acuerdo de política de solicitudes | `Almejandro04` | `Vladimirjon` | 2 | `setup-repo-env` |
| `data-contracts-dict` | Contratos de interfaz, selectores descubiertos y fixtures en docs/data_dictionary.md | `Vladimirjon` | `Almejandro04` | 3 | `site-exploration-arch`, `crawl-policy-robots` |

## Iteración 1 — Crawler y Downloader (M1, M2) (`it1`)

| Key | Título | Responsable | Revisor | Puntos | Dependencias |
|---|---|---|---|---:|---|
| `m1-crawler-impl` | M1: especificación e implementación del crawler (urls.csv) | `Vladimirjon` | `Almejandro04` | 5 | `data-contracts-dict` |
| `m1-crawler-review` | M1: revisión y pruebas independientes del crawler | `Almejandro04` | — | 3 | `m1-crawler-impl` |
| `m2-downloader-impl` | M2: especificación e implementación del downloader (HTML y crawl_log.csv) | `Almejandro04` | `Vladimirjon` | 5 | `data-contracts-dict`, `crawl-policy-robots` |
| `m2-downloader-review` | M2: revisión, pruebas independientes y verificación de cobertura del downloader | `Vladimirjon` | — | 3 | `m2-downloader-impl`, `m1-crawler-review` |

## Iteración 2 — Extractores y gold standard (M3, M4) (`it2`)

| Key | Título | Responsable | Revisor | Puntos | Dependencias |
|---|---|---|---|---:|---|
| `sample-50-selection` | Selección reproducible de sample_50.csv con semilla fija | `Vladimirjon` | `Almejandro04` | 2 | `m2-downloader-review` |
| `gold-annotate-a` | Anotación manual del gold standard: 25 fichas (Integrante A) | `Vladimirjon` | `Almejandro04` | 3 | `sample-50-selection` |
| `gold-annotate-b` | Anotación manual del gold standard: 25 fichas (Integrante B) | `Almejandro04` | `Vladimirjon` | 3 | `sample-50-selection` |
| `gold-verify-freeze` | Verificación cruzada, resolución de desacuerdos y congelado de gold_extraction.csv | `Vladimirjon` | `Almejandro04` | 2 | `gold-annotate-a`, `gold-annotate-b` |
| `eval-comparison-rules` | Definir reglas de normalización y comparación para la evaluación de extracción | `Vladimirjon` | `Almejandro04` | 2 | `data-contracts-dict`, `sample-50-selection` |
| `m3-classical-impl` | M3: especificación e implementación del extractor clásico (books_classical.csv) | `Vladimirjon` | `Almejandro04` | 5 | `data-contracts-dict`, `m2-downloader-review` |
| `m3-classical-review` | M3: revisión y pruebas independientes del extractor clásico | `Almejandro04` | — | 3 | `m3-classical-impl` |
| `m4-llm-impl` | M4: especificación e implementación del extractor y enriquecedor LLM | `Almejandro04` | `Vladimirjon` | 8 | `data-contracts-dict`, `sample-50-selection` |
| `m4-llm-review` | M4: revisión y pruebas independientes del extractor LLM | `Vladimirjon` | — | 3 | `m4-llm-impl` |

## Iteración 3 — Validación y corpus (M5, M6) (`it3`)

| Key | Título | Responsable | Revisor | Puntos | Dependencias |
|---|---|---|---|---:|---|
| `robustness-variants` | Diseño y generación de 10 variantes HTML para el experimento de robustez | `Almejandro04` | `Vladimirjon` | 3 | `gold-verify-freeze` |
| `m5-validation-impl` | M5: especificación e implementación de evaluación de calidad y robustez | `Vladimirjon` | `Almejandro04` | 5 | `eval-comparison-rules`, `gold-verify-freeze`, `m3-classical-review`, `m4-llm-review`, `robustness-variants` |
| `m5-validation-review` | M5: revisión y pruebas independientes de validación y robustez | `Almejandro04` | — | 3 | `m5-validation-impl` |
| `m6-corpus-impl` | M6: especificación e implementación de corpus A, B y C (y A50/B50/C50) | `Almejandro04` | `Vladimirjon` | 5 | `data-contracts-dict`, `m3-classical-review`, `m4-llm-review` |
| `m6-corpus-review` | M6: revisión y pruebas independientes de construcción del corpus | `Vladimirjon` | — | 3 | `m6-corpus-impl` |

## Iteración 4 — Búsqueda y evaluación RI (M7, M8) (`it4`)

| Key | Título | Responsable | Revisor | Puntos | Dependencias |
|---|---|---|---|---:|---|
| `ir-queries-design` | Definición de necesidades de información y consultas en inglés (queries.csv) | `Vladimirjon` | `Almejandro04` | 2 | `gold-verify-freeze`, `m6-corpus-review` |
| `qrels-judge-a` | Juicios de relevancia graduada (50 libros × consultas) — Integrante A | `Vladimirjon` | `Almejandro04` | 3 | `ir-queries-design` |
| `qrels-judge-b` | Juicios de relevancia graduada (50 libros × consultas) — Integrante B | `Almejandro04` | `Vladimirjon` | 3 | `ir-queries-design` |
| `qrels-reconcile-freeze` | Reconciliación de desacuerdos y congelado de qrels_50.csv | `Almejandro04` | `Vladimirjon` | 2 | `qrels-judge-a`, `qrels-judge-b` |
| `m7-retrieval-impl` | M7: especificación e implementación del motor de búsqueda (BM25 y Dense Retrieval) | `Vladimirjon` | `Almejandro04` | 5 | `data-contracts-dict` (blanda: corrida final tras `m6-corpus-review` e `ir-queries-design`) |
| `m7-retrieval-review` | M7: revisión y pruebas independientes del motor de búsqueda | `Almejandro04` | — | 3 | `m7-retrieval-impl` |
| `m8-evaluation-impl` | M8: especificación e implementación de evaluación RI (Precision@5 y NDCG@10) | `Almejandro04` | `Vladimirjon` | 5 | `data-contracts-dict` (blanda: corrida final tras `qrels-reconcile-freeze` y `m7-retrieval-review`) |
| `m8-evaluation-review` | M8: revisión y pruebas independientes de evaluación RI | `Vladimirjon` | — | 3 | `m8-evaluation-impl` |
| `integration-e2e-test` | Prueba de integración local extremo a extremo (manifiesto → ranking y métricas) | `Vladimirjon` | `Almejandro04` | 3 | `m7-retrieval-review`, `m8-evaluation-review` |

## Entrega — Notebook, informe y cierre (`delivery`)

| Key | Título | Responsable | Revisor | Puntos | Dependencias |
|---|---|---|---|---:|---|
| `review-log-maintenance` | Consolidación y auditoría de docs/review_log.md (PRs, pruebas y uso de IA) | `Vladimirjon` | `Almejandro04` | 2 | `m8-evaluation-review` |
| `notebook-experiments` | Ensamblaje y ejecución reproducible de notebooks/experiments.ipynb | `Vladimirjon` | `Almejandro04` | 5 | `m5-validation-review`, `m8-evaluation-review`, `integration-e2e-test` |
| `report-conclusions` | Redacción del informe de análisis de errores y conclusiones requeridas | `Vladimirjon` | `Almejandro04` | 3 | `notebook-experiments` |
| `final-delivery-release` | Empaquetado de entrega final (verificación de main, etiqueta/hash y copia de datos) | `Vladimirjon` | `Almejandro04` | 2 | `report-conclusions`, `review-log-maintenance` |

---

## Reparto de carga y módulos

Cifras calculadas directamente desde [`backlog.json`](backlog.json) (36 issues, 92 requisitos cubiertos, 0 ciclos, 0 autoaprobaciones):

| Integrante | Rol | Módulos desarrollados | Módulos revisados | Issues asignados | Puntos | % del total |
|---|---|---|---:|---:|---:|---:|
| **Johann** (`Vladimirjon`) | A | M1, M3, M5, M7 (4) | M2, M4, M6, M8 (4) | 23 | 75 | **60.98 %** |
| **Jorge Torres** (`Almejandro04`) | B | M2, M4, M6, M8 (4) | M1, M3, M5, M7 (4) | 13 | 48 | **39.02 %** |
| **Total** | — | 8 | 8 | 36 | 123 | 100.00 % |

**Justificación del balance (60–65 % objetivo para Johann):**
- Se respeta estrictamente la regla del enunciado (§2): ambos desarrollan 4 módulos y revisan los 4 módulos del compañero, sin autoaprobaciones.
- El reparto de 60.98 % / 39.02 % se alcanza exclusivamente mediante tareas transversales asignadas a Johann (infraestructura y CI, guías base, exploración inicial y contratos, muestreo y reglas de comparación, integración extremo a extremo, notebook, informe y cierre), mientras Jorge conserva sus 4 módulos (incluido M4 con sus dos experimentos), la política de solicitudes, sus mitades del gold standard y qrels (más reconciliación de qrels), y el diseño de las 10 variantes HTML de robustez.

## Issues en GitHub (creados el 2026-12-17)

Project: https://github.com/users/Vladimirjon/projects/5 (privado; Jorge con permiso de escritura).

| Issue | Clave | Milestone |
|---|---|---|
| #1 | `setup-repo-env` | it0 |
| #2 | `docs-repo-guides` | it0 |
| #3 | `site-exploration-arch` | it0 |
| #4 | `crawl-policy-robots` | it0 |
| #5 | `data-contracts-dict` | it0 |
| #6 | `m1-crawler-impl` | it1 |
| #7 | `m1-crawler-review` | it1 |
| #8 | `m2-downloader-impl` | it1 |
| #9 | `m2-downloader-review` | it1 |
| #10 | `sample-50-selection` | it2 |
| #11 | `gold-annotate-a` | it2 |
| #12 | `gold-annotate-b` | it2 |
| #13 | `gold-verify-freeze` | it2 |
| #14 | `eval-comparison-rules` | it2 |
| #15 | `m3-classical-impl` | it2 |
| #16 | `m3-classical-review` | it2 |
| #17 | `m4-llm-impl` | it2 |
| #18 | `m4-llm-review` | it2 |
| #19 | `robustness-variants` | it3 |
| #20 | `m5-validation-impl` | it3 |
| #21 | `m5-validation-review` | it3 |
| #22 | `m6-corpus-impl` | it3 |
| #23 | `m6-corpus-review` | it3 |
| #24 | `ir-queries-design` | it4 |
| #25 | `qrels-judge-a` | it4 |
| #26 | `qrels-judge-b` | it4 |
| #27 | `qrels-reconcile-freeze` | it4 |
| #28 | `m7-retrieval-impl` | it4 |
| #29 | `m7-retrieval-review` | it4 |
| #30 | `m8-evaluation-impl` | it4 |
| #31 | `m8-evaluation-review` | it4 |
| #32 | `integration-e2e-test` | it4 |
| #33 | `review-log-maintenance` | delivery |
| #34 | `notebook-experiments` | delivery |
| #35 | `report-conclusions` | delivery |
| #36 | `final-delivery-release` | delivery |
