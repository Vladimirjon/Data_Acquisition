# AGENTS.md — Guía operativa para colaboradores y agentes

## Resumen del proyecto

Repositorio del proyecto **Books to Scrape (Recuperación de Información, EPN)** en pareja:
- **Integrante A:** Johann (`Vladimirjon`) — desarrolla M1, M3, M5, M7; revisa M2, M4, M6, M8.
- **Integrante B:** Jorge Torres (`Almejandro04`) — desarrolla M2, M4, M6, M8; revisa M1, M3, M5, M7.

Fuente de verdad del alcance: [`docs/enunciado.md`](docs/enunciado.md) (no editar).  
Requisitos trazables: [`REQUISITOS.md`](REQUISITOS.md).  
Backlog y dependencias: [`docs/planning/backlog.json`](docs/planning/backlog.json) y [`docs/planning/backlog.md`](docs/planning/backlog.md).

## Comandos principales (verificados)

```bash
uv sync --frozen                       # Instala núcleo + dev (sin dense/llm/notebook)
uv lock --check                        # Verifica coherencia entre pyproject.toml y uv.lock
uv run --frozen ruff check .           # Linter
uv run --frozen ruff format --check .  # Formato
uv run --frozen pytest -q              # Pruebas offline (sin red ni LLM real)
```

Grupos opcionales cuando se necesiten localmente:
```bash
uv sync --frozen --group llm           # Cliente Ollama (M4)
uv sync --frozen --group dense         # sentence-transformers + torch (M7 Dense Retrieval)
uv sync --frozen --group notebook      # Jupyter y matplotlib (M5, entrega)
```

Regenerar `requirements.txt` tras actualizar `uv.lock`:
```bash
uv export --frozen --no-hashes -o requirements.txt
```

## Convenciones de código y datos

- **Idioma:** código, identificadores, nombres de archivos y commits (Conventional Commits) en inglés; documentación, issues y PRs en español.
- **Estilo:** funciones cortas con una sola tarea, el cambio mínimo que cumple el requisito, sin abstracciones ni dependencias ajenas a la tarea; validado con `ruff` (Python 3.12, longitud de línea 100).
- **Versiones:** toda dependencia en `pyproject.toml` va fijada con `==`; conservar `uv.lock` y `requirements.txt` sincronizados.
- **Archivos CSV y JSONL:** codificación UTF-8 con fin de línea `\n` (en Python pasar siempre `encoding="utf-8", newline=""` con `csv` o `lineterminator="\n"` en `pandas`).
- **`doc_id` estable:** derivado determinísticamente de la URL normalizada en M1 e idéntico en M2–M8.
- **Nulos vs. cero:** en CSV los valores ausentes se guardan como cadena vacía (`""`), nunca como `0` ni marcadores artificiales; `book_id` (UPC) siempre se trata como cadena.
- **HTML crudos (`data/raw/**`):** bytes originales preservados sin conversión EOL (`.gitattributes`: `-text -diff`).
- **Pruebas 100 % offline:** ninguna prueba en `tests/` hace solicitudes HTTP reales a Internet ni invoca modelos/APIs LLM reales; usar `responses` y fixtures en `tests/fixtures/`.
- **Sin atribución de IA:** nunca añadir pies de coautoría ni menciones de generación automática por IA en commits, PRs, issues ni documentación. Excepción: `docs/review_log.md` registra el uso de IA porque el enunciado lo exige (§4), y la documentación puede indicar qué comprobó una herramienta y qué una persona.
- **Sin secretos ni rutas personales:** jamás subir `.env`, credenciales ni rutas absolutas de equipos locales.

## Contratos de interfaz entre módulos

Ver esquemas detallados en [`docs/data_dictionary.md`](docs/data_dictionary.md):

| Etapa | Artefacto | Columnas / claves principales |
|---|---|---|
| M1 → M2 | `data/processed/urls.csv` | `doc_id`, `source_url`, `catalogue_url`, `discovered_at` |
| M2 → M3/M4/M6 | `data/raw/books/<doc_id>.html` + `data/processed/crawl_log.csv` | `doc_id`, `source_url`, `final_url`, `status`, `http_status`, `fetched_at`, `elapsed_ms`, `bytes`, `html_path`, `sha256`, `error` |
| M3 → M5/M6 | `data/processed/books_classical.csv` | `doc_id`, `book_id`, `title`, `category`, `description`, `price`, `currency`, `rating`, `available_stock`, `number_of_reviews`, `image_url`, `source_url`, `scraped_at` |
| M4 → M5/M6 | `data/processed/books_llm.csv`, `llm_evidence.jsonl`, `books_enriched.jsonl` | Mismas 13 columnas en CSV + evidencias/validación/inferencias en JSONL |
| Gold → M5 | `data/gold_standard/sample_50.csv`, `gold_extraction.csv` | `doc_id` + 10 atributos literales anotados a mano |
| M6 → M7 | `data/processed/corpus_{a,b}.jsonl` y `corpus_{a,b,c}50.jsonl` (o CSV) | `doc_id`, `text` (metadatos aparte; mismo conjunto de `doc_id`) |
| M7 → M8 | `data/processed/rankings_*.csv` | `query_id`, `doc_id`, `rank`, `score`, `corpus`, `model` |
| Qrels → M8 | `data/gold_standard/queries.csv`, `qrels_50.csv` | `query_id`, `doc_id`, `relevance` (`0`, `1`, `2`) |

## Flujo de trabajo obligatorio

1. Escribir la especificación en `docs/specifications/Mx_<nombre>.md` (usando `_TEMPLATE.md`) antes de codificar.
2. Trabajar en rama `tipo/NN-descripcion` desde `main` actualizado (`NN` = número de issue).
3. No autoaprobar PRs: el revisor verifica criterios, aporta pruebas independientes y actualiza `docs/review_log.md`.

## Skills de apoyo del equipo

Las skills se instalan por usuario (fuera del repositorio) y sus versiones fijadas se gestionan en `~/.agents/skills-lock.md`. No copiar archivos de skills dentro de este repositorio.

- `ponytail`: cambios mínimos, sin sobreingeniería ni dependencias innecesarias.
- `verification-before-completion`: exigir evidencia fresca de comandos antes de declarar una tarea lista.
- `revisar-sin-sesgo`: protocolo de revisión independiente basada en evidencia.
- `revision-cruzada`: revisión por un agente distinto al que implementó.
- `delegar`: orquestación de encargos acotados en worktrees aislados.
