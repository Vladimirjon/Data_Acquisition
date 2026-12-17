# Diccionario de datos y contratos de interfaz

> Esquemas basados en [`docs/enunciado.md`](enunciado.md). Todos los ejemplos mostrados en esta fundación son **ficticios** y sirven únicamente para ilustrar tipos y formatos.  
> Convenciones globales: archivos CSV en **UTF-8** con separador `,` y fin de línea `\n`; valores ausentes representados como campo vacío (`""`), distinguiendo siempre `0` de desconocido (`null`); fechas/horas en **ISO-8601 UTC** (`YYYY-MM-DDTHH:MM:SSZ`).

---

## 1. Manifiesto de URLs — `data/processed/urls.csv` (M1)

| Campo | Tipo | Nullable | Descripción | Ejemplo ficticio |
|---|---|---|---|---|
| `doc_id` | string | No | Identificador estable e independiente del extractor derivado de `source_url` normalizada (algoritmo exacto a cerrar en `data-contracts-dict`) | `book_9f86d081884c` |
| `source_url` | string (URL) | No | URL absoluta y normalizada de la ficha individual del libro | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| `catalogue_url` | string (URL) | No | URL absoluta de la página de catálogo donde se descubrió la ficha | `https://books.toscrape.com/catalogue/page-1.html` |
| `discovered_at` | string (ISO-8601 UTC) | No | Fecha y hora UTC de descubrimiento | `2026-01-15T14:20:00Z` |

---

## 2. Log de adquisición — `data/processed/crawl_log.csv` (M2)

Conserva tanto descargas exitosas como intentos fallidos.

| Campo | Tipo | Nullable | Descripción | Ejemplo ficticio |
|---|---|---|---|---|
| `doc_id` | string | No | Identificador del manifiesto `urls.csv` | `book_9f86d081884c` |
| `source_url` | string (URL) | No | URL solicitada del manifiesto | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| `final_url` | string (URL) | Sí | URL final tras redirecciones (vacío si falló antes de recibir respuesta) | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| `status` | string (enum) | No | Estado lógico del intento (p. ej. `ok`, `http_error`, `timeout`, `non_html`, `write_error`, `skipped_existing`) | `ok` |
| `http_status` | integer | Sí | Código de estado HTTP recibido | `200` |
| `fetched_at` | string (ISO-8601 UTC) | No | Instante UTC de la solicitud | `2026-01-15T14:21:05Z` |
| `elapsed_ms` | integer (>= 0) | Sí | Tiempo de respuesta en milisegundos | `312` |
| `bytes` | integer (>= 0) | Sí | Tamaño exacto del archivo guardado en bytes | `18432` |
| `html_path` | string (ruta relativa) | Sí | Ruta relativa al archivo HTML guardado en `data/raw/books/` | `data/raw/books/book_9f86d081884c.html` |
| `sha256` | string (64 hex) | Sí | Hash SHA-256 de los bytes exactos almacenados | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `error` | string | Sí | Detalle del error si `status != ok` (vacío cuando no hay error) | `""` |

---

## 3. Extracción de libros — `books_classical.csv` (M3) y `books_llm.csv` (M4)

Ambos extractores cumplen exactamente el mismo contrato de 13 columnas (una fila por ficha válida en M3; una fila por ficha de `sample_50.csv` en M4, incluso si falla la extracción).

| Campo | Tipo | Nullable | Procedencia | Descripción | Ejemplo ficticio |
|---|---|---|---|---|---|
| `doc_id` | string | No | Código (manifiesto) | Identificador estable del manifiesto | `book_9f86d081884c` |
| `book_id` | string | Sí | Extraído | Código UPC mostrado en la ficha; **siempre cadena** | `a897fe39b1053632` |
| `title` | string | Sí | Extraído | Título completo del libro | `Example Book Title` |
| `category` | string | Sí | Extraído | Categoría específica del libro | `Science Fiction` |
| `description` | string | Sí | Extraído | Descripción literal sin HTML residual ni recortes | `An example description of the book.` |
| `price` | decimal (>= 0) | Sí | Extraído | Precio con impuestos sin símbolo monetario | `51.77` |
| `currency` | string (ISO 4217) | Sí | Extraído | Moneda ISO (`GBP` si se observa libra esterlina `£`) | `GBP` |
| `rating` | integer (1..5) | Sí | Extraído | Valoración en estrellas de 1 a 5 | `4` |
| `available_stock` | integer (>= 0) | Sí | Extraído | Unidades disponibles cuando consten (`0` ≠ ausente) | `22` |
| `number_of_reviews` | integer (>= 0) | Sí | Extraído | Número de reseñas (`0` ≠ ausente) | `0` |
| `image_url` | string (URL) | Sí | Extraído | URL absoluta de la portada (sin descargar el binario) | `https://books.toscrape.com/media/cache/example.jpg` |
| `source_url` | string (URL) | No | Código (manifiesto) | URL de la ficha tomada del manifiesto | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| `scraped_at` | string (ISO-8601 UTC) | No | Código | Fecha y hora UTC del procesamiento local | `2026-01-16T09:00:00Z` |

---

## 4. Evidencias y enriquecimiento LLM (M4)

### 4.1 `data/processed/llm_evidence.jsonl` (un objeto JSON por línea)

Ejemplo ficticio de registro:

```json
{
  "doc_id": "book_9f86d081884c",
  "model": "llama3.1:8b",
  "prompt_version": "v1",
  "validation_status": "valid",
  "retries": 0,
  "latency_s": 3.42,
  "input_tokens": 1250,
  "output_tokens": 210,
  "evidence": {
    "title": {"value": "Example Book Title", "quote": "<h1>Example Book Title</h1>", "present_in_html": true, "supports_value": true},
    "description": {"value": null, "quote": null, "present_in_html": null, "supports_value": null}
  },
  "errors": []
}
```

### 4.2 `data/processed/books_enriched.jsonl` (un objeto JSON por línea)

No mezcla inferencias con los campos explícitos de `books_llm.csv`; devuelve `null` si no existe evidencia suficiente en título y descripción.

Ejemplo ficticio de registro:

```json
{
  "doc_id": "book_9f86d081884c",
  "primary_topic": "Space exploration",
  "secondary_topics": ["Artificial intelligence", "First contact"],
  "keywords": ["orbital station", "crew", "signal"],
  "target_audience": "Adult science fiction readers",
  "evidence": {
    "primary_topic": "An example description of the book."
  },
  "validation_status": "valid",
  "errors": []
}
```

---

## 5. Gold standard de extracción (sección 9)

### 5.1 `data/gold_standard/sample_50.csv`

| Campo | Tipo | Nullable | Descripción | Ejemplo ficticio |
|---|---|---|---|---|
| `doc_id` | string | No | Identificador estable de una de las 50 fichas seleccionadas con semilla fija | `book_9f86d081884c` |
| `source_url` | string (URL) | No | URL de referencia | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| `annotator` | string | No | Integrante asignado a la anotación inicial (`A` o `B`) | `A` |

### 5.2 `data/gold_standard/gold_extraction.csv`

Contiene `doc_id` más los 10 campos literales anotados manualmente (`book_id`, `title`, `category`, `description`, `price`, `currency`, `rating`, `available_stock`, `number_of_reviews`, `image_url`) con exactamente los mismos tipos y política de nulos que `books_classical.csv`.

---

## 6. Representaciones del corpus (M6)

Archivos de texto indexable (p. ej. `data/processed/corpus_a.jsonl`, `corpus_b.jsonl`, `corpus_a50.jsonl`, `corpus_b50.jsonl`, `corpus_c50.jsonl`):

| Campo | Tipo | Nullable | Descripción | Ejemplo ficticio |
|---|---|---|---|---|
| `doc_id` | string | No | Identificador compartido; mismo conjunto exacto de IDs en A50/B50/C50 y en A/B completos | `book_9f86d081884c` |
| `text` | string | No | Texto indexable (puede ser `""` si faltan todos los campos; sin marcadores artificiales, precios, URLs, IDs ni timestamps) | `Example Book Title Science Fiction An example description...` |

Los metadatos no textuales (`price`, `currency`, `rating`, `available_stock`, `image_url`, `source_url`) se almacenan en archivos separados.

---

## 7. Consultas, qrels y rankings (M7 y M8)

### 7.1 `data/gold_standard/queries.csv`

| Campo | Tipo | Nullable | Descripción | Ejemplo ficticio |
|---|---|---|---|---|
| `query_id` | string | No | Identificador único de consulta (`Q1`, `Q2`…) | `Q1` |
| `query_text` | string | No | Consulta en inglés (sin título exacto ni criterios de precio/rating) | `historical biographies about scientists` |
| `information_need` | string | No | Descripción de la intención de búsqueda y criterios de relevancia | `Books telling real-life stories of scientific discoveries.` |

### 7.2 `data/gold_standard/qrels_50.csv`

| Campo | Tipo | Nullable | Descripción | Ejemplo ficticio |
|---|---|---|---|---|
| `query_id` | string | No | Identificador de consulta | `Q1` |
| `doc_id` | string | No | Identificador del libro en `sample_50.csv` | `book_9f86d081884c` |
| `relevance` | integer (`0`,`1`,`2`) | No | `0` = no relevante, `1` = parcialmente relevante, `2` = muy relevante | `2` |

### 7.3 Rankings — `data/processed/rankings_*.csv` (M7)

| Campo | Tipo | Nullable | Descripción | Ejemplo ficticio |
|---|---|---|---|---|
| `query_id` | string | No | Identificador de consulta | `Q1` |
| `doc_id` | string | No | Identificador del libro recuperado | `book_9f86d081884c` |
| `rank` | integer (`1..10`) | No | Posición en el top-10 (empates resueltos determinísticamente) | `1` |
| `score` | float | No | Puntuación BM25 o similitud coseno | `4.8125` |
| `corpus` | string | No | Representación evaluada (`A50`, `B50`, `C50`, `A_full`, `B_full`) | `B50` |
| `model` | string | No | Modelo de recuperación (`bm25`, `dense`) | `bm25` |

---

## 8. Selectores CSS / XPath descubiertos

> **PENDIENTE (issue `data-contracts-dict` tras completar `site-exploration-arch`):** descubrir y documentar los selectores reales directamente a partir del HTML inspeccionado de `books.toscrape.com`. No prellenar de memoria.

| Elemento / Atributo | Selector CSS / XPath | Supuestos | Fallo probable ante cambios HTML |
|---|---|---|---|
| Enlace a siguiente página de catálogo | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| Enlace a ficha individual desde catálogo | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `book_id` (UPC) | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `title` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `category` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `description` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `price` y `currency` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `rating` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `available_stock` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `number_of_reviews` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |
| `image_url` | `PENDIENTE` | `PENDIENTE` | `PENDIENTE` |

## 9. Reglas de normalización y comparación (M5)

> **PENDIENTE (issue `eval-comparison-rules`):** definir y congelar antes de evaluar M3 y M4 contra `gold_extraction.csv`.
