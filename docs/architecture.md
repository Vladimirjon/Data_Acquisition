# Arquitectura del sistema — Books to Scrape (RI)

> Documento vivo de arquitectura y exploración inicial (secciones 2 y 5 de [`docs/enunciado.md`](enunciado.md)).  
> La sección 5 recoge la exploración real del sitio; la sección 6 registra la evidencia observada de `robots.txt` y la propuesta CP-1, que sigue pendiente de aprobación explícita de ambos integrantes antes de cualquier corrida.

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

**Quién comprobó qué.** Todo lo de esta sección lo comprobó Claude Code (issue [#3](https://github.com/Vladimirjon/Data_Acquisition/issues/3)) con solicitudes HTTP (`requests`, `curl`) y con el navegador integrado de la app (DOM y consola, mediante scripts). Johann verificó manualmente una muestra el 2026-12-17 (detalle abajo); Jorge hizo su propia inspección con DevTools al revisar el PR [#40](https://github.com/Vladimirjon/Data_Acquisition/pull/40): comparó respuesta y DOM, y comprobó que la descripción falta en `alice-…_5` y aparece en `sharp-objects_997`.

**Verificación manual de Johann (DevTools y código fuente):**

- Con captura: en la portada, `article.product_pod` con `href` `catalogue/a-light-in-the-attic_1000/index.html` y título completo en `title`; en `catalogue/page-2.html`, el enlace `next` con `href="page-3.html"`; `catalogue/page-51.html` con estado 404 en Network; en el código fuente de `sharp-objects_997`, `#product_description` y el UPC `e00eb4fd7b871a48`.
- Informado sin captura: la ficha `alice-…_5` no tiene descripción; con JavaScript desactivado el contenido sigue visible; la respuesta llega como `text/html` sin `charset`; revisó además otras fichas de categorías distintas (no indicó cuáles); en la consola de `alice-…_5`, el conteo de `.price_color` dio lo esperado: 7 en la página y 1 dentro de `.product_main` (§5.5).

**Método:** solicitudes secuenciales, con pausa aproximada de 1 s o más, sin guardar ni pedir imágenes desde los scripts (el navegador sí cargó las de las páginas que abrió). Las horas están en UTC (2026-12-18T01:35Z es el 17-dic a las 20:35 en Ecuador). Las rutas son relativas a `https://books.toscrape.com/`.

### 5.1 Evidencias de páginas inspeccionadas

Portada y catálogo:

| URL | UTC (2026-12-18) | HTTP | Observado |
|---|---|---|---|
| `/` y `index.html` | 01:35:05–06 | 200 | Mismo tamaño (51294 bytes); 20 libros; `Page 1 of 50`; `1000 results`; 51 enlaces en el menú lateral (`Books` + 50 categorías) |
| `catalogue/page-1.html` | 01:35:08 | 200 | Mismos dos primeros libros que la portada, con enlaces escritos de otra forma |
| `catalogue/page-2.html` | 01:35:09 | 200 | 20 libros; enlaces `page-1.html` (previous) y `page-3.html` (next) |
| `catalogue/page-50.html` | 01:35:11 | 200 | 20 libros (981–1000); solo `previous` |
| `catalogue/page-51.html` | 01:35:12 | 404 | `404 Not Found nginx/1.21.6` |
| `catalogue/category/books/mystery_3/index.html` | 01:35:14 | 200 | `32 results`, 20 libros, `Page 1 of 2`, next = `page-2.html` |
| `catalogue/category/books/mystery_3/page-2.html` | 01:36:16 | 200 | Resultados 21–32; previous = `page-1.html` |
| `catalogue/category/books/travel_2/index.html` | 01:35:38 aprox. | 200 | `11 results`, 11 libros, sin bloque `ul.pager` |

Fichas (7, de 7 categorías distintas; se exigen al menos 5):

| Ruta (bajo `catalogue/`) | UTC | HTTP | Categoría (breadcrumb) | Observado |
|---|---|---|---|---|
| `a-light-in-the-attic_1000/index.html` | 01:35:15 | 200 | Poetry | UPC `a897fe39b1053632`, `£51.77`, `In stock (22 available)`, rating `Three` |
| `tipping-the-velvet_999/index.html` | 01:35:16 | 200 | Historical Fiction | UPC `90fa61229261140a`, `£53.74`, 20 disponibles, `One` |
| `soumission_998/index.html` | 01:35:18 | 200 | Fiction | Descripción en francés (`Dans une France assez proche de la nôtre…`) |
| `sharp-objects_997/index.html` | 01:35:19 | 200 | Mystery | Descripción de 1635 caracteres terminada en `...more` |
| `sapiens-a-brief-history-of-humankind_996/index.html` | 01:35:21 | 200 | History | `£54.23`, rating `Five` |
| `alice-in-wonderland-alices-adventures-in-wonderland-1_5/index.html` | 01:35:22 | 200 | Classics | **Sin descripción**: no existe `#product_description`; `1 available` |
| `the-bridge-to-consciousness-im-writing-the-bridge-between-science-and-our-old-and-new-beliefs_840/index.html` | 01:35:24 | 200 | Default | **Sin descripción**; la categoría se llama literalmente `Default` |

### 5.2 Paginación y enlaces relativos

- La paginación es estática: `<li class="current">Page 2 of 50</li>` y enlaces `<li class="next"><a href="page-3.html">`. El listado general tiene 50 páginas de 20 libros; la última no tiene `li.next` y la página 51 responde 404. Por tanto, el criterio de parada natural es la ausencia de `li.next`, no esperar el 404.
- `/`, `/index.html` y `/catalogue/page-1.html` enlazan los mismos 20 libros en el mismo orden: son la misma página 1 con tres URLs. M1 debe partir de `/` y seguir solo `li.next`; si siguiera también `previous`, volvería a visitar la página 1 con otra URL.
- En categorías, la primera página es `index.html` y las siguientes `page-N.html`; si caben en una página no hay paginador.
- Las páginas no declaran `<base>`, así que cada `href` se resuelve contra la URL de la página que lo contiene:

| Página de origen | `href` en el HTML | URL resuelta |
|---|---|---|
| `/` | `catalogue/a-light-in-the-attic_1000/index.html` | `/catalogue/a-light-in-the-attic_1000/index.html` |
| `catalogue/page-1.html` | `a-light-in-the-attic_1000/index.html` | la misma |
| `catalogue/category/books/mystery_3/index.html` | `../../../sharp-objects_997/index.html` | `/catalogue/sharp-objects_997/index.html` |
| `/` (siguiente) | `catalogue/page-2.html` | `/catalogue/page-2.html` |
| `catalogue/page-2.html` (siguiente) | `page-3.html` | `/catalogue/page-3.html` |

Conclusión: hay que usar `urljoin(url_de_la_pagina, href)`; concatenar con la raíz del sitio produce URLs erróneas en las páginas de `catalogue/`. Lo mismo aplica a las imágenes (`media/…` en portada, `../media/…` en catálogo, `../../media/…` en fichas).

### 5.3 Diferencias entre catálogo y ficha

| Dato | Catálogo (`article.product_pod`) | Ficha |
|---|---|---|
| Título | El texto del enlace puede venir truncado (`A Light in the ...`); el completo está en el atributo `title` | Completo en el `h1` |
| Disponibilidad | Solo `In stock` | `In stock (22 available)`, en `.product_main .availability` y en la fila `Availability` de la tabla |
| Categoría | No figura en cada libro | Tercer elemento del breadcrumb |
| Descripción | No figura | Párrafo que sigue a `#product_description`, si existe |
| UPC y número de reseñas | No figuran | Tabla de información (`UPC`, `Number of reviews`) |
| Precio | `£51.77` | `£51.77` en `.product_main .price_color`; coincide con la fila `Price (incl. tax)` en las 3 fichas comparadas (`_1000`, `_996`, `alice-…_5`), donde `Tax` es `£0.00` |
| Rating | Palabra en la clase (`star-rating Three`) | Igual, sin número visible |
| Imagen | Miniatura (`media/cache/2c/da/2cda….jpg`) | Otro archivo (`media/cache/fe/72/fe72….jpg`), en `#product_gallery img` |

En las 7 fichas, `Number of reviews` fue `0`: es un valor observado, no un nulo.

### 5.4 HTML por HTTP frente a DOM renderizado

**Conclusión: no se necesita ejecutar JavaScript** para obtener los datos requeridos.

- Los valores de las tablas anteriores salen del HTML devuelto a `requests` y `curl`, que no ejecutan JavaScript.
- En el navegador integrado se comparó el HTML crudo (`fetch` + `DOMParser`) con el DOM renderizado (`document`) en 10 páginas: `/`, `catalogue/page-2.html`, `catalogue/page-50.html` y las 7 fichas de §5.1. El HTML de `.page`, normalizando espacios, y su número de nodos coincidieron en todas, con jQuery ya cargado: los scripts no añadieron ni cambiaron nada en ese contenedor. El script y la salida están al final de este apartado.
- Los scripts son jQuery, Bootstrap, `oscar/ui.js`, datetimepicker y `oscar.init()`. jQuery se pide por `http://ajax.googleapis.com/…` y el navegador lo bloquea por contenido mixto; la página carga entonces una copia local (`window.jQuery || document.write(…)`). No se observó contenido agregado por scripts.
- `...more` está escrito en el HTML servido (no lo genera un script) y no se encontró en esa ficha un texto más largo: la etiqueta `meta description` tiene la misma longitud que el párrafo.

**Codificación:** la cabecera es `Content-Type: text/html`, sin `charset`, y `requests` asume `ISO-8859-1`, mientras el HTML declara `charset=UTF-8`. Usar `response.text` sin corregirlo convierte `£` (bytes `C2 A3`) en `Â£`. Se debe parsear `response.content` o fijar la codificación a UTF-8.

#### Script y salida de la comparación

Se comparó el marcado (`innerHTML`), no solo el texto. Para repetirlo, abrir la página y pegar esto en la consola de DevTools (para repetirlo en la misma página, recargarla antes):

```js
const response = await fetch(location.href, { cache: "no-store" });
const raw = new DOMParser().parseFromString(await response.text(), "text/html");
const html = (doc) => doc.querySelector(".page").innerHTML.replace(/\s+/g, " ").trim();
const nodes = (doc) => doc.querySelectorAll(".page *").length;
({
  sameHtml: html(raw) === html(document),
  chars: [html(raw).length, html(document).length],
  nodes: [nodes(raw), nodes(document)],
});
```

Salida del 2026-12-18, de 16:27:50 a 16:28:00 UTC (HTML recibido / DOM):

| Página | `sameHtml` | `chars` | `nodes` |
|---|---|---|---|
| `/` | `true` | 23728 / 23728 | 513 / 513 |
| `catalogue/page-2.html` | `true` | 23238 / 23238 | 515 / 515 |
| `catalogue/page-50.html` | `true` | 22797 / 22797 | 513 / 513 |
| `catalogue/a-light-in-the-attic_1000/index.html` | `true` | 3316 / 3316 | 65 / 65 |
| `catalogue/tipping-the-velvet_999/index.html` | `true` | 4275 / 4275 | 87 / 87 |
| `catalogue/soumission_998/index.html` | `true` | 5111 / 5111 | 106 / 106 |
| `catalogue/sharp-objects_997/index.html` | `true` | 6461 / 6461 | 125 / 125 |
| `catalogue/sapiens-a-brief-history-of-humankind_996/index.html` | `true` | 7699 / 7699 | 144 / 144 |
| `catalogue/alice-in-wonderland-alices-adventures-in-wonderland-1_5/index.html` | `true` | 7442 / 7442 | 179 / 179 |
| `catalogue/the-bridge-to-consciousness-im-writing-the-bridge-between-science-and-our-old-and-new-beliefs_840/index.html` | `true` | 7889 / 7889 | 179 / 179 |

### 5.5 Supuestos y fallo probable por cambio de HTML

**Riesgo principal: el bloque `Products you recently viewed`.** Varias fichas incluyen, debajo del libro, otros `article.product_pod` con sus propios precios y ratings. El número de elementos `.price_color` fue 1 en `_1000`, 2 en `_999`, 3 en `_998`, 4 en `_997`, 5 en `_996` y 7 en `alice_5`. `alice_5` dio los mismos 7 con `curl` sin cookies y sin `Set-Cookie` en la respuesta, así que el bloque viene en el HTML del servidor.

- Hoy `select_one(".price_color")` devuelve el valor correcto solo porque el libro principal aparece primero.
- Si la plantilla cambiara ese orden, o renombrara `product_main` y el extractor recurriera al selector global, se guardaría el precio o rating de **otro libro** sin ningún error visible. Título, precio, disponibilidad y rating deben buscarse dentro de `.product_main`, y la imagen dentro de `#product_gallery`, con un fallo explícito si el contenedor no existe. La tabla, la descripción, la galería y el breadcrumb están fuera de `.product_main`.
- Un crawler que busque `article.product_pod` en una ficha descubriría también estos enlaces: el descubrimiento debe hacerse sobre páginas de catálogo.

Otros supuestos frágiles: la categoría depende de la posición en el breadcrumb; el rating, del nombre de clase en inglés (`One`…`Five`); UPC y reseñas, del texto de los encabezados de la tabla (mejor buscar por `th` que por número de fila); la descripción, de ser hermano posterior de `#product_description`.

## 6. Revisión de `robots.txt` y política de solicitudes

### Evidencia observada

El 2026-12-18 a las 17:12:23 UTC se consultó mediante `GET` `https://books.toscrape.com/robots.txt`. Respondió HTTP 404 con una página HTML de error de nginx, sin directivas de `robots.txt`. Esta es toda la evidencia observada aquí: no se atribuyen cabeceras ni hash a la respuesta. Un 404 no proporciona reglas observables ni constituye permiso general para rastrear el sitio. Durante esta comprobación no se descargó el catálogo.

### Política propuesta CP-1 (pendiente de aprobación humana)

Los siguientes parámetros son una propuesta común para M1 y M2; **Johann (A) y Jorge (B) aún deben aprobarla**. No se registra como acuerdo del equipo ni como autorización para iniciar una corrida. Antes de cada corrida, se deben revalidar las indicaciones vigentes del sitio y del profesor; prevalece siempre la regla más estricta. Si la consulta de `robots.txt` da timeout, HTTP 5xx o 403, o una respuesta no interpretable, suspender la corrida hasta revisión humana. Un 404 no trae reglas observables y tampoco habilita por sí solo la adquisición.

- Solicitar solo HTML de la portada/catálogo (M1) y las fichas incluidas en `data/processed/urls.csv` (M2), en el origen HTTPS exacto `https://books.toscrape.com`. No descargar imágenes ni otros recursos externos. No seguir redirecciones a otro origen ni a rutas fuera del alcance del módulo; validar cada destino antes de solicitarlo. Permitir como máximo 3 saltos de redirección (`CRAWL_MAX_REDIRECTS=3`).
- Ejecutar secuencialmente, con como máximo una solicitud en curso. Toda petición de red (incluidas redirecciones, reintentos y solicitudes que terminan en error) debe esperar al menos 1 s después de que finalice el intento anterior. Solo un integrante ejecuta adquisición a la vez: A coordina M1 y B M2 en turnos, nunca simultáneamente.
- Identificarse con un `User-Agent` académico que incluya la URL del repositorio y no contenga datos personales.
- Aplicar timeout explícito de 10 s para conexión y 10 s para lectura. Los únicos errores transitorios reintentables son timeout y HTTP 500, 502, 503 o 504. El presupuesto global de la corrida es de hasta 2 reintentos adicionales (`CRAWL_MAX_RETRIES=2`); cada reintento lo consume. El backoff exponencial propuesto es 2 s y 4 s, con tope de espera de 30 s.
- Un `Retry-After` válido, expresado en segundos o como fecha HTTP, prevalece sobre el backoff. Esperar el máximo entre la pausa mínima, el backoff que corresponda y `Retry-After` cuando sea válido. Si la espera requerida supera 30 s, detenerse y coordinar; no acortar la espera para reintentar antes.
- Ante el primer HTTP 429, detener la cola. Solo se puede reintentar esa misma URL una vez, si queda presupuesto global, respetando la espera indicada arriba. Si vuelve a responder 429, detener toda la corrida; no continuar con otras URLs ni cambiar de URL para eludir la limitación. No reintentar HTTP 404. Ante HTTP 403 o cualquier bloqueo, detenerse sin intentar eludirlo.
- Compartir la captura y sus manifiestos/logs; al reanudar, reutilizar los archivos válidos en lugar de descargarlos otra vez. Las rutas previstas son `data/raw/catalogue/` y `data/processed/urls.csv` para M1; `data/raw/books/` y `data/processed/crawl_log.csv` para M2. La observación de `robots.txt` descrita arriba no afirma que exista una captura archivada en esas rutas.

Ambos integrantes deben aprobar explícitamente la misma versión CP-1 en [el issue #4](https://github.com/Vladimirjon/Data_Acquisition/issues/4) o en el PR que proponga estos mismos cambios, identificando §6 de este documento y los valores de `.env.example`. Hasta que consten ambas aprobaciones, la propuesta no es un acuerdo ni se debe iniciar la corrida. Los valores declarativos de `.env.example` corresponden a CP-1 y están disponibles para las especificaciones de M1/M2; no implican que los módulos actuales ya los apliquen.
