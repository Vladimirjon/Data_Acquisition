# Books to Scrape — Adquisición, Extracción y Recuperación de Información

Proyecto académico de Recuperación de Información (EPN) sobre [Books to Scrape](https://books.toscrape.com/).  
**Integrantes:** Johann (`Vladimirjon`, Integrante A) y Jorge Torres (`Almejandro04`, Integrante B).

## Objetivo

Construir de forma reproducible una colección de hasta 1 000 libros a partir de sus páginas HTML locales, comparar un extractor determinista basado en selectores (M3) frente a un extractor y enriquecedor basado en LLM (M4) con evaluación de robustez (M5), y medir el impacto de tres representaciones del corpus (A, B y C) sobre el ranking de BM25 y Dense Retrieval (M6–M8).

## Mapa de módulos y responsabilidades

| Iteración | Módulo | Archivo | Desarrollador | Revisor | Salida principal |
|---|---|---|---|---|---|
| 1 | M1. Crawler | `src/books_scraping_ri/crawler.py` | A (`Vladimirjon`) | B (`Almejandro04`) | `data/processed/urls.csv` y HTML de catálogo |
| 1 | M2. Downloader | `src/books_scraping_ri/downloader.py` | B (`Almejandro04`) | A (`Vladimirjon`) | `data/raw/books/*.html` y `data/processed/crawl_log.csv` |
| 2 | M3. Extractor clásico | `src/books_scraping_ri/classical_scraper.py` | A (`Vladimirjon`) | B (`Almejandro04`) | `data/processed/books_classical.csv` |
| 2 | M4. Extractor LLM | `src/books_scraping_ri/llm_scraper.py` | B (`Almejandro04`) | A (`Vladimirjon`) | `books_llm.csv`, `llm_evidence.jsonl`, `books_enriched.jsonl` |
| 3 | M5. Validación y robustez | `src/books_scraping_ri/validation.py` | A (`Vladimirjon`) | B (`Almejandro04`) | Métricas de extracción y $\Delta Accuracy$ |
| 3 | M6. Construcción del corpus | `src/books_scraping_ri/corpus.py` | B (`Almejandro04`) | A (`Vladimirjon`) | Corpus A, B (completo) y A50, B50, C50 |
| 4 | M7. Motor de búsqueda | `src/books_scraping_ri/retrieval.py` | A (`Vladimirjon`) | B (`Almejandro04`) | Rankings reproducibles top-10 |
| 4 | M8. Evaluación RI | `src/books_scraping_ri/evaluation.py` | B (`Almejandro04`) | A (`Vladimirjon`) | Precision@5 y NDCG@10 por consulta y macro |

## Instalación con `uv` (Windows y Linux)

El proyecto fija Python `3.12` (`.python-version`) y bloquea todas las dependencias exactas (`==`) en [`pyproject.toml`](pyproject.toml), [`uv.lock`](uv.lock) y [`requirements.txt`](requirements.txt).

1. Instalar [`uv`](https://docs.astral.sh/uv/getting-started/installation/) si aún no está disponible.
2. Sincronizar el entorno base (núcleo + herramientas de desarrollo `dev`, sin descargar PyTorch ni dependencias de LLM):

```bash
uv sync --frozen
```

3. Instalar grupos opcionales únicamente cuando trabajes en el módulo correspondiente. Cada `uv sync` conserva el núcleo y `dev`, pero quita los grupos opcionales que no se indiquen; para tener varios a la vez, repetir la opción en un mismo comando (por ejemplo, `uv sync --frozen --group llm --group notebook`):

```bash
# Para M4 (cliente de Ollama)
uv sync --frozen --group llm

# Para M7 Dense Retrieval (sentence-transformers / PyTorch; pesado, no se instala por defecto)
uv sync --frozen --group dense

# Para gráficos y notebooks/experiments.ipynb
uv sync --frozen --group notebook
```

### Regenerar `requirements.txt`

Cada vez que cambie `pyproject.toml` y se actualice `uv.lock`:

```bash
uv lock
uv export --frozen --no-hashes -o requirements.txt
```

## Configuración

No hace falta crear un `.env`: ningún módulo lo lee. [`.env.example`](.env.example) reúne los valores de referencia.

- **M1 y M2:** la política de solicitudes está fijada en `fetcher.py`.
- **M4:** usa **Ollama local** en `http://127.0.0.1:11434`, sin costo de API ni claves de pago; el costo es cómputo local. El modelo por defecto es `qwen3:4b-instruct` y se cambia con `--model`.

**Nunca** subir `.env` ni API keys al repositorio.

## Verificación del entorno y pruebas

Comandos verificados en un clon limpio (Windows 11) y en la CI (Ubuntu y Windows); las pruebas no usan Internet ni un LLM real:

```bash
uv lock --check
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen pytest -q
```

## Ejecución por fase y reproducción de experimentos

> M1 a M8, las consultas y los qrels están integrados en `main`. Los comandos de cada módulo están debajo de la tabla; los de M8 y el notebook están en sus secciones.

| Fase | Estado | Artefactos clave |
|---|---|---|
| Iteración 0 — Exploración y contratos | Exploración (#3), política de solicitudes (#4) y contratos (#5) integrados | `docs/architecture.md`, `docs/data_dictionary.md`, `tests/fixtures/` |
| Iteración 1 — Adquisición (M1–M2) | M1 (#6) y M2 (#8) integrados | `data/processed/urls.csv`, `data/raw/books/`, `data/processed/crawl_log.csv` |
| Iteración 2 — Gold standard y extractores (M3–M4) | M3 (#15) y M4 (#17) integrados; gold standard y 10 variantes (#20) integrados | `data/gold_standard/gold_extraction.csv`, `books_classical.csv`, `books_llm.csv`, `books_enriched.jsonl` |
| Iteración 3 — Validación y corpus (M5–M6) | M5 (#20), con [resultados](docs/m5_results.md), y M6 (#22) integrados | `m5_metrics.json`, `m5_comparisons.csv`, `m5_accuracy_latency.png`, Corpus A/B/C |
| Iteración 4 — Búsqueda y evaluación RI (M7–M8) | Consultas y qrels (#30), M7 (#28) con sus 8 rankings y M8 (#30) integrados | `queries.csv`, `qrels_50.csv`, rankings top-10, `evaluation_macro.csv` y `evaluation_by_query.csv` |
| Entrega — Notebook e informe | Notebook, prueba de integración y cierre del registro (#34, PR #70) | `notebooks/experiments.ipynb`, `tests/test_integration_pipeline.py`, `docs/review_log.md` |

Comando de M1: `uv run --frozen python -m books_scraping_ri.crawler [--resume-reason TEXTO]`.

Comando de M4, con Ollama local. Reemplaza los resultados congelados, así que solo se repite para reproducirlos en otra copia:

```bash
uv run --frozen --group llm python -m books_scraping_ri.llm_scraper --max-retries 1 --hardware "EQUIPO"
```

Comandos de M5. `evaluate` y `plot` no necesitan Ollama y, con los mismos datos, generan los mismos archivos. `robustness` sí lo necesita y continúa una corrida interrumpida:

```bash
uv run --frozen --group llm python -m books_scraping_ri.validation robustness --hardware "EQUIPO"
uv run --frozen python -m books_scraping_ri.validation evaluate
uv run --frozen --group notebook python -m books_scraping_ri.validation plot
```

## M2: descarga y muestra

Pruebas sin red sobre datos sintéticos:

```bash
uv run --frozen pytest -q tests/test_downloader.py tests/test_m2_sample.py tests/test_m2_pipeline.py
```

Solamente cuando el equipo haya coordinado un único ejecutor y verificado las
condiciones de CP-1, ejecutar desde la raíz:

```bash
uv run --frozen python -m books_scraping_ri.downloader --execute
```

El resumen y la decisión de reanudación se guardan en
`data/processed/m2_run_state.json`. Si hubo una parada por política, no
reanudar automáticamente: revisar la causa antes de usar
`--resume-reason reviewed_policy`. Sin un motivo de reanudación explícito,
una corrida incompleta no se reinicia.

Una vez validada la captura y acordada la semilla, sustituir `SEMILLA_ACORDADA`
por el entero correspondiente y generar la muestra **sin red**:

```bash
uv run --frozen python -m books_scraping_ri.downloader --freeze-sample SEMILLA_ACORDADA
```

El comando devuelve la huella del universo, la versión de Python, la versión
de la regla y la semilla para documentar la reproducción de `sample_50.csv`.

## M3: extracción clásica

Lee solo las capturas locales de M2, sin red, y genera `books_classical.csv` y
`classical_report.json` en `data/processed/`:

```bash
uv run --frozen python -m books_scraping_ri.classical_scraper
```

Con `--exclude-sample` imprime el reporte de las fichas fuera de `sample_50.csv`
y no escribe archivos.

## M6: corpus comparables

Con M2, M3 y M4 integrados, ejecutar desde la raíz:

```bash
uv run --frozen python -m books_scraping_ri.corpus --project-root .
```

El comando lee solamente las capturas y artefactos locales congelados. No necesita
Ollama ni solicita red. Produce en `data/processed/` los corpus A/B completos,
A50/B50/C50, `corpus_metadata.csv` y `corpus_report.json`. El reporte permite comprobar
identidad de los conjuntos, cobertura, nulos, textos vacíos/duplicados, longitudes y
huellas SHA-256. No se escriben rankings de M7 ni se altera M3/M4 ni el Gold Standard.

Resultado reproducido con los datos disponibles: 1000 capturas vigentes, 1000 documentos
en A y B y 50 en A50/B50/C50. No hay IDs duplicados, textos nulos, vacíos ni textos
duplicados. C50 añade inferencias validadas de M4 a 46 fichas; las otras cuatro copian
B50 (dos `invalid` y dos sin atributos retenidos). Se conserva el conjunto completo
sin imputar faltantes. A mantiene ruido visible de navegación; se quitan metadatos
estructurados prohibidos mediante los selectores conocidos de Books to Scrape, no
mediante eliminación indiscriminada de números de la prosa. Como límite, en tres
fichas (`book_287dd231069b`, `book_33d9df7e7295` y `book_cbd387a7772a`) se conserva
una URL que forma parte del texto literal de su descripción en A y B, no una URL
de metadatos añadida al texto. Las tres están fuera de la muestra A50/B50/C50.
Para el contrato y estadísticos exactos, consultar
[diccionario §6](docs/data_dictionary.md#6-representaciones-del-corpus-m6)
y [especificación M6](docs/specifications/M6_corpus.md).

Dos ejecuciones consecutivas deben conservar las huellas de los siete archivos.
Pruebas propias: `tests/test_corpus_integration.py`; las 17 pruebas independientes de A
se aportaron en el [PR #61](https://github.com/Vladimirjon/Data_Acquisition/pull/61)
(`tests/test_reviewer_m6.py`): 515 pruebas en la suite completa, con Ruff y formato en
verde. A aprobó el [PR #60](https://github.com/Vladimirjon/Data_Acquisition/pull/60), ya integrado en `main`.


## M7: rankings BM25 y Dense

Lee los corpus de M6 y `data/gold_standard/queries.csv`, y escribe los diez primeros
resultados de cada consulta en `data/processed/rankings_<model>_<corpus>.csv`:

```bash
uv run --frozen python -m books_scraping_ri.retrieval --model bm25
uv run --frozen --group dense python -m books_scraping_ri.retrieval --model dense
```

`bm25` cubre A50, B50, C50 y los catálogos A y B completos; `dense`, A50, B50 y C50.
La primera corrida de `dense` descarga de Hugging Face un modelo público y gratuito de
unos 91 MB; después usa la copia local y corre en CPU.

Los 8 rankings del repositorio se generaron con `queries.csv` y `qrels_50.csv` ya congelados en
`main`. No se cambian parámetros, modelo ni tokenización a partir de ellos.
Una consulta puede tener menos de diez resultados o ninguno: ver la
[especificación M7](docs/specifications/M7_retrieval.md), §3.

## M8: evaluación de recuperación de información

Especificación: [M8](docs/specifications/M8_evaluation.md). Ejecutar las pruebas
con datos sintéticos sin red ni modelos:

```bash
uv run --offline --frozen pytest -q tests/test_evaluation.py
```

Solo con consultas y qrels reconciliados/congelados en `main` (PR 1 de #30) y
los ocho rankings de M7 integrados (#28), ejecutar desde la raíz:

```bash
uv run --frozen python -m books_scraping_ri.evaluation --project-root .
```

Genera `data/processed/evaluation_by_query.csv`, `evaluation_macro.csv` y
`evaluation_report.json`: Precision@5, NDCG@10 y cobertura juzgada por consulta
y macro en ocho sistemas, con hashes reproducibles. Precision divide siempre
entre 5; NDCG utiliza el ideal de los 50 juicios. No se omiten consultas sin
resultados ni con IDCG cero. En el catálogo completo, los documentos sin
juicio dan ganancia cero exclusivamente al cálculo y se reporta cobertura
(juzgados/recuperados, 0 sin resultados). P@5 es conservadora; NDCG está
normalizada respecto al gold de 50, no al ideal desconocido de todo el catálogo,
y no se interpreta como límite inferior garantizado. Consulte
[diccionario §7](docs/data_dictionary.md#7-consultas-qrels-y-rankings-m7-y-m8).

El 29-dic-2026 se evaluaron los ocho rankings de M7 integrados en `main`
(PR #64), con los qrels congelados (#63). Dos corridas produjeron los mismos
bytes; un cálculo independiente confirmó las 40 filas en total (5 consultas × 8 sistemas) y las
8 macros. Los resultados están en los CSV y el reporte citados arriba.
La suite integrada pasó 910 pruebas offline, incluidas las 51 pruebas
independientes del PR #68; Ruff y formato (65 archivos) en verde.

En la muestra de 50, Dense A50 obtuvo la mayor P@5 (0,600000) y NDCG@10
(0,632201). C50 obtiene mejor NDCG@10 que B50 en BM25 y en Dense, con la misma P@5;
es un dato descriptivo de cinco consultas, sin ablación que explique la causa. Q4 cuenta con tres relevantes: su P@5 máxima es 0,6.
En los catálogos completos solo se juzgaron 0/50 resultados de A y 1/50 de B;
no se puede concluir que su calidad global sea inferior a la de la muestra.
Las pruebas independientes de A están integradas; A aprobó el PR #69, ya
integrado en `main`.

## Notebook de resultados

`notebooks/experiments.ipynb` reúne las tablas, los gráficos, el análisis de errores y las cinco
conclusiones. Copia `data/` a una carpeta temporal, ejecuta ahí los módulos y comprueba que los
archivos generados son iguales a los entregados. No usa Internet ni un LLM:

```bash
uv sync --frozen --group notebook
uv run --frozen --group notebook jupyter nbconvert --to notebook --execute --inplace notebooks/experiments.ipynb
```

Los rankings Dense solo se recalculan si también está instalado el grupo `dense` y su modelo ya se
descargó; si no, el notebook usa los congelados y lo indica.

## Política de solicitudes

- Únicamente se accede a `books.toscrape.com` durante M1 y M2; todo el procesamiento posterior usa los HTML locales en `data/raw/books/`.
- Solicitudes estrictamente secuenciales, pausa mínima ≥ 1 s entre peticiones al mismo host, timeout explícito y reintentos acotados con espera creciente.
- Respetar `robots.txt` y cabeceras `Retry-After`; detener o reducir el ritmo ante señales de limitación; nunca eludir bloqueos.
- No descargar imágenes (solo almacenar URLs absolutas).
- Reutilizar una captura común compartida en `data/raw/` para evitar carga duplicada sobre el sitio.

## Estructura del repositorio

```text
.
├── AGENTS.md
├── CLAUDE.md
├── CONTRIBUTING.md
├── README.md
├── REQUISITOS.md
├── SECURITY.md
├── STATE.md
├── pyproject.toml
├── requirements.txt
├── uv.lock
├── .env.example
├── .gitattributes
├── .gitignore
├── .python-version
├── .github/
│   ├── CODEOWNERS
│   ├── ISSUE_TEMPLATE/
│   ├── dependabot.yml
│   ├── pull_request_template.md
│   └── workflows/ci.yml
├── data/
│   ├── gold_standard/
│   ├── processed/
│   └── raw/
│       ├── books/
│       └── catalogue/
├── docs/
│   ├── architecture.md
│   ├── data_dictionary.md
│   ├── enunciado.md
│   ├── m5_results.md
│   ├── planning/
│   │   ├── backlog.json
│   │   ├── backlog.md
│   │   └── github_setup.md
│   ├── review_log.md
│   └── specifications/
│       ├── _TEMPLATE.md
│       └── M1_crawler.md … M8_evaluation.md
├── notebooks/
│   └── experiments.ipynb
├── src/
│   └── books_scraping_ri/
│       ├── __init__.py
│       ├── crawler.py
│       ├── fetcher.py
│       ├── downloader.py
│       ├── sample.py
│       ├── classical_scraper.py
│       ├── llm_scraper.py
│       ├── m4_review.py
│       ├── validation.py
│       ├── corpus.py
│       ├── retrieval.py
│       └── evaluation.py
└── tests/
    ├── fixtures/
    └── test_*.py
```

## Documentación

- Enunciado oficial (solo lectura): [`docs/enunciado.md`](docs/enunciado.md)
- Requisitos verificables (`R1`–`R92`): [`REQUISITOS.md`](REQUISITOS.md)
- Arquitectura y diagrama de flujo: [`docs/architecture.md`](docs/architecture.md)
- Diccionario de datos y contratos: [`docs/data_dictionary.md`](docs/data_dictionary.md)
- Backlog planificado: [`docs/planning/backlog.md`](docs/planning/backlog.md) y [`docs/planning/backlog.json`](docs/planning/backlog.json)
- Configuración aplicada en GitHub: [`docs/planning/github_setup.md`](docs/planning/github_setup.md)
- Resultados de M5: [`docs/m5_results.md`](docs/m5_results.md)
- Registro de revisiones y uso de IA: [`docs/review_log.md`](docs/review_log.md)
- Plantilla de especificaciones SDD: [`docs/specifications/_TEMPLATE.md`](docs/specifications/_TEMPLATE.md)
- Guía de contribución y GitHub Flow: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Política de seguridad: [`SECURITY.md`](SECURITY.md)
- Guía para colaboradores y agentes: [`AGENTS.md`](AGENTS.md)
- Estado actual: [`STATE.md`](STATE.md)
