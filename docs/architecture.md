# Arquitectura del sistema — Books to Scrape (RI)

> Documento vivo de arquitectura y exploración inicial (secciones 2 y 5 de [`docs/enunciado.md`](enunciado.md)).  
> Las secciones de inspección real del sitio están marcadas como `PENDIENTE` hasta que el equipo ejecute la exploración en navegador/HTTP.

## 1. Flujo general de módulos y artefactos (M1 → M8)

```mermaid
flowchart TD
    Web["books.toscrape.com (solo M1 y M2)"] --> M1["M1 Crawler (A)"]
    M1 --> CatHTML["data/raw/catalogue/*.html"]
    M1 --> Urls["data/processed/urls.csv"]

    Urls --> M2["M2 Downloader (B)"]
    Web --> M2
    M2 --> BookHTML["data/raw/books/{doc_id}.html"]
    M2 --> CrawlLog["data/processed/crawl_log.csv"]

    BookHTML --> Sample["Selección reproducible (semilla fija) -> sample_50.csv"]
    Sample --> GoldHum["Anotación humana cruzada (A: 25, B: 25) -> gold_extraction.csv"]
    Sample --> Variants["Variantes HTML locales (10 fichas, B) -> data/gold_standard/robustness/"]

    BookHTML --> M3["M3 Extractor clásico (A)"]
    M3 --> ClassicalCSV["data/processed/books_classical.csv"]

    BookHTML --> M4["M4 Extractor y enriquecedor LLM (B, 50 fichas)"]
    Sample --> M4
    M4 --> LLMCSV["data/processed/books_llm.csv"]
    M4 --> LLMEvid["data/processed/llm_evidence.jsonl"]
    M4 --> Enriched["data/processed/books_enriched.jsonl"]

    ClassicalCSV --> M5["M5 Validación y robustez (A)"]
    LLMCSV --> M5
    LLMEvid --> M5
    GoldHum --> M5
    Variants --> M5
    M5 --> ValOut["Métricas de extracción, Delta Accuracy y análisis de errores"]

    BookHTML --> M6["M6 Construcción del corpus (B)"]
    ClassicalCSV --> M6
    Enriched --> M6
    Sample --> M6
    M6 --> Corpora["Corpus A, B (completo) y A50, B50, C50 (mismos doc_id)"]

    Corpora --> QueriesHum["Diseño de >=5 consultas en inglés (antes de rankings) -> queries.csv"]
    QueriesHum --> QrelsHum["Juicios humanos graduados 0/1/2 (A y B sobre 50 libros) -> qrels_50.csv"]

    Corpora --> M7["M7 Motor de búsqueda: BM25 y Dense Retrieval (A)"]
    QueriesHum --> M7
    M7 --> Rankings["Rankings top-10 (query_id, doc_id, rank, score, corpus, model)"]

    Rankings --> M8["M8 Evaluación RI: Precision@5 y NDCG@10 (B)"]
    QrelsHum --> M8
    M8 --> IROut["Métricas por consulta, media macro y notebook experiments.ipynb"]
```

## 2. Separación de responsabilidades y trabajo en paralelo

- **Adquisición desacoplada de extracción:** únicamente M1 y M2 acceden a `books.toscrape.com`. A partir de M3 todo el pipeline opera sobre copias locales inmutables en `data/raw/books/`.
- **Identificador común (`doc_id`):** generado determinísticamente en M1 a partir de la URL normalizada de cada ficha y propagado sin alteraciones a través de M2–M8.
- **Paralelismo por contratos:** los esquemas acordados en [`docs/data_dictionary.md`](data_dictionary.md) y los fixtures locales en `tests/fixtures/` permiten que A y B avancen en paralelo en iteraciones consecutivas sin esperar corridas completas.
- **Anotación humana libre de fuga de datos:** `sample_50.csv` y `gold_extraction.csv` se construyen y congelan sin consultar la salida de M3 ni M4; `queries.csv` y `qrels_50.csv` se formulan antes de observar rankings de M7.

## 3. Decisiones de diseño

| Decisión | Elección | Motivo |
|---|---|---|
| Gestión de Python y dependencias | `uv` con Python 3.12, pines exactos `==`, `uv.lock` y `requirements.txt` exportado | Reproducibilidad determinista en Windows 11 y Linux; cumple el requisito de `requirements.txt` del enunciado. |
| Dependencias pesadas opcionales | Grupo `dense` (`sentence-transformers`) fuera de `default-groups` | Evita descargar PyTorch en cada corrida de CI o al desarrollar M1–M6. |
| Proveedor LLM por defecto | Ollama local (`LLM_PROVIDER=ollama`) | Sin costo de API ni claves de pago; reproducible registrando modelo, versión, hardware y latencia. |
| Versionado de HTML crudos | `data/raw/books/` versionado con `-text -diff` en `.gitattributes` | Garantiza que los bytes originales y hashes `sha256` de `crawl_log.csv` sean idénticos entre Windows y Linux. |
| Pruebas automatizadas | 100 % offline con `pytest`, `responses` y fixtures locales | CI rápido y determinista, sin cargar el sitio remoto ni depender de un servidor LLM activo. |

## 4. Riesgos técnicos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Conversión CRLF/LF en Windows sobre HTML crudos | Rompe verificación de `sha256` en `crawl_log.csv` | Regla `data/raw/** -text -diff` en `.gitattributes` y escritura binaria (`wb`) en M2. |
| Fuga de evaluación (ajustar selectores o prompts sobre las 50 fichas de test) | Sobreestima exactitud de M3 o M4 | Reservar fichas fuera de `sample_50.csv` para desarrollo y congelar `gold_extraction.csv` antes de M5. |
| Alucinación o *prompt injection* en M4 | Valores inventados o instrucciones alteradas por el HTML | Esquema Pydantic estricto, verificación programática de evidencias literales y separación datos/instrucciones. |
| Sesgo por tamaño de corpus al comparar A, B y C | Confunde volumen documental con calidad de representación | Evaluar A50, B50 y C50 sobre exactamente los mismos 50 `doc_id` y verificar igualdad de conjuntos en M6. |
| Empates no deterministas en M7 | Rankings irreproducibles entre ejecuciones | Regla explícita de desempate determinista (p. ej. `(-score, doc_id)`). |

## 5. Exploración inicial del sitio (`books.toscrape.com`)

> **PENDIENTE (issue `site-exploration-arch`):** completar tras inspeccionar la página principal, varias páginas de catálogo y al menos 5 fichas de categorías distintas con herramientas de desarrollo del navegador.

- **Evidencias de páginas inspeccionadas (portada, catálogo y ≥ 5 fichas):** `PENDIENTE (issue site-exploration-arch)`
- **Mecanismo de paginación y enlaces relativos:** `PENDIENTE (issue site-exploration-arch)`
- **Diferencias entre datos mostrados en el catálogo y en la ficha individual:** `PENDIENTE (issue site-exploration-arch)`
- **Comparación HTML recibido por HTTP vs. DOM renderizado (¿requiere JavaScript?):** `PENDIENTE (issue site-exploration-arch)`
- **Ejemplo de fallo probable por cambio de estructura HTML:** `PENDIENTE (issue site-exploration-arch)`

## 6. Revisión de `robots.txt` y política de solicitudes

> **PENDIENTE (issue `crawl-policy-robots`):** completar con la respuesta real de `robots.txt` y los parámetros acordados por el equipo antes de ejecutar M1 y M2.

- **Resultado de inspección de `robots.txt`:** `PENDIENTE (issue crawl-policy-robots)`
- **Política acordada (pausa inicial ≥ 1 s, secuencial, timeout, reintentos con espera creciente, `Retry-After`, `User-Agent`, captura compartida):** `PENDIENTE (issue crawl-policy-robots)`
