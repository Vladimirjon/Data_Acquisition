# Especificación - M1: Descubrimiento de URLs

- **Módulo:** `M1`
- **Issue vinculado:** `#6`
- **Responsable (Desarrollador):** `A (Vladimirjon)`
- **Revisor:** `B (Almejandro04)`
- **Requisitos cubiertos (`REQUISITOS.md`):** `R25–R32`

## 1. Propósito

Descubrir las fichas del catálogo en orden de aparición y entregar a M2 un manifiesto reproducible y las capturas originales de cada página.

## 2. Entradas, salidas y tipos de datos

### Entradas

- Portada `https://books.toscrape.com/` y destinos descubiertos en `li.next a`. Resolver cada enlace contra la URL final de la página.
- `data/processed/crawl_report.json` opcional y HTML de catálogo previo. Si el reporte indica `incomplete`, el operador debe revisar la causa y proporcionar `--resume-reason` con texto.

### Salidas

- Capturas byte a byte en `data/raw/catalogue/index.html` o `page-N.html`, según la URL final.
- `data/processed/urls.csv` en UTF-8 sin BOM y LF, con `doc_id,source_url,catalogue_url,discovered_at`. La fecha de descubrimiento es el inicio del intento que produjo la captura de la primera aparición.
- `data/processed/crawl_report.json` en UTF-8 y LF. Guarda `status`, `stop_cause`, `resume_reason`, `robots` de la corrida, `counts` (páginas recorridas, descargadas, reutilizadas, fichas únicas, duplicados, rechazos y errores), `announced_total`, `difference` (únicas menos anunciadas), `rejections`, `errors`, `pages` y `attempts`. El total se lee de `.form-horizontal strong` en la portada, o es `null` junto con la diferencia si falta un entero. Cada página registra `url`, `final_url`, `html_path`, `sha256`, `bytes` y `fetched_at`. Los intentos se conservan al reanudar.

## 3. Precondiciones, restricciones y comportamiento ante errores

- Antes de una corrida con red se deben revisar las indicaciones vigentes del sitio y del profesor y coordinar el turno. Rige [CP-1](../architecture.md#6-revisión-de-robotstxt-y-política-de-solicitudes) con los valores de `.env.example`. Las pruebas usan exclusivamente mocks y archivos temporales.
- El fetcher consulta `robots.txt` una vez, sin redirecciones ni reintentos, antes de la primera solicitud de contenido. Registra el 404 y continúa. Un 200 de texto plano interpretable se evalúa con `urllib.robotparser` para el agente académico y cada destino. Se adopta el mayor entre el `Crawl-delay` aplicable y 1 s. Una prohibición o cualquier otro resultado de la consulta suspende la corrida. Una corrida enteramente local omite la consulta.
- Cada GET es secuencial y se separa del fin del anterior por al menos la pausa vigente, medida con reloj monótono. Cada intento admite hasta tres saltos internos validados antes del GET, sin reiniciar el saldo de la URL de trabajo. Una redirección inválida o un bucle falla definitivamente. Solo se acepta HTTP 200 con `text/html` y cuerpo validado.
- Se admiten dos reintentos por URL de trabajo para timeout (también al leer el cuerpo) y HTTP 500/502/503/504. Se reintenta el último destino y se espera el máximo de la pausa vigente, el backoff de 2 o 4 s y el `Retry-After` válido en segundos o fecha HTTP. Más de 30 s suspende la corrida. Un cuerpo que se corta sin timeout se registra como `invalid_html`, conserva `http_status` y `final_url` y no se reintenta. La primera respuesta 429 permite solo un GET adicional al mismo destino y consume saldo. Únicamente un HTML válido en ese GET permite continuar. Otro 429, un bloqueo o agotar el saldo al recibir 429 suspende la corrida. Los demás errores de conexión y códigos inesperados son definitivos. El fetcher suspende al quinto fallo definitivo consecutivo de URLs distintas. Una descarga válida reinicia esa racha.
- M1 usa una cola y marca tanto la URL de trabajo como la final. Solo sigue paginación dentro de `/` y `/catalogue/page-<N>.html`. Valida UTF-8, el cierre `</html>` y al menos un enlace con el selector de ficha. Deduplica URLs normalizadas en orden y rechaza fichas inválidas o sin `href` con URL de catálogo, posición desde 1 y causa fija. Una colisión de `doc_id` es un error.
- Cada captura, reporte y manifiesto se publica con temporal en el mismo directorio y `os.replace`. El reporte registra el progreso con estado `incomplete` antes de iniciar y tras cada página. Conserva capturas previas pendientes de verificar hasta completar el recorrido. Solo la ausencia de `li.next` permite publicar el manifiesto y después marcar el reporte `complete`. Una interrupción entre ambas escrituras deja un manifiesto completo y un reporte pendiente de confirmar. Una página fallida, un ciclo, un `next` inválido o un fallo de escritura devuelve 1. Los fallos de página preservan el manifiesto previo.
- Se reutilizan las capturas registradas cuyo tamaño, hash y HTML coinciden. Si falta el archivo o cambian sus bytes, se descarga de nuevo. El reporte conserva el último motivo de reanudación. Un reporte ilegible, con rutas fuera del directorio de capturas o con un intento del historial al que le falte un campo, tenga un valor fuera del contrato o cuyo `status` contradiga sus otros campos (por ejemplo, `ok` sin HTTP 200), o la falta de motivo al reanudar un reporte incompleto, devuelve 2 sin solicitudes ni escrituras. Los errores usan causas fijas y nunca reproducen excepciones, credenciales, query ni rutas absolutas.

- Las señales de desafío detienen la corrida con cualquier código HTTP, incluso un 404 de `robots.txt`. Un `Crawl-delay` mayor de 30 s deja `robots.status` en `review_required` y detiene la corrida antes de pedir contenido. Cada intento tiene su propio límite de tres saltos y detecta sus propios bucles. Una fecha HTTP de `Retry-After` en formato asctime se interpreta en UTC.
- Antes de guardar o registrar una página, M1 verifica que su `next` tenga un `href` válido y no cierre un ciclo. Si falla, registra la causa en `errors` y retira la entrada anterior de `pages` si existe. Al reanudar vuelve a descargar esa página. Cada ruta de captura admite una sola entrada en el reporte. Si el recorrido llega al final sin fichas válidas, queda `incomplete` con causa `no_books_found` y conserva el manifiesto previo.
- M1 trabaja sobre una captura fija. Para volver a capturar el sitio, aparta manualmente `data/processed/crawl_report.json` y `data/raw/catalogue/`. Ejecuta M1 y confirma que quedó en `complete` y regeneró `data/processed/urls.csv` antes de usar M2.

## 4. Interfaces con otros módulos

- `crawler.normalize_book_url(base_url, href) -> str` y `crawler.compute_doc_id(normalized_url) -> str` conservan el [contrato de M1](../data_dictionary.md#1-manifiesto-de-urls--dataprocessedurlscsv-m1). `crawler.normalize_catalogue_url(base_url, href) -> str` aplica las mismas reglas con el alcance de catálogo.
- `Fetcher(session, validate_url, validate_html, *, clock, sleep, now)` recibe una función de URL absoluta que devuelve una URL normalizada o levanta `ValueError`, y una función de bytes a booleano. `clock`, `sleep` y `now` pueden inyectarse. `fetch(url)` devuelve `FetchResult(response, attempts, stop_cause)`. Sin respuesta hay fallo definitivo de URL, o suspensión si también hay causa de parada. Los intentos de la URL de trabajo incluyen `status`, `final_url`, `http_status`, `fetched_at`, `elapsed_ms` y `error` según [§2 del diccionario](../data_dictionary.md#2-log-de-adquisición--dataprocessedcrawl_logcsv-m2). Los saltos se registran como parte del intento y la consulta de robots queda en `Fetcher.robots`. `ok` en el fetcher certifica la respuesta en memoria. M2 le añade la verificación de escritura antes de registrarla como captura.
- Ejecutar `uv run --frozen python -m books_scraping_ri.crawler [--resume-reason TEXTO]` desde la raíz. La sesión de la CLI omite la configuración implícita de proxy y autenticación del entorno. Imprime el resumen en español y solicita justificar una diferencia frente al total anunciado.

## 5. Ejemplos de entrada y salida

- Desde `/`, `catalogue/page-2.html` lleva al catálogo. Allí `example-book_1/index.html` se resuelve bajo `/catalogue/`. Si ya apareció en portada, se conserva la primera fila y se suma un duplicado.
- Si la página 2 apunta a la portada, el reporte queda `incomplete` con causa `pagination_cycle`. El manifiesto previo se conserva.

## 6. Criterios de aceptación verificables

- [x] R25–R28: recorrido hasta el fin natural, limitado a catálogo, con detección de ciclos, normalización y rechazo seguro.
- [x] R29–R31: capturas exactas, manifiesto reproducible y atómico, colisiones explícitas y reporte persistente con diferencia frente al total anunciado.
- [x] R32: fixtures o respuestas simuladas para los escenarios de recorrido, política HTTP, persistencia y reanudación.
- [x] `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .` y `uv run --frozen pytest -q` pasan sin red real.

## 7. Casos de prueba previstos

### Pruebas propias del desarrollador

- Contrato de URL y constantes CP-1. Respuestas y cuerpos inválidos, timeouts, backoff, `Retry-After`, 429, bloqueos, destinos de redirección y reglas de robots con un reloj simulado.
- Escritura atómica, preservación del CSV ante fallos, reanudación parcial, captura alterada, segunda corrida sin red, colisión y redacción de secretos de prueba.

### Pruebas independientes previstas para el revisor

- Paginación relativa desde portada y catálogo, página final sin siguiente, enlace duplicado, ciclo, enlace externo y respuesta HTTP fallida.
