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

## Configuración (`.env`)

La opción por defecto para M4 es **Ollama local** (sin costo de API ni claves de pago; el costo es cómputo local).

- En Linux / macOS:
  ```bash
  cp .env.example .env
  ```
- En Windows (PowerShell):
  ```powershell
  Copy-Item .env.example .env
  ```

Ajustar `OLLAMA_HOST` y `OLLAMA_MODEL` según el equipo local. **Nunca** subir `.env` ni API keys al repositorio.

## Verificación del entorno y pruebas

Comandos verificados en un clon limpio (Windows 11) y en la CI (Ubuntu y Windows); las pruebas no usan Internet ni un LLM real:

```bash
uv lock --check
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen pytest -q
```

## Ejecución por fase y reproducción de experimentos

> Estado actual: fundación y exploración del sitio completadas; ningún módulo implementado todavía. Los comandos de ejecución específicos de cada fase se añadirán en esta tabla conforme se integren los PRs de M1–M8.

| Fase | Estado | Artefactos clave |
|---|---|---|
| Iteración 0 — Exploración y contratos | Exploración hecha (`site-exploration-arch`); `PENDIENTE` (`crawl-policy-robots`, `data-contracts-dict`) | `docs/architecture.md`, `docs/data_dictionary.md`, `tests/fixtures/` |
| Iteración 1 — Adquisición (M1–M2) | M1 (#6) y M2 (#8) integrados | `data/processed/urls.csv`, `data/raw/books/`, `data/processed/crawl_log.csv` |
| Iteración 2 — Gold standard y extractores (M3–M4) | M3 (#15) y M4 (#17) integrados; gold standard y 10 variantes verificados, `PENDIENTE` integrarlos en `main` (#20) | `data/gold_standard/gold_extraction.csv`, `books_classical.csv`, `books_llm.csv`, `books_enriched.jsonl` |
| Iteración 3 — Validación y corpus (M5–M6) | `PENDIENTE` (`robustness-variants`…`m6-corpus-review`) | Variantes HTML, métricas + $\Delta Accuracy$, Corpus A/B/C |
| Iteración 4 — Búsqueda y evaluación RI (M7–M8) | `PENDIENTE` (`ir-queries-design`…`integration-e2e-test`) | `queries.csv`, `qrels_50.csv`, rankings top-10, Precision@5 y NDCG@10 |
| Entrega — Notebook e informe | `PENDIENTE` (`notebook-experiments`…`final-delivery-release`) | `notebooks/experiments.ipynb`, `docs/review_log.md` |

Comando de M1: `uv run --frozen python -m books_scraping_ri.crawler [--resume-reason TEXTO]`.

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
verde. La aprobación formal del PR #60 y su integración en `main` corresponden
al proceso de revisión por A y aún están pendientes.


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
│   ├── planning/
│   │   ├── backlog.json
│   │   ├── backlog.md
│   │   └── github_setup.md
│   ├── review_log.md
│   └── specifications/
│       └── _TEMPLATE.md
├── notebooks/
├── src/
│   └── books_scraping_ri/
│       ├── __init__.py
│       ├── crawler.py
│       ├── downloader.py
│       ├── classical_scraper.py
│       ├── llm_scraper.py
│       ├── validation.py
│       ├── corpus.py
│       ├── retrieval.py
│       └── evaluation.py
└── tests/
    ├── fixtures/
    └── test_smoke.py
```

## Documentación

- Enunciado oficial (solo lectura): [`docs/enunciado.md`](docs/enunciado.md)
- Requisitos verificables (`R1`–`R92`): [`REQUISITOS.md`](REQUISITOS.md)
- Arquitectura y diagrama de flujo: [`docs/architecture.md`](docs/architecture.md)
- Diccionario de datos y contratos: [`docs/data_dictionary.md`](docs/data_dictionary.md)
- Backlog planificado: [`docs/planning/backlog.md`](docs/planning/backlog.md) y [`docs/planning/backlog.json`](docs/planning/backlog.json)
- Configuración aplicada en GitHub: [`docs/planning/github_setup.md`](docs/planning/github_setup.md)
- Registro de revisiones y uso de IA: [`docs/review_log.md`](docs/review_log.md)
- Plantilla de especificaciones SDD: [`docs/specifications/_TEMPLATE.md`](docs/specifications/_TEMPLATE.md)
- Guía de contribución y GitHub Flow: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Política de seguridad: [`SECURITY.md`](SECURITY.md)
- Guía para colaboradores y agentes: [`AGENTS.md`](AGENTS.md)
- Estado actual: [`STATE.md`](STATE.md)
