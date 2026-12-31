# Diccionario de datos y contratos de interfaz

> Esquemas basados en [`docs/enunciado.md`](enunciado.md) y evidencias reales de [`docs/architecture.md`](architecture.md) §5. Todos los ejemplos mostrados en este documento (salvo el vector de prueba de `doc_id` en §1) son **ilustrativos** y solo sirven para mostrar tipos y formatos.

## Convenciones globales

- **Codificación y fin de línea:** todos los archivos CSV y JSONL se escriben en **UTF-8 sin BOM** con fin de línea **LF (`\n`)**.
- **CSV:** separador coma (`,`), encabezado obligatorio en la primera fila, entrecomillado RFC 4180 (`QUOTE_MINIMAL`) y orden exacto de columnas definido en cada sección.
- **JSONL:** un objeto JSON válido por línea, sin líneas en blanco intermedias.
- **Nulos vs. cero:** en CSV los valores ausentes se guardan como cadena vacía (`""`); en JSONL como `null` (o `[]` en listas vacías). Nunca usar `0`, `"N/A"`, `"null"` ni marcadores artificiales para representar ausencia; `0` representa exclusivamente un cero observado.
- **Decimales:** punto (`.`) como separador decimal, sin separador de miles ni símbolo monetario (p. ej. `51.77`, `4.8125`). No se permiten `NaN` ni `Inf`.
- **Fechas y horas:** **ISO-8601 UTC** con segundos enteros y sufijo `Z` (`YYYY-MM-DDTHH:MM:SSZ`, p. ej. `2026-01-15T14:20:00Z`).
- **Rutas de archivo:** rutas relativas a la raíz del repositorio con barra POSIX (`/`, p. ej. `data/raw/books/book_8496bf8dba16.html`).
- **Diagnósticos:** los artefactos, logs y mensajes de error excluyen credenciales, query y fragmentos de URLs rechazadas, y rutas absolutas locales. `error` y `errors` usan causas fijas redactadas por el código y excluyen el texto crudo de las excepciones y los valores devueltos por el LLM. En M4 el formato por campo es `<campo>: <causa>` (p. ej. `rating: unsupported value`).

---

## 1. Manifiesto de URLs — `data/processed/urls.csv` (M1)

- **Clave única:** `doc_id` (relación 1 a 1 con `source_url`; sin duplicados de ninguno de los dos).
- **Orden de filas:** orden de descubrimiento en el catálogo (o por `doc_id`).

| Orden | Campo | Tipo | Nullable | Descripción | Ejemplo ilustrativo |
|---:|---|---|---|---|---|
| 1 | `doc_id` | string (`book_<12 hex>`) | No | Identificador estable derivado de `source_url` normalizada | `book_8496bf8dba16` |
| 2 | `source_url` | string (URL) | No | URL absoluta y normalizada de la ficha individual del libro | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| 3 | `catalogue_url` | string (URL) | No | URL absoluta de la página de catálogo, sin credenciales, query ni fragmento | `https://books.toscrape.com/catalogue/page-1.html` |
| 4 | `discovered_at` | string (ISO-8601 UTC) | No | Fecha y hora UTC de descubrimiento | `2026-01-15T14:20:00Z` |

### Algoritmo de normalización y cálculo de `doc_id`

1. Resolver el `href` contra `catalogue_url` con `urllib.parse.urljoin(catalogue_url, href)`.
2. Admitir únicamente `http` y `https` en la URL resuelta. Rechazar credenciales, incluso si solo se indica el usuario.
3. Convertir el host a minúsculas y exigir que sea exactamente `books.toscrape.com`. Admitir el puerto ausente, `:80` solo con `http` y `:443` solo con `https`. Emitir siempre `https` sin puerto. Esta transformación es local: [CP-1](architecture.md#6-revisión-de-robotstxt-y-política-de-solicitudes) sigue limitando las solicitudes a HTTPS.
4. Descartar solo los parámetros de seguimiento `utm_*`, `gclid` y `fbclid`. Cualquier otra clave, incluso con valor vacío, es un error. En la exploración ([arquitectura §5](architecture.md#5-exploración-inicial-del-sitio-bookstoscrapecom)) ninguna URL de ficha llevaba parámetros. Descartar siempre el fragmento (`#...`).
5. Conservar exactamente las mayúsculas y minúsculas de la ruta (`path`).
6. Validar la ruta completa con `fullmatch` y la expresión `/catalogue/[A-Za-z0-9_-]+_[0-9]+/index\.html`. Una ruta codificada o no ASCII podría dar otro `doc_id` para la misma ficha, por lo que se rechaza y reporta. El conjunto de caracteres se infiere de las fichas exploradas en [arquitectura §5](architecture.md#5-exploración-inicial-del-sitio-bookstoscrapecom) y se confirmó en la corrida completa de M1 del 2026-12-19: las 1000 URLs lo cumplen.
7. Calcular:

```text
doc_id = "book_" + sha256(source_url_normalizada.encode("utf-8")).hexdigest()[:12]
```

- Ante un rechazo, M1 omite el `doc_id` y reporta solo `catalogue_url` saneada, la posición del enlace en la página (desde 1) y una causa fija. La URL rechazada se excluye incluso en forma redactada. Los 12 caracteres hexadecimales en minúscula equivalen a **48 bits**. M1 **debe fallar explícitamente** si detecta una colisión (dos `source_url` normalizadas distintas con el mismo `doc_id`).
- **Vector de prueba (URL real):**
  - `source_url` normalizada: `https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html`
  - `doc_id` calculado: `book_8496bf8dba16`

### Reporte de recorrido — `data/processed/crawl_report.json`

- JSON UTF-8 sin BOM con LF, reemplazado de forma atómica durante el recorrido. `status` es `incomplete` o `complete`. `stop_cause` y `resume_reason` son texto o `null`. `robots` indica el resultado de la consulta de la corrida y registra su intento si se hizo.
- `counts` contiene enteros para `pages_visited`, `pages_downloaded`, `pages_reused`, `unique_urls`, `duplicates_discarded`, `rejected_links` y `errors`. `difference` resta `announced_total` de las fichas únicas. Ambos son `null` cuando la portada no anuncia un total.
- `rejections` lista `catalogue_url`, `position` desde 1 y `cause`. `errors` registra fallos de recorrido o escritura con `url` y `cause`. `attempts` conserva los intentos históricos de red, con `url` de trabajo y los campos de intento de §2, incluidos los fallos recuperados.
- Cada entrada de `pages` guarda `url`, `final_url`, `html_path`, `sha256`, `bytes` y `fetched_at`. Un reporte incompleto puede conservar capturas de una corrida anterior pendientes de verificar. La reanudación verifica tamaño y hash, y usa `fetched_at` como `discovered_at` para las fichas que aparecen por primera vez en esa página.
- Cada `html_path` es único en `pages`. Una captura nueva reemplaza cualquier entrada anterior con la misma ruta. Un reporte con rutas repetidas se rechaza.
- Una página con `next` inválido, sin `href` o que cierra un ciclo queda fuera de `pages`. La causa queda en `errors` y la reanudación vuelve a pedir esa página. Si el recorrido llega al final sin fichas válidas, queda `incomplete` con causa `no_books_found` y conserva el manifiesto previo.

---

## 2. Log de adquisición — `data/processed/crawl_log.csv` (M2)

- **Granularidad:** una fila por intento de red en orden de ejecución, más una fila con `status=skipped_existing` cuando se reutiliza un archivo válido ya existente en disco. Los saltos de redirección admitidos no generan fila propia: pertenecen al mismo intento y `final_url` recoge el destino final.
- **Último intento:** última fila del `doc_id` en el log. Solo informa qué ocurrió. El log admite varias filas por `doc_id`.
- **Captura vigente:** última fila `ok` o `skipped_existing` del `doc_id`, siempre que exista el archivo de `html_path` y coincidan su tamaño y SHA-256 con `bytes` y `sha256`. Las filas anteriores son historial y quedan fuera de la comparación con el archivo actual. Un fallo posterior conserva la captura. Si el archivo falta o difiere, M2 descarga de nuevo. Esto incluye una interrupción entre el reemplazo y la escritura de la fila del log.
- **Escritura y cobertura:** M2 valida el HTML, el tamaño y el SHA-256 sobre el archivo temporal antes del reemplazo atómico. Un `write_error` deja intacta la captura anterior. La cobertura se calcula dividiendo el número de capturas vigentes por el número de URLs únicas del manifiesto.
- **Pausa CP-1:** M2 mide la pausa con un reloj monótono. Como el log guarda `fetched_at` en segundos enteros, la pausa calculada a partir del log puede ser hasta 1 s menor que la real y por sí sola no demuestra un incumplimiento.
- **Integridad referencial:** todo `doc_id` debe existir en `data/processed/urls.csv`.

| Orden | Campo | Tipo | Nullable | Descripción | Ejemplo ilustrativo |
|---:|---|---|---|---|---|
| 1 | `doc_id` | string | No | Identificador del manifiesto `urls.csv` | `book_8496bf8dba16` |
| 2 | `source_url` | string (URL) | No | URL solicitada del manifiesto | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| 3 | `final_url` | string (URL) | Sí | URL final tras redirecciones, sin credenciales, query ni fragmento. `""` si no se puede analizar | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| 4 | `status` | string (enum) | No | Estado lógico del intento (lista cerrada abajo) | `ok` |
| 5 | `http_status` | integer | Sí | Código recibido de tres dígitos (100–999); los 600–999 se conservan como fallos inesperados, no como éxitos | `200` |
| 6 | `fetched_at` | string (ISO-8601 UTC) | No | Instante UTC de inicio del intento o de la verificación local | `2026-01-15T14:21:05Z` |
| 7 | `elapsed_ms` | integer (>= 0) | Sí | Tiempo de respuesta de red en milisegundos | `312` |
| 8 | `bytes` | integer (>= 0) | Sí | Tamaño exacto en bytes del archivo HTML guardado o reutilizado | `18432` |
| 9 | `html_path` | string (ruta relativa) | Sí | Ruta relativa al archivo HTML (`data/raw/books/<doc_id>.html`) | `data/raw/books/book_8496bf8dba16.html` |
| 10 | `sha256` | string (64 hex minúscula) | Sí | Hash SHA-256 de los bytes exactos almacenados | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| 11 | `error` | string | Sí | Causa fija definida por el código y obligatoria en los fallos | `""` |

### Valores permitidos de `status` y campos vacíos (`""`)

En todos los casos `doc_id`, `source_url`, `status` y `fetched_at` son obligatorios.

| `status` | Definición | Campos vacíos (`""`) |
|---|---|---|
| `ok` | Descarga HTTP 200 con HTML válido guardado en disco y verificado. | `error` |
| `skipped_existing` | Reutilización local sin solicitud. Exige que la última fila `ok` anterior del mismo `doc_id` coincida con el archivo local en `html_path`, `bytes` y `sha256`. Sin ese respaldo, M2 descarga la ficha. | `final_url`, `http_status`, `elapsed_ms`, `error` |
| `http_error` | Respuesta HTTP final distinta de `200` que no corresponda a `blocked` ni a `redirect_rejected` (incluye 4xx, 5xx, 204, 206 u otros códigos inesperados). | `bytes`, `html_path`, `sha256` |
| `timeout` | La solicitud agotó el tiempo límite antes de completar la respuesta. | `final_url`, `http_status`, `bytes`, `html_path`, `sha256` |
| `connection_error` | Error de red, DNS o TLS antes de recibir respuesta HTTP. | `final_url`, `http_status`, `bytes`, `html_path`, `sha256` |
| `redirect_rejected` | Redirección rechazada por salir del dominio/alcance permitido o exceder saltos. `final_url` guarda el destino rechazado saneado si se puede analizar. `http_status` se llena si hubo respuesta. | `bytes`, `html_path`, `sha256` |
| `non_html` | Respuesta HTTP 200 cuyo `Content-Type` no es `text/html` (con o sin parámetros). | `bytes`, `html_path`, `sha256` |
| `invalid_html` | Respuesta HTML vacía o truncada/corrupta que no supera la validación mínima de ficha. | `bytes`, `html_path`, `sha256` |
| `blocked` | Bloqueo o limitación del servidor: HTTP `401`, `403`, `407`, `429`, `451` o página de desafío; el código HTTP queda en `http_status`. | `bytes`, `html_path`, `sha256` |
| `write_error` | HTML válido recibido por red, pero falló la escritura o verificación en disco. | `bytes`, `html_path`, `sha256` |

---

### 2.1 Estado de ejecución - `data/processed/m2_run_state.json` (M2)

- **Formato:** objeto JSON UTF-8/LF, reemplazo atómico. Una sola corrida coordinada; cada ejecución guarda `in_progress` antes de la adquisición y el resultado después. No sustituye `crawl_log.csv` ni determina la vigencia de un HTML.
- **Campos iniciales:** `state` (enum: `in_progress`, `complete`, `incomplete`); `stop_cause` (string o null); `started_at` (ISO-8601 UTC); `previous_state` (enum anterior o null); `previous_stop_cause` (string o null); `resume_reason` (enum: `reviewed_policy`, `local_failure_resolved`, `interruption_recovered`, `retry_pending` o null); `resume_decision` (`confirmed` si se proporcionó un motivo, `not_required` en otro caso).
- **Campos al finalizar o detenerse:** `finished_at` (ISO-8601 UTC), `robots_status` (estado de robots del fetcher), `summary` (objeto con `unique_urls`, `valid_captures`, `manifest_difference`, `pending`, `coverage`, `unattempted_pending`, `attempted_pending` y `stop_cause`). `coverage` es número entre 0 y 1; los contadores son enteros (la diferencia frente a 1000 puede ser negativa). `complete` requiere cero pendientes y ninguna causa de parada.
- **Reanudación:** una corrida previa `in_progress` o `incomplete` exige `--resume-reason`. Si la causa no es null, `write_error` o `crawl_log_write_error`, exige `reviewed_policy`; la decisión no elude CP-1. Si el estado es ilegible o inválido, abortar antes de la red. Un archivo ausente representa ausencia de estado previo.

---

## 3. Extracción de libros — `data/processed/books_classical.csv` (M3) y `data/processed/books_llm.csv` (M4)

- **Clave única:** `doc_id` (sin duplicados). Los duplicados de `book_id` (UPC) se reportan para revisión, nunca se eliminan silenciosamente.
- **Universo de filas:**
  - `books_classical.csv`: una fila por cada captura vigente de M2 (§2), incluidos registros con extracción parcial.
  - `books_llm.csv` tiene exactamente una fila por cada `doc_id` de `data/gold_standard/sample_50.csv` (50 filas). El código asigna `doc_id`, `source_url` y `scraped_at` en todos los casos. Los 10 campos extraídos se guardan según el [estado final tras los reintentos](#41-dataprocessedllm_evidencejsonl).

| Orden | Campo | Tipo | Nullable | Procedencia | Formato / Regla | Ejemplo ilustrativo |
|---:|---|---|---|---|---|---|
| 1 | `doc_id` | string | No | Código (manifiesto) | Identificador estable de `urls.csv` | `book_8496bf8dba16` |
| 2 | `book_id` | string | Sí | Extraído | UPC mostrado en la ficha; **siempre cadena**, nunca entero | `a897fe39b1053632` |
| 3 | `title` | string | Sí | Extraído | Título completo sin recortes ni espacios sobrantes | `Example Book Title` |
| 4 | `category` | string | Sí | Extraído | Categoría específica del libro | `Science Fiction` |
| 5 | `description` | string | Sí | Extraído | Descripción literal sin HTML residual; `""` si falta `#product_description` | `An example description of the book.` |
| 6 | `price` | decimal (>= 0) | Sí | Extraído | Precio con impuestos, punto decimal y 2 decimales, sin símbolo | `51.77` |
| 7 | `currency` | string (ISO 4217) | Sí | Extraído | Código de 3 letras mayúsculas (`GBP` si se observa `£`) | `GBP` |
| 8 | `rating` | integer (1..5) | Sí | Extraído | Valoración entera de `1` a `5` | `4` |
| 9 | `available_stock` | integer (>= 0) | Sí | Extraído | Unidades disponibles (`0` = cero observado; `""` = ausente) | `22` |
| 10 | `number_of_reviews` | integer (>= 0) | Sí | Extraído | Número de reseñas (`0` = cero observado; `""` = ausente) | `0` |
| 11 | `image_url` | string (URL) | Sí | Extraído | URL absoluta `https://` de la portada (sin descargar el binario) | `https://books.toscrape.com/media/cache/example.jpg` |
| 12 | `source_url` | string (URL) | No | Código (manifiesto) | URL normalizada tomada de `urls.csv` | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| 13 | `scraped_at` | string (ISO-8601 UTC) | No | Código | Fecha y hora UTC del procesamiento local | `2026-01-16T09:00:00Z` |

### 3.1 Reporte de extracción - `data/processed/classical_report.json` (M3)

- **Formato:** objeto JSON UTF-8/LF, reemplazado de forma atómica después del CSV. `scraped_at` (string ISO-8601 UTC) coincide con el valor de todas las filas de la corrida.
- **Conteos:** `counts` contiene los enteros `manifest` (fichas del manifiesto), `rows` (filas del CSV), `missing_captures` (fichas sin captura vigente) y `partial_rows` (filas con al menos un error de campo).
- **Nulos:** `null_counts` contiene el número de valores vacíos de cada uno de los diez campos extraídos, incluso si el conteo es cero.
- **Detalle:** `missing_captures` (lista de `doc_id` en orden del manifiesto), `field_errors` (lista de objetos con `doc_id`, `field` y `cause`, en orden de fila y columna) y `duplicate_book_ids` (lista de objetos con `book_id` y `doc_ids`, en orden de primera aparición del UPC, con sus identificadores en orden del manifiesto). Los UPC vacíos se excluyen de los duplicados. Las listas sin entradas se guardan como `[]`.

---

## 4. Evidencias y enriquecimiento LLM (M4)

### 4.1 `data/processed/llm_evidence.jsonl`

- **Formato:** JSONL (UTF-8, LF). Clave única: `doc_id` (una línea por cada `doc_id` en `sample_50.csv`).
- **Claves obligatorias de primer nivel (10):**

| Clave | Tipo | Nullable | Descripción |
|---|---|---|---|
| `doc_id` | string | No | Identificador de `sample_50.csv` |
| `model` | string | No | Nombre y etiqueta/versión exacta del modelo (p. ej. `llama3.1:8b`) |
| `prompt_version` | string | No | Identificador de versión del prompt usado (p. ej. `v1`) |
| `validation_status` | string (enum) | No | `valid`, `partial`, `invalid` o `error` |
| `retries` | integer (>= 0) | No | Número de reintentos efectuados tras el intento inicial |
| `latency_s` | float (>= 0) | Sí | Latencia total del documento en segundos (incluye preparación, validación y reintentos) |
| `input_tokens` | integer (>= 0) | Sí | Tokens de entrada reportados por el proveedor (`null` si no disponible) |
| `output_tokens` | integer (>= 0) | Sí | Tokens de salida reportados por el proveedor (`null` si no disponible) |
| `evidence` | object | No | Mapa con los 10 campos extraídos; cada entrada tiene `value`, `quote` (`string\|null`), `present_in_html` (`bool\|null`) y `supports_value` (`bool\|null`) |
| `errors` | array[string] | No | Lista de errores de validación o ejecución (`[]` si no hubo errores) |

El estado corresponde al resultado final tras los reintentos. Siempre se escribe una fila en `books_llm.csv` con `doc_id`, `source_url` y `scraped_at` asignados por el código.

| Estado | Resultado | Campos extraídos en el CSV |
|---|---|---|
| `valid` | JSON con la estructura requerida y valores respaldados o nulos legítimos. | Valores emitidos y `""` para los nulos. |
| `partial` | JSON con la estructura requerida y al menos un valor conservado tras detectar valores sin respaldo o con tipo o rango inválido. | Se conservan los valores de tipo y rango válidos, incluidos los que tienen `supports_value=false`. Los descartados quedan en `""` y su causa en `errors`. |
| `invalid` | JSON ilegible, estructura incorrecta o descarte de todos los valores emitidos. | Los 10 campos en `""`. |
| `error` | Fallo de ejecución, por ejemplo un timeout. | Los 10 campos en `""`. |

`evidence` siempre contiene las 10 claves. Para un campo sin valor guardado, `value`, `quote`, `present_in_html` y `supports_value` son `null`. `supports_value` es `null` si y solo si `value` es `null`. M5 usa `supports_value=false` para medir los valores sin evidencia ([enunciado §11](enunciado.md#11-m5--evaluación-de-calidad-y-robustez)).

Ejemplo ilustrativo de registro:

```json
{"doc_id":"book_8496bf8dba16","model":"llama3.1:8b","prompt_version":"v1","validation_status":"valid","retries":0,"latency_s":3.42,"input_tokens":1250,"output_tokens":210,"evidence":{"book_id":{"value":"a897fe39b1053632","quote":"<td>a897fe39b1053632</td>","present_in_html":true,"supports_value":true},"title":{"value":"Example Book Title","quote":"<h1>Example Book Title</h1>","present_in_html":true,"supports_value":true},"category":{"value":"Science Fiction","quote":"<a>Science Fiction</a>","present_in_html":true,"supports_value":true},"description":{"value":null,"quote":null,"present_in_html":null,"supports_value":null},"price":{"value":51.77,"quote":"£51.77","present_in_html":true,"supports_value":true},"currency":{"value":"GBP","quote":"£51.77","present_in_html":true,"supports_value":true},"rating":{"value":4,"quote":"star-rating Four","present_in_html":true,"supports_value":true},"available_stock":{"value":22,"quote":"In stock (22 available)","present_in_html":true,"supports_value":true},"number_of_reviews":{"value":0,"quote":"<td>0</td>","present_in_html":true,"supports_value":true},"image_url":{"value":"https://books.toscrape.com/media/cache/example.jpg","quote":"../../media/cache/example.jpg","present_in_html":true,"supports_value":true}},"errors":[]}
```

### 4.2 `data/processed/books_enriched.jsonl`

- **Formato:** JSONL (UTF-8, LF). Clave única: `doc_id` (como mínimo los 50 `doc_id` de `sample_50.csv`).
- **Separación estricta:** nunca mezcla inferencias con los campos explícitos de `books_llm.csv`; si título y descripción no aportan evidencia suficiente, devuelve `null` (en escalares) o `[]` (en listas).
- **Claves obligatorias de primer nivel (14):**

| Clave | Tipo | Nullable | Descripción |
|---|---|---|---|
| `doc_id` | string | No | Identificador del libro |
| `model` | string | No | Nombre y etiqueta o versión exacta del modelo |
| `prompt_version` | string | No | Identificador de versión del prompt |
| `retries` | integer (>= 0) | No | Número de reintentos tras el intento inicial |
| `latency_s` | float (>= 0) | Sí | Latencia total en segundos, incluida preparación, validación y reintentos |
| `input_tokens` | integer (>= 0) | Sí | Tokens de entrada (`null` si no están disponibles) |
| `output_tokens` | integer (>= 0) | Sí | Tokens de salida (`null` si no están disponibles) |
| `primary_topic` | string | Sí | Temática principal inferida (`null` sin evidencia) |
| `secondary_topics` | array[string] | No | Temáticas secundarias con cadenas no vacías (`[]` sin evidencia) |
| `keywords` | array[string] | No | Palabras clave con cadenas no vacías (`[]` sin evidencia) |
| `target_audience` | string | Sí | Público objetivo probable (`null` sin evidencia) |
| `evidence` | object | No | Fragmentos literales de título/descripción que sustentan los campos inferidos (`{}` si todos son nulos/vacíos) |
| `validation_status` | string (enum) | No | `valid`, `partial`, `invalid` o `error` |
| `errors` | array[string] | No | Lista de errores de validación o ejecución (`[]` si no hubo errores) |

Estados del enriquecimiento:

- `valid` exige JSON con la estructura requerida y valores respaldados. `null` y `[]` por falta legítima de evidencia también son válidos.
- `partial` exige JSON con la estructura requerida, al menos un valor descartado por tipo, rango o falta de respaldo y al menos un valor conservado.
- `invalid` se usa si el JSON es ilegible, la estructura es incorrecta o se descartan todos los valores emitidos.
- `error` se usa si falla la ejecución, por ejemplo por timeout.

El estado es el del resultado final tras los reintentos. Solo se guardan valores respaldados. Se reemplaza un escalar descartado por `null` o se quita el elemento descartado de la lista. El motivo queda en `errors`. Con `invalid` o `error`, los cuatro atributos se guardan vacíos y `evidence` es `{}`.

`evidence` contiene exactamente las claves de los atributos no vacíos. Cada clave contiene una lista de objetos con `value`, `quote` y `source_field`, uno por valor y en el orden del atributo. En un escalar la lista tiene un solo objeto. `quote` es un fragmento literal no vacío del texto de `title` o `description` indicado en `source_field`. M4 obtiene ambos textos del HTML local con los selectores de §8 y comprueba que la cita esté presente y sustente el valor. M4 nunca lee `books_classical.csv` ([enunciado §10](enunciado.md), R54).

Ejemplo ilustrativo para la descripción «A crew explores an orbital station.»:

```json
{"doc_id":"book_8496bf8dba16","model":"llama3.1:8b","prompt_version":"enrich-v1","retries":0,"latency_s":2.15,"input_tokens":640,"output_tokens":185,"primary_topic":"orbital station","secondary_topics":[],"keywords":["orbital station","crew"],"target_audience":null,"evidence":{"primary_topic":[{"value":"orbital station","quote":"A crew explores an orbital station.","source_field":"description"}],"keywords":[{"value":"orbital station","quote":"orbital station","source_field":"description"},{"value":"crew","quote":"crew","source_field":"description"}]},"validation_status":"valid","errors":[]}
```

### 4.3 Reporte reproducible — `data/processed/llm_run_report.json`

Objeto JSON UTF-8 y LF, escrito después de los tres resultados. Incluye la etiqueta/digest del modelo, versión del servidor local y cliente, hardware declarado al ejecutar, configuración de inferencia y límites, versiones y texto exacto de ambos prompts, sus esquemas JSON, fecha UTC, duración global, conteos por estado, UPC duplicados y `artifact_sha256` para los tres resultados. `api_cost: null` indica que no hubo tarifa por API; no implica ausencia de costo computacional. La corrida no es íntegra si falta el reporte o si una huella no coincide con el archivo correspondiente. Se excluyen rutas personales, credenciales y valores de excepciones.

La validación del enriquecimiento es conservadora: verifica que cada cita literal pertenezca al campo fuente y que las palabras informativas del atributo estén contenidas en la cita. No equivale a una comprobación semántica general, puede descartar inferencias válidas expresadas mediante sinónimos y requiere discusión en M5. No se usan valores de M3 ni del gold standard para corregir las salidas. La cita demuestra la procedencia textual, no que la inferencia sea correcta. El filtro congelado enrich-v3 exige coincidencia léxica también a temas y público: por ello no conserva temas abstractos como «Space exploration». El ejemplo de §4.2 se ajustó a este comportamiento y A retiró la prueba independiente que lo exigía. La propuesta v4, evaluada tras observar los resultados de v3 únicamente en cinco fichas fuera de la muestra, aumentó cobertura pero no cumplió el criterio cualitativo de etiquetas e inferencias respaldadas; se conserva v3.

---

## 5. Gold standard de extracción (sección 9 del enunciado)

### 5.1 `data/gold_standard/sample_50.csv`

- **Clave única:** `doc_id` (50 filas ordenadas por `doc_id`, seleccionadas con semilla reproducible).
- El fixture `tests/fixtures/artifacts/sample_50.csv` representa tres de las cuatro fichas sintéticas para verificar la separación entre muestra y catálogo.

| Orden | Campo | Tipo | Nullable | Descripción | Ejemplo ilustrativo |
|---:|---|---|---|---|---|
| 1 | `doc_id` | string | No | Identificador estable de una de las 50 fichas seleccionadas | `book_8496bf8dba16` |
| 2 | `source_url` | string (URL) | No | URL normalizada de referencia | `https://books.toscrape.com/catalogue/example-book_1/index.html` |
| 3 | `annotator` | string (`A`\|`B`) | No | Integrante asignado a la anotación inicial (25 `A`, 25 `B`) | `A` |

### 5.2 `data/gold_standard/gold_extraction.csv`

- **Clave única:** `doc_id` (exactamente los mismos 50 `doc_id` que `sample_50.csv`).
- **Columnas (11, orden exacto):** `doc_id`, `book_id`, `title`, `category`, `description`, `price`, `currency`, `rating`, `available_stock`, `number_of_reviews`, `image_url`. Mismos tipos, formatos y política de nulos que §3.
- **Origen:** anotación manual. El procedimiento y los desacuerdos están en [`annotation_notes.md`](../data/gold_standard/annotation_notes.md).

---

## 6. Representaciones del corpus (M6)

- **Archivos generados (JSONL, UTF-8, LF):**
  - Catálogo completo (mismo conjunto exacto de `doc_id` válidos de M2): `data/processed/corpus_a.jsonl`, `data/processed/corpus_b.jsonl`.
  - Colección común de 50 libros (exactamente los 50 `doc_id` de `sample_50.csv`): `data/processed/corpus_a50.jsonl`, `data/processed/corpus_b50.jsonl`, `data/processed/corpus_c50.jsonl`.
  - Metadatos no textuales separados: `data/processed/corpus_metadata.csv` (`doc_id`, `price`, `currency`, `rating`, `available_stock`, `number_of_reviews`, `image_url`, `source_url`).
- **Clave única por archivo:** `doc_id` (sin duplicados; conjuntos de `doc_id` idénticos dentro de `{A_full, B_full}` y dentro de `{A50, B50, C50}`).
- **Reglas de contenido:**
  - `A` / `A50`: texto visible extraído del `<body>` excluyendo `<script>`, `<style>` y `<noscript>`, con espacios normalizados.
  - `B` / `B50`: concatenación simple (sin pesos) de `title`, `category` y `description` no vacíos de `books_classical.csv`.
  - `C50`: texto de `B50` más los valores no vacíos de `books_enriched.jsonl` con estado `valid` o `partial`, en el orden fijo `primary_topic`, `secondary_topics`, `keywords`, `target_audience`. Mantener el orden interno de cada lista y unir los componentes no vacíos con un solo espacio. Con `invalid` o `error`, copiar el texto de `B50`. El libro permanece en el corpus en todos los casos.
  - Prohibido indexar `doc_id`, `book_id`, precios, URLs, logs, timestamps o marcadores artificiales; si faltan todos los campos textuales, `text` es `""` (nunca `null`).

| Clave | Tipo | Nullable | Descripción | Ejemplo ilustrativo |
|---|---|---|---|---|
| `doc_id` | string | No | Identificador compartido entre representaciones | `book_8496bf8dba16` |
| `text` | string | No | Texto indexable (`""` si faltan todos los campos textuales) | `Example Book Title Science Fiction An example description.` |

### 6.1 Reporte de construcción — `data/processed/corpus_report.json`

Objeto JSON UTF-8/LF, reproducible y publicado al final de la construcción. No
incluye la fecha de ejecución ni rutas locales. Claves:

| Clave | Contenido |
|---|---|
| `universe` | `manifest`, `captures`, `sample` (conteos); `capture_coverage` (capturas/manifiesto), `missing_classical_rows` y `missing_capture_ids` (lista ordenada) |
| `identity_checks` | Booleanos `full_equal`, `sample_equal`, `sample_subsets` y `metadata_equal`, todos true o la corrida falla |
| `corpora` | Mapas `a`, `b`, `a50`, `b50`, `c50`: documentos reales y esperados, cobertura, bytes del JSONL, textos vacíos y nulos, duplicados de ID y texto, longitudes en palabras |
| `classical_null_counts` | Conteos de cadenas vacías por atributo textual/metadato de M3 sobre todo el universo; una fila M3 faltante cuenta sus valores como vacíos |
| `enrichment_null_counts` | Conteos de escalares null y listas vacías por atributo M4 sobre las 50 fichas |
| `enrichment_status_counts` | Conteos de valid, partial, invalid, error, incluidos ceros |
| `enrichment_fallback_count` | Fichas sin valores semánticos retenidos (incluye estados de fallo y casos sin inferencias); C50 copia B50 |
| `artifact_sha256` | Huellas de los cinco corpus y el CSV de metadatos |

Longitudes: número de palabras separadas por espacios; incluyen los textos vacíos con
longitud cero; mínimo, máximo, media, mediana y distribución 0, 1–100, 101–500, >500.
Duplicados de texto: filas excedentes respecto a un representante de cada texto exacto
(incluido vacío). No se eliminan. Cualquier ID duplicado impide generar la salida.
Metadatos CSV: conservar cadenas según §3, también 0; si falta M3, los campos textuales
y metadatos son vacíos, excepto `source_url`, que proviene del manifiesto M2.

En A/A50, para cumplir R72 y #22 se excluyen nodos de precio y filas con encabezados
de metadatos prohibidos conocidos del HTML de Books to Scrape (UPC/ID, precio/impuesto,
URL/fecha), además de nodos de scripts/estilos y HTML oculto. Se conservan texto de
navegación, ruidos restantes y números legítimos de prosa. No ejecutar CSS o JS ni
generalizar estos selectores a estructuras arbitrarias de otros sitios. En B/B50,
retirar únicamente el marcador final `...more` de la descripción. En C50, utilizar los
valores retenidos, no sus citas de M4; no reconsiderar inferencias.


---

## 7. Consultas, qrels y rankings (M7 y M8)

### 7.1 `data/gold_standard/queries.csv`

- **Clave única:** `query_id` (formato `Q1`, `Q2`, …; al menos 5 consultas en inglés formuladas antes de ver rankings).

| Orden | Campo | Tipo | Nullable | Descripción | Ejemplo ilustrativo |
|---:|---|---|---|---|---|
| 1 | `query_id` | string | No | Identificador único de consulta (`Q1`, `Q2`…) | `Q1` |
| 2 | `query_text` | string | No | Consulta en inglés (sin título exacto ni criterios de precio/rating) | `historical biographies about scientists` |
| 3 | `information_need` | string | No | Descripción de la intención de búsqueda y criterios de relevancia | `Books telling real-life stories of scientific discoveries.` |

### 7.2 `data/gold_standard/qrels_50.csv`

- **Clave única compuesta:** `(query_id, doc_id)`.
- **Integridad referencial:** `query_id` debe existir en `queries.csv` y `doc_id` debe existir en `sample_50.csv`.

| Orden | Campo | Tipo | Nullable | Descripción | Ejemplo ilustrativo |
|---:|---|---|---|---|---|
| 1 | `query_id` | string | No | Identificador de consulta | `Q1` |
| 2 | `doc_id` | string | No | Identificador del libro en `sample_50.csv` | `book_8496bf8dba16` |
| 3 | `relevance` | integer (`0`,`1`,`2`) | No | `0` = no relevante, `1` = parcialmente relevante, `2` = muy relevante | `2` |

### 7.3 Rankings — `data/processed/rankings_<model>_<corpus>.csv` (M7)

- **Archivos concretos:**
  - Experimento principal (50 fichas): `rankings_bm25_a50.csv`, `rankings_bm25_b50.csv`, `rankings_bm25_c50.csv`, `rankings_dense_a50.csv`, `rankings_dense_b50.csv`, `rankings_dense_c50.csv`.
  - Experimento complementario (catálogo completo): `rankings_bm25_a_full.csv`, `rankings_bm25_b_full.csv` (y opcionalmente `rankings_dense_a_full.csv`, `rankings_dense_b_full.csv`, `rankings_bm25_c_full.csv`, `rankings_dense_c_full.csv`).
- **Claves únicas compuestas:** `(query_id, corpus, model, rank)` y `(query_id, corpus, model, doc_id)`.
- **Orden y desempate:** por cada `(query_id, corpus, model)`, ordenar determinísticamente por `(-score, doc_id)` y asignar `rank` consecutivo desde 1, hasta `min(10, N)`.
- **Menos de diez resultados:** BM25 solo incluye documentos que comparten algún token con la consulta, y Dense, los que tienen texto. Una consulta sin resultados no deja filas: M8 toma la lista de consultas de `queries.csv` y puntúa con 0 las que falten.
- **Integridad referencial:** `query_id` debe existir en `queries.csv` y `doc_id` debe existir en el corpus indicado por `corpus`.

| Orden | Campo | Tipo | Nullable | Descripción | Ejemplo ilustrativo |
|---:|---|---|---|---|---|
| 1 | `query_id` | string | No | Identificador de consulta | `Q1` |
| 2 | `doc_id` | string | No | Identificador del libro recuperado | `book_8496bf8dba16` |
| 3 | `rank` | integer (`1..10`) | No | Posición en el top-10 | `1` |
| 4 | `score` | float | No | Puntuación BM25 o similitud coseno (punto decimal, seis decimales, finito) | `4.812500` |
| 5 | `corpus` | string (enum) | No | Representación evaluada: `A50`, `B50`, `C50`, `A_full`, `B_full` (o `C_full`) | `B50` |
| 6 | `model` | string (enum) | No | Modelo de recuperación: `bm25` o `dense` | `bm25` |

### 7.4 Resultados de evaluación RI (M8)

M8 consume los dieciséis artefactos locales congelados: consultas, muestra y qrels,
cinco corpus para comprobación de identificadores y los ocho rankings (§7.1–7.3).
Salidas en `data/processed/`, UTF-8 sin BOM y LF:

| Archivo | Columnas o claves |
|---|---|
| `evaluation_by_query.csv` | `query_id,corpus,model,precision_at_5,ndcg_at_10,retrieved_at_10,judged_at_10,unjudged_at_10,judged_coverage_at_10` |
| `evaluation_macro.csv` | `corpus,model,query_count,mean_precision_at_5,mean_ndcg_at_10,mean_judged_coverage_at_10,retrieved_at_10,judged_at_10,unjudged_at_10` |
| `evaluation_report.json` | `metric_policy`, `counts` (incluye `idcg_zero_query_count`), `systems`, `input_sha256` y `output_sha256` |

Clave compuesta de la tabla por consulta: `(query_id,corpus,model)`; contiene
todas las consultas de todos los sistemas (también las que no recuperan nada).
Clave de la tabla macro: `(corpus,model)`; ocho filas, promedios aritméticos
por todas las consultas y sumas de los conteos de cobertura. Los sistemas
se ordenan bm25 A50/B50/C50, dense A50/B50/C50, bm25 A_full/B_full; las consultas
preservan el orden de `queries.csv`. Los conteos son enteros no negativos,
los valores métricos se serializan con seis decimales en [0,1] sin redondear
antes de calcular las medias. No hay nulos.

Precision@5 usa denominador fijo 5 y relevancia $\ge 1$. NDCG@10 usa ganancia
$2^{rel}-1$, descuento $\log_2(i+1)$ para el puesto $i$ e IDCG de los 50 juicios,
con valor 0 si el ideal es cero. Posiciones finales ausentes aportan cero;
no se excluye ninguna consulta de la macro. En A_full/B_full, asignar
ganancia 0 a no juzgados es solo una convención de cálculo, no una anotación.
No modificar qrels; P@5 es conservadora y NDCG está normalizada por el gold de
50 (no necesariamente límite inferior frente al ideal desconocido completo).

`retrieved_at_10` es el número de filas, `judged_at_10` las que tienen juicio
explícito (incluido grado 0), `unjudged_at_10` la diferencia y
`judged_coverage_at_10 = judged_at_10 / retrieved_at_10` (0 sin resultados).
En muestra no puede haber documentos sin juicio. Los IDs sin recuperar al
final no son no juzgados. El reporte conserva política, números y hashes
de los bytes realmente usados (3 CSV de consultas/muestra/qrels, 5 corpus, 8 rankings)
y de los dos CSV publicados; sin rutas locales ni fecha.

Reproducibilidad, validaciones y códigos de salida en la
[especificación M8](specifications/M8_evaluation.md). Las pruebas y el desarrollo
no leen juicios humanos individuales ni rankings reales antes de congelarlos.


---

## 8. Selectores CSS / XPath descubiertos

> Selectores basados exclusivamente en la evidencia registrada en [`docs/architecture.md`](architecture.md) §5. Todas las respuestas HTML deben decodificarse como **UTF-8** desde los bytes originales (`response.content`, no `response.text`, porque el sitio envía `Content-Type: text/html` sin `charset`; §5.4).
>
> **Aislamiento frente a `Products you recently viewed` (§5.5):** varias fichas incluyen bloques `article.product_pod` debajo del libro principal con otros precios y ratings (hasta 7 `.price_color` en `alice-…_5`). Por ello `title`, `price`/`currency`, `available_stock` y `rating` **deben acotarse estrictamente a `.product_main`**, e `image_url` a **`#product_gallery`**, con fallo explícito si el contenedor no existe. El breadcrumb, `#product_description` y la tabla están fuera de `.product_main`.
>
> **Comprobación con HTML real (2026-12-18):** se verificaron los selectores sobre HTML real de `catalogue/page-2.html`, `sharp-objects_997` y `alice-…_5`: `article.product_pod a[title]` devuelve 20 enlaces, los mismos que `article.product_pod h3 a`; `ul.breadcrumb li:nth-of-type(3) a` devuelve `Mystery` y `Classics`; hay una sola `table` por ficha y el XPath por `th` devuelve UPC y reseñas. Los demás selectores de la tabla también devolvieron el valor del libro principal en esas dos fichas, y `alice-…_5` no tiene descripción.

| Elemento / Atributo | Selector CSS / XPath | Supuestos | Fallo probable ante cambios HTML | Evidencia (`architecture.md`) |
|---|---|---|---|---|
| Enlace a siguiente página de catálogo | CSS: `li.next a` (atributo `href`) | Paginación estática con `li.next`; la última página (p. ej. `page-50.html`) omite `li.next`; el `href` relativo se resuelve con `urljoin(page_url, href)`. | Si cambia la clase `next` o el paginador pasa a carga por JS, M1 se detiene en la página 1 sin error HTTP. | §5.1, §5.2 |
| Enlace a ficha individual desde catálogo | CSS: `article.product_pod a[title]` (atributo `href`; equivalente a `article.product_pod h3 a`) | Ejecutado solo en páginas de catálogo (nunca en fichas, donde `article.product_pod` aparece en `Products you recently viewed`); el enlace con `title` apunta a la ficha y se resuelve con `urljoin`. | Si se elimina el atributo `title` o cambia la clase `product_pod`, no se descubren fichas; si se aplica sobre fichas, captura libros de `Products you recently viewed`. | §5 (verificación manual), §5.2, §5.3, §5.5 |
| `book_id` (UPC) | XPath: `//table//tr[normalize-space(th)='UPC']/td` | Existe una única tabla de información fuera de `.product_main` con fila cuyo `th` tiene el texto literal `UPC`; el `td` contiene el código como cadena. | Si cambia el texto del encabezado (`UPC` → `Code`) o pasa de `th` a `td`, el extractor devuelve vacío (`""`). | §5.1, §5.3, §5.5 |
| `title` | CSS: `.product_main h1` | El título completo del libro principal está en el `h1` dentro de `.product_main` (a diferencia del catálogo donde el texto puede venir truncado). | Si se renombra `.product_main` o el título pasa a `h2`, el extractor falla o devuelve vacío; un selector global `h1` podría capturar el encabezado del sitio. | §5.3, §5.5 |
| `category` | CSS: `ul.breadcrumb li:nth-of-type(3) a` | El breadcrumb (fuera de `.product_main`) mantiene la jerarquía fija `Home > Books > <Categoría> > <Título>` y la categoría (incluso `Default`) ocupa siempre el tercer elemento. | Si se inserta un nivel adicional o se elimina `Home`, el índice 3 devolvería un nivel equivocado (`Books` o el título). | §5.1, §5.3, §5.5 |
| `description` | CSS: `#product_description + p` (hermano `p` inmediato posterior a `#product_description`) | La descripción es opcional: en fichas sin descripción (`alice-…_5`, `the-bridge-…_840`) no existe `#product_description` y el valor correcto es `""` (nulo). El texto `...more` es literal del HTML servido. | Si se inserta un contenedor entre `#product_description` y el `<p>`, `+ p` devolvería vacío; si `#product_description` cambia de `id`, se omiten todas las descripciones. | §5 (verificación manual), §5.1, §5.3, §5.4, §5.5 |
| `price` y `currency` | CSS: `.product_main .price_color` | Dentro de `.product_main` hay un único `.price_color` con símbolo monetario (`£` → `GBP`) y decimal (coincide con `Price (incl. tax)` en las fichas inspeccionadas), decodificado en UTF-8. | Sin acotar a `.product_main`, si `Products you recently viewed` apareciera antes o cambiara el orden, extraería el precio de otro libro sin error; si se usa `response.text` (ISO-8859-1), `£` se corrompe en `Â£`. | §5 (verificación manual), §5.1, §5.3, §5.4, §5.5 |
| `rating` | CSS: `.product_main .star-rating` (clase de palabra en inglés `One`…`Five`) | El rating se codifica como segunda clase CSS en inglés (`One`=1 … `Five`=5) dentro de `.product_main`, sin número visible. | Sin acotar a `.product_main`, capturaría el rating de un libro en `Products you recently viewed`; si cambia la convención de clases o el idioma, devolvería vacío. | §5.1, §5.3, §5.5 |
| `available_stock` | CSS: `.product_main .availability` | Texto con el patrón `In stock (<N> available)` dentro de `.product_main` (también presente en la fila `Availability` de la tabla); se extrae el entero `<N>` y si no figura cantidad se devuelve `""`. | Si cambia la redacción del paréntesis o desaparece `.availability` de `.product_main`, la expresión regular no encontrará el entero y devolverá vacío. | §5.1, §5.3, §5.5 |
| `number_of_reviews` | XPath: `//table//tr[normalize-space(th)='Number of reviews']/td` | Fila de la tabla de información fuera de `.product_main` cuyo `th` es `Number of reviews`; `0` es un valor observado válido, distinto de vacío (`""`). | Si cambia el texto del `th` o el orden de filas (si alguien indexara por posición), devolvería vacío o un dato erróneo. | §5.3, §5.5 |
| `image_url` | CSS: `#product_gallery img` (atributo `src`) | La portada de la ficha está dentro de `#product_gallery` (distinta de la miniatura del catálogo) con `src` relativo (`../../media/…`) resuelto con `urljoin(source_url, src)`. | Sin acotar a `#product_gallery`, un `img` global podría capturar miniaturas de `Products you recently viewed`; concatenar con la raíz en vez de `urljoin` produce rutas inválidas. | §5.2, §5.3, §5.5 |

---

## 9. Reglas de normalización y comparación (M5)

Se aplican por igual a `books_classical.csv` y `books_llm.csv` frente a `gold_extraction.csv`, y se congelan al integrarse en `main`, antes de medir. La normalización solo existe durante la comparación: no modifica ningún archivo.

**Alineación.** Por `doc_id`, sobre las 50 fichas y los 10 campos: 500 comparaciones por método. `books_classical.csv` tiene las 1.000 fichas, así que primero se filtra a los 50 `doc_id` de `sample_50.csv`; `books_llm.csv` ya debe traer solo la muestra. Sobre la salida restringida a la muestra, una fila ausente equivale a 10 salidas nulas y no sale del denominador, y un `doc_id` duplicado o ajeno detiene la evaluación.

**Nulos.** Solo `""` es nulo. `0`, `N/A` o `null` son valores.

| Campos | Normalización en ambos lados | Son iguales si |
|---|---|---|
| Todos los de texto | Unicode NFC; cada secuencia de espacios, saltos o espacios duros pasa a un espacio; sin espacios en los extremos | Según la fila de cada campo |
| `book_id` | Texto, conserva ceros iniciales | Coincidencia exacta |
| `title` | Texto | Coincidencia exacta, con mayúsculas, tildes y puntuación |
| `category`, `currency` | Texto, sin distinguir mayúsculas | Coincidencia exacta tras normalizar |
| `description` | Texto; se quita un único `...more` final, que es un control de la página y no parte de la descripción | Coincidencia exacta del texto completo. Un resumen, un recorte o una paráfrasis es un error |
| `price` | Decimal con punto, sin símbolo ni separador de miles | Igualdad numérica exacta, sin tolerancia (`24.5` = `24.50`) |
| `rating`, `available_stock`, `number_of_reviews` | Entero escrito solo con dígitos | Igualdad numérica |
| `image_url` | Esquema y host en minúsculas | Coincidencia exacta. Una URL relativa no se completa: el contrato de §3 exige una absoluta |

Una salida no nula que no se puede interpretar con el formato de su campo es un valor no nulo que no coincide; no se repara ni se trata como nula.

**Clasificación de cada comparación:**

| Gold standard | Salida | Resultado |
|---|---|---|
| Nulo | Nula | Correcta |
| Presente | Igual | Correcta |
| Presente | Nula | Omisión |
| Presente | Distinta | Valor erróneo |
| Nulo | No nula | Valor inventado |

Las correctas nulo/nulo cuentan en la exactitud global y se excluyen de la exactitud sobre campos presentes. Los valores sin evidencia (`supports_value=false`, §4.1) se miden aparte y no cambian esta clasificación.

---

## 10. Salidas de evaluación y robustez — `m5_*` (M5)

Todas las salidas de M5 se escriben en `data/processed/` en UTF-8 sin BOM y fin de línea LF (`\n`).

### 10.1 `data/processed/m5_robustness.jsonl`

- **Granularidad:** 40 líneas (10 fichas × 2 versiones × 2 métodos). Clave única compuesta: `(method, version, doc_id)`.
- **Claves obligatorias (10):** `method` (`classical` | `llm`), `version` (`original` | `variant`), `doc_id` (string), `html_sha256` (64 hex minúscula), `values` (objeto con los 10 campos en formato CSV texto; `""` = nulo), `supports_value` (`null` en `classical`; objeto de 10 campos con `bool | null` en `llm`), `status` (`valid` | `partial` | `invalid` | `error`), `errors` (`array[string]`), `retries` (entero `>= 0`) y `latency_s` (número `>= 0`).
- **Coherencia:** `evaluate` y la reanudación rechazan un registro cuyo `status`, `errors`, `supports_value` y `retries` no concuerden con sus `values`. En `llm` rigen los estados de §4.1 y el máximo de reintentos congelado. En `classical`, `retries` es `0` y `status` es `error` solo con `invalid_encoding`. `evaluate` aplica las mismas reglas a `llm_evidence.jsonl` y exige que sus valores coincidan con `books_llm.csv`. Un registro `classical` con un campo vacío distinto de `description` debe traer su causa en `errors`.
- **Tipos y formatos:** `evaluate` exige en `llm_evidence.jsonl` un registro por ficha de la muestra, aunque falte su fila en `books_llm.csv`, y en cada uno las diez claves de §4.1, sin otras, con los tipos y rangos de §3 y §4.1, y el `model` y `prompt_version` de `llm_run_report.json`. El precio se compara sin redondear: un tercer decimal es inválido. `gold_extraction.csv` y los `values` de `llm` deben cumplir los formatos de §3. A los `values` de `classical` no se les exige: una salida ilegible cuenta como errónea (§9). La `source_url` de `books_classical.csv` y `books_llm.csv` debe ser la de `sample_50.csv`.

### 10.2 `data/processed/m5_robustness_run.json`

- **Formato:** objeto JSON escrito antes de la corrida de robustez y verificado al reanudar o evaluar.
- **Claves obligatorias (5, sin otras):** `model_metadata` (exactamente `model`, `model_digest`, `ollama_version`, `client_version`, `hardware`), `config` (parámetros congelados de M4), `file_sha256` (mapa `original` y `variant` con el SHA-256 esperado por `doc_id`), `classical_sample` (`csv_sha256` de `books_classical.csv`, `latency_s` como mapa `doc_id` a segundos solo para las fichas de la muestra con fila en `books_classical.csv`, e `invalid_encoding` como conteo entero, no mayor que el número de esas filas con los diez campos vacíos) y `run_at` (ISO-8601 UTC).

### 10.3 `data/processed/m5_comparisons.csv`

- **Granularidad:** 1.400 filas (1.000 de `sample`, 200 de `original` y 200 de `variant`). Clave única compuesta: `(dataset, method, doc_id, field)`.

| Orden | Campo | Tipo | Nullable | Descripción |
|---:|---|---|---|---|
| 1 | `dataset` | string (enum) | No | `sample`, `original` o `variant` |
| 2 | `method` | string (enum) | No | `classical` o `llm` |
| 3 | `doc_id` | string | No | Identificador del libro en `sample_50.csv` |
| 4 | `field` | string | No | Uno de los 10 campos extraídos de §3 |
| 5 | `gold` | string | Sí | Valor de referencia en formato CSV (`""` si es nulo) |
| 6 | `output` | string | Sí | Salida del método en formato CSV (`""` si es nulo) |
| 7 | `outcome` | string (enum) | No | `correct`, `omission`, `wrong` o `invented` |
| 8 | `supports_value` | string (`true`\|`false`\|`""`) | Sí | Evidencia de M4 (`""` en `classical` o cuando `output` es `""`) |

### 10.4 `data/processed/m5_metrics.json` y `data/processed/m5_accuracy_latency.png`

- `m5_metrics.json`: objeto JSON con `sample_size`, `robustness_size`, `sample` (por método: `summary` con `overall` y `by_field`, donde cada proporción guarda `numerator`, `denominator` y `value` —`null` si `denominator == 0`—; `execution_errors`; `latency_s` con `mean`, `median`, `count` y `hardware`; y `api_cost: null`) y `robustness` (`hardware`, `doc_ids`, y por método: `original`, `variant`, `delta_accuracy`, `transitions` y `repeatability_vs_sample`). `unsupported_by_outcome` reparte los valores sin evidencia en `correct`, `wrong` e `invented`. En `classical`, `unsupported_rate` y `unsupported_by_outcome` son `null`.
- `m5_accuracy_latency.png`: gráfico PNG generado por `plot` con la exactitud por campo de ambos métodos y la latencia mediana por ficha en escala logarítmica indicando el equipo de cada medición.
