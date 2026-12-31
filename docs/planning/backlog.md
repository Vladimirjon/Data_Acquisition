# Backlog del proyecto — Books to Scrape (RI)

Fuente estructurada: [`docs/planning/backlog.json`](backlog.json).  
Project: https://github.com/users/Vladimirjon/projects/5 (privado; Jorge con permiso de escritura).  
Integrantes: **Johann** (Integrante A, GitHub `Vladimirjon`) y **Jorge Torres** ("Alejandro", Integrante B, GitHub `Almejandro04`).  
Fechas de milestones (`due`, plan original): it0 18-dic, it1 19-dic, it2 21-dic, it3 22-dic, it4 23-dic y entrega interna 24-dic-2026 (fuente: `backlog.json`).

---

## Reestructuración del 2026-12-20

Para llegar a la meta interna, A y B acordaron condensar los 29 issues abiertos (#8 a #36) en **8 issues**: uno por módulo de M2 a M8 y uno de entrega, como exige `docs/enunciado.md` §16 (ocho issues de módulo y al menos ocho PRs de implementación). Ninguna tarea se elimina:

- Las revisiones y pruebas independientes van dentro del PR de cada módulo, mediante un PR del revisor hacia la rama del módulo que **solo fusiona el dueño de la rama**.
- El gold standard y las variantes se congelan en un PR previo de #20; las consultas y los qrels, en un PR previo de #30, antes de los rankings de M7.
- Cada rama sube su especificación en el commit 1, enlazada en su issue antes del código.

Los 21 issues absorbidos se cerraron en GitHub con un comentario que enlaza su destino. Sus claves siguen siendo válidas en `REQUISITOS.md` mediante la tabla de tareas absorbidas.

## Hecho (#1 a #7)

| Issue | Clave | Título | Responsable | Revisor |
|---|---|---|---|---|
| #1 | `setup-repo-env` | Configuración del repositorio, entorno uv, CI y seguridad | `Vladimirjon` | `Almejandro04` |
| #2 | `docs-repo-guides` | Documentación base del repositorio (README, CONTRIBUTING, AGENTS, STATE) | `Vladimirjon` | `Almejandro04` |
| #3 | `site-exploration-arch` | Exploración inicial de Books to Scrape y completar docs/architecture.md | `Vladimirjon` | `Almejandro04` |
| #4 | `crawl-policy-robots` | Revisión de robots.txt y acuerdo de política de solicitudes | `Almejandro04` | `Vladimirjon` |
| #5 | `data-contracts-dict` | Contratos de interfaz, selectores descubiertos y fixtures en docs/data_dictionary.md | `Vladimirjon` | `Almejandro04` |
| #6 | `m1-crawler-impl` | M1: especificación e implementación del crawler (urls.csv) | `Vladimirjon` | `Almejandro04` |
| #7 | `m1-crawler-review` | M1: revisión y pruebas independientes del crawler | `Almejandro04` | — |

## Backlog activo (8 issues)

Estado al 2026-12-30: #8 a #30 cerrados con su PR integrado. #34 se cierra al integrar el PR #70.

| Issue | Clave | Título | Responsable | Revisor | Depende de | Absorbe |
|---|---|---|---|---|---|---|
| #8 | `m2-downloader-impl` | M2: downloader de las 1000 fichas (crawl_log.csv) y muestra fija sample_50.csv | `Almejandro04` | `Vladimirjon` | #6 | #9, #10 |
| #15 | `m3-classical-impl` | M3: especificación e implementación del extractor clásico (books_classical.csv) | `Vladimirjon` | `Almejandro04` | #8 | #16 |
| #17 | `m4-llm-impl` | M4: especificación e implementación del extractor literal y enriquecedor LLM (50 fichas) | `Almejandro04` | `Vladimirjon` | #8 | #18 |
| #20 | `m5-validation-impl` | Gold standard, variantes de robustez y M5: evaluación de calidad y robustez | `Vladimirjon` | `Almejandro04` | #8, #15, #17 | #11, #12, #13, #14, #19, #21 |
| #22 | `m6-corpus-impl` | M6: especificación e implementación de los corpus A, B y A50/B50/C50 | `Almejandro04` | `Vladimirjon` | #8, #15, #17 | #23 |
| #28 | `m7-retrieval-impl` | M7: especificación e implementación del motor de búsqueda (BM25 y Dense Retrieval) | `Vladimirjon` | `Almejandro04` | #22 | #29 |
| #30 | `m8-evaluation-impl` | Consultas, qrels graduados y M8: evaluación RI (Precision@5 y NDCG@10) | `Almejandro04` | `Vladimirjon` | #20, #28 | #24, #25, #26, #27, #31 |
| #34 | `notebook-experiments` | Integración E2E, notebook, conclusiones y entrega final | `Vladimirjon` | `Almejandro04` | #20, #22, #28, #30 | #32, #33, #35, #36 |

El alcance, el «Terminado cuando» y la forma de revisión de cada issue están en GitHub y en el campo `body` de [`backlog.json`](backlog.json).

## Tareas absorbidas

| Issue cerrado | Clave | Título original | Pasa a |
|---|---|---|---|
| #9 | `m2-downloader-review` | M2: revisión, pruebas independientes y verificación de cobertura del downloader | #8 |
| #10 | `sample-50-selection` | Selección reproducible de sample_50.csv con semilla fija | #8 |
| #11 | `gold-annotate-a` | Anotación manual del gold standard: 25 fichas (Integrante A) | #20 |
| #12 | `gold-annotate-b` | Anotación manual del gold standard: 25 fichas (Integrante B) | #20 |
| #13 | `gold-verify-freeze` | Verificación cruzada, resolución de desacuerdos y congelado de gold_extraction.csv | #20 |
| #14 | `eval-comparison-rules` | Definir reglas de normalización y comparación para la evaluación de extracción | #20 |
| #16 | `m3-classical-review` | M3: revisión y pruebas independientes del extractor clásico | #15 |
| #18 | `m4-llm-review` | M4: revisión y pruebas independientes del extractor LLM | #17 |
| #19 | `robustness-variants` | Diseño y generación de 10 variantes HTML para el experimento de robustez | #20 |
| #21 | `m5-validation-review` | M5: revisión y pruebas independientes de validación y robustez | #20 |
| #23 | `m6-corpus-review` | M6: revisión y pruebas independientes de construcción del corpus | #22 |
| #24 | `ir-queries-design` | Definición de necesidades de información y consultas en inglés (queries.csv) | #30 |
| #25 | `qrels-judge-a` | Juicios de relevancia graduada (50 libros × consultas) — Integrante A | #30 |
| #26 | `qrels-judge-b` | Juicios de relevancia graduada (50 libros × consultas) — Integrante B | #30 |
| #27 | `qrels-reconcile-freeze` | Reconciliación de desacuerdos y congelado de qrels_50.csv | #30 |
| #29 | `m7-retrieval-review` | M7: revisión y pruebas independientes del motor de búsqueda | #28 |
| #31 | `m8-evaluation-review` | M8: revisión y pruebas independientes de evaluación RI | #30 |
| #32 | `integration-e2e-test` | Prueba de integración local extremo a extremo (manifiesto → ranking y métricas) | #34 |
| #33 | `review-log-maintenance` | Consolidación y auditoría de docs/review_log.md (PRs, pruebas y uso de IA) | #34 |
| #35 | `report-conclusions` | Redacción del informe de análisis de errores y conclusiones requeridas | #34 |
| #36 | `final-delivery-release` | Empaquetado de entrega final (verificación de main, etiqueta/hash y copia de datos) | #34 |

---

## Reparto de carga y módulos

Cifras calculadas sobre las 36 tareas del plan original (92 requisitos cubiertos, 0 ciclos, 0 autoaprobaciones). La reestructuración agrupa tareas sin cambiar quién hace cada una, así que el reparto se mantiene:

| Integrante | Rol | Módulos desarrollados | Módulos revisados | Issues asignados | Puntos | % del total |
|---|---|---|---:|---:|---:|---:|
| **Johann** (`Vladimirjon`) | A | M1, M3, M5, M7 (4) | M2, M4, M6, M8 (4) | 23 | 75 | **60.98 %** |
| **Jorge Torres** (`Almejandro04`) | B | M2, M4, M6, M8 (4) | M1, M3, M5, M7 (4) | 13 | 48 | **39.02 %** |
| **Total** | — | 8 | 8 | 36 | 123 | 100.00 % |

**Justificación del balance (60–65 % objetivo para Johann):**
- Se respeta estrictamente la regla del enunciado (§2): ambos desarrollan 4 módulos y revisan los 4 módulos del compañero, sin autoaprobaciones.
- El reparto de 60.98 % / 39.02 % se alcanza exclusivamente mediante tareas transversales asignadas a Johann (infraestructura y CI, guías base, exploración inicial y contratos, muestreo y reglas de comparación, integración extremo a extremo, notebook, informe y cierre), mientras Jorge conserva sus 4 módulos (incluido M4 con sus dos experimentos), la política de solicitudes, sus mitades del gold standard y qrels (más reconciliación de qrels), y el diseño de las 10 variantes HTML de robustez.
