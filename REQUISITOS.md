# Requisitos verificables — Books to Scrape (RI)

Fuente de verdad: [`docs/enunciado.md`](docs/enunciado.md). Todos los requisitos nacen en estado `pendiente` y se marcan `cumplido` únicamente con evidencia verificable (comando, archivo y línea o enlace a PR).

## §1–§2 Alcance y arquitectura por pares

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R1 | §1 Alcance | "El único sitio que se utilizará es Books to Scrape" | Todas las URLs descubiertas y descargadas pertenecen exclusivamente a `books.toscrape.com`. | `m1-crawler-impl` | pendiente | |
| R2 | §1 Alcance | "descubrir las URLs y adquirir las 1.000 fichas" | `urls.csv` y `data/raw/books/` cubren el catálogo completo y justifican cualquier diferencia frente a 1 000. | `m1-crawler-impl`, `m2-downloader-impl` | pendiente | |
| R3 | §1 Alcance | "El enriquecimiento mediante LLM será obligatorio en la muestra de 50 fichas." | `books_enriched.jsonl` contiene resultados validados para las 50 fichas de `sample_50.csv`. | `m4-llm-impl` | pendiente | |
| R4 | §1 Alcance | "No se requiere automatización de navegador ni scraping de otros sitios." | El proyecto no usa automatización de navegador ni realiza scraping fuera de `books.toscrape.com`. | `setup-repo-env`, `m1-crawler-impl` | pendiente | |
| R5 | §1 Alcance | "No es necesario pagar por una API." | La configuración por defecto utiliza Ollama local sin API keys de pago en el repositorio. | `setup-repo-env`, `m4-llm-impl` | pendiente | |
| R6 | §1 Alcance | "Se debe trabajar en lenguaje Python" | Todo el código fuente y las pruebas están escritos en Python 3.12 (`pyproject.toml` y `.python-version`). | `setup-repo-env` | pendiente | |
| R7 | §1 Alcance | "respetar las indicaciones de acceso del sitio" | Política de solicitudes documentada tras revisar `robots.txt` y aplicada en M1 y M2. | `crawl-policy-robots`, `m2-downloader-impl` | pendiente | |
| R8 | §1 Alcance | "no descargar imágenes (solo sus URLs)" | Ningún módulo descarga binarios de imagen; solo se guarda la URL absoluta en `image_url`. | `m1-crawler-impl`, `m2-downloader-impl`, `m3-classical-impl` | pendiente | |
| R9 | §1 Alcance | "utilizar una copia local de los HTML para todos los experimentos posteriores." | M3, M4, M5, M6, M7 y M8 leen únicamente archivos locales de `data/raw/`, sin red. | `m3-classical-impl`, `m4-llm-impl`, `m6-corpus-impl` | pendiente | |
| R10 | §2 Arquitectura | "ambos deben desarrollar y revisar cuatro módulos." | A (`Vladimirjon`) desarrolla M1/M3/M5/M7 y revisa M2/M4/M6/M8; B (`Almejandro04`) viceversa. | `setup-repo-env`, `review-log-maintenance` | pendiente | |

## §3 Preparación del repositorio y GitHub Flow

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R11 | §3 GitHub Flow | "Cada grupo debe crear un repositorio compartido público." | Repositorio público en GitHub con rama `main` configurada y acceso para ambos integrantes y el profesor. | `setup-repo-env`, `final-delivery-release` | pendiente | |
| R12 | §3 GitHub Flow | "acordar el formato de los datos, las dependencias y las interfaces." | Esquemas en `docs/data_dictionary.md`, contratos en `AGENTS.md` y pines exactos en `pyproject.toml`/`uv.lock`/`requirements.txt`. | `setup-repo-env`, `data-contracts-dict` | pendiente | |
| R13 | §3 GitHub Flow | "Crear una rama corta a partir de main actualizado" | Cada módulo se trabaja en rama `tipo/NN-descripcion` creada desde `main` actualizado. | `docs-repo-guides`, `m1-crawler-impl` | pendiente | |
| R14 | §3 GitHub Flow | "Abrir un Pull Request hacia main, vincular el Issue e incluir evidencias" | Cada módulo tiene PR hacia `main` con Issue vinculado, pasos de reproducción y evidencias de pruebas. | `docs-repo-guides`, `review-log-maintenance` | pendiente | |
| R15 | §3 GitHub Flow | "El compañero revisa el diff, ejecuta las pruebas y aporta casos de prueba independientes." | Cada módulo tiene revisión del compañero y casos de prueba independientes verificables en el repositorio/PR. | `m1-crawler-review`, `m2-downloader-review`, `m3-classical-review`, `m4-llm-review`, `m5-validation-review`, `m6-corpus-review`, `m7-retrieval-review`, `m8-evaluation-review` | pendiente | |
| R16 | §3 GitHub Flow | "No se permiten autoaprobaciones ni integraciones sin revisión." | Ningún PR es aprobado por su autor y `main` exige aprobación del compañero antes de integrar. | `setup-repo-env`, `docs-repo-guides`, `review-log-maintenance` | pendiente | |

## §4 Spec-Driven Development y uso de IA

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R17 | §4 SDD y IA | "Antes de implementar cada módulo, creen una especificación en docs/specifications/" | Existen 8 especificaciones (`M1`–`M8`) en `docs/specifications/` enlazadas desde sus Issues antes de implementar. | `docs-repo-guides`, `m1-crawler-impl`, `m2-downloader-impl`, `m3-classical-impl`, `m4-llm-impl`, `m5-validation-impl`, `m6-corpus-impl`, `m7-retrieval-impl`, `m8-evaluation-impl` | pendiente | |
| R18 | §4 SDD y IA | "El revisor debe argumentar su decisión (Approve o Request changes) citando criterios" | Toda revisión de PR documenta explícitamente criterios comprobados y evidencias para `Approve` o `Request changes`. | `m1-crawler-review`, `m2-downloader-review`, `m3-classical-review`, `m4-llm-review`, `m5-validation-review`, `m6-corpus-review`, `m7-retrieval-review`, `m8-evaluation-review` | pendiente | |
| R19 | §4 SDD y IA | "No utilicen la misma salida del LLM como implementación y como única evidencia" | Las pruebas contrastan contra HTML reales, casos límite y cálculos manuales independientes. | `m4-llm-review`, `m5-validation-impl`, `m8-evaluation-impl` | pendiente | |
| R20 | §4 SDD y IA | "Registren en docs/review_log.md los prompts, sugerencias aceptadas o rechazadas, errores detectados" | `docs/review_log.md` documenta uso de IA (prompts, decisiones, errores y verificación) sin secretos ni volcados extensos. | `review-log-maintenance` | pendiente | |

## §5 Exploración inicial del sitio

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R21 | §5 Exploración | "Examinen la página principal, varias páginas del catálogo y al menos cinco fichas" | `docs/architecture.md` registra evidencias de inspección de portada, catálogo y ≥ 5 fichas de distintas categorías. | `site-exploration-arch` | cumplido | `docs/architecture.md` §5.1 (portada, 7 páginas de catálogo y 7 fichas de 7 categorías) |
| R22 | §5 Exploración | "Determinen si el contenido necesario está disponible sin ejecutar JavaScript." | `docs/architecture.md` compara HTML recibido por HTTP vs DOM inspeccionado y concluye si requiere JS. | `site-exploration-arch` | cumplido | `docs/architecture.md` §5.4, con script y salida (en 10 páginas coincidieron el marcado HTML de `.page`, normalizando espacios, y su número de nodos; no requiere JS) |
| R23 | §5 Exploración | "Documenten los selectores CSS o XPath que ustedes identifiquen, sus supuestos" | `docs/data_dictionary.md` y `docs/architecture.md` documentan selectores descubiertos, supuestos y un fallo probable por cambio HTML. | `site-exploration-arch`, `data-contracts-dict` | pendiente | |
| R24 | §5 Exploración | "Comprueben las indicaciones de acceso del sitio (incluido robots.txt si existe)" | Evidencia de consulta a `robots.txt` y política de solicitudes acordada en `docs/architecture.md`. | `crawl-policy-robots` | pendiente | |

## §6 M1 — Descubrimiento de URLs (crawler)

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R25 | §6 M1 Crawler | "recorra los enlaces de paginación" | M1 inicia en la URL principal y descubre fichas siguiendo paginación sin generar URLs por IDs consecutivos. | `m1-crawler-impl` | pendiente | |
| R26 | §6 M1 Crawler | "Mantengan un conjunto de URLs visitadas y una cola de páginas pendientes." | M1 mantiene visitadas y cola de pendientes, y finaliza correctamente ante ciclos. | `m1-crawler-impl` | pendiente | |
| R27 | §6 M1 Crawler | "Resuelvan enlaces relativos y normalicen URLs sin alterar parámetros significativos." | Enlaces relativos se resuelven a URLs absolutas normalizadas y los duplicados se descartan. | `m1-crawler-impl` | pendiente | |
| R28 | §6 M1 Crawler | "Limiten la navegación al sitio y al alcance acordado" | M1 excluye imágenes, enlaces externos y páginas de categorías fuera de alcance. | `m1-crawler-impl` | pendiente | |
| R29 | §6 M1 Crawler | "Guarden las páginas del catálogo y un manifiesto urls.csv" | Se guardan HTML del catálogo en `data/raw/catalogue/` y `urls.csv` con `doc_id`, `source_url`, `catalogue_url` y fecha de descubrimiento. | `m1-crawler-impl` | pendiente | |
| R30 | §6 M1 Crawler | "doc_id debe ser estable e independiente del extractor" | `doc_id` se deriva determinísticamente de la URL normalizada y se reutiliza en M2–M8. | `data-contracts-dict`, `m1-crawler-impl` | pendiente | |
| R31 | §6 M1 Crawler | "Reporten cantidad de páginas recorridas, URLs encontradas, duplicados descartados y errores." | M1 reporta conteos de ejecución y justifica cualquier diferencia frente a 1 000 fichas anunciadas. | `m1-crawler-impl` | pendiente | |
| R32 | §6 M1 Crawler | "paginación con enlaces relativos, página final sin enlace siguiente, enlace duplicado, ciclo" | Pruebas independientes de M1 cubren esos 4 casos más enlace externo y HTTP fallido con fixtures/mocks locales. | `m1-crawler-review` | pendiente | |

## §7 M2 — Adquisición y almacenamiento del HTML

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R33 | §7 M2 Downloader | "descarguen las fichas individuales, conservando los bytes originales en data/raw/books/" | M2 descarga fichas desde `urls.csv` guardando bytes originales en `data/raw/books/` separados de la extracción. | `m2-downloader-impl` | pendiente | |
| R34 | §7 M2 Downloader | "solicitudes secuenciales, pausa inicial de al menos un segundo entre solicitudes" | M2 ejecuta solicitudes secuenciales con pausa ≥ 1 s al mismo host y límites más restrictivos acordados. | `crawl-policy-robots`, `m2-downloader-impl` | pendiente | |
| R35 | §7 M2 Downloader | "timeout y número limitado de reintentos con espera creciente para errores transitorios." | M2 configura timeout explícito y reintentos acotados con backoff creciente ante errores transitorios. | `m2-downloader-impl` | pendiente | |
| R36 | §7 M2 Downloader | "Respeten Retry-After cuando corresponda y detengan o reduzcan la adquisición" | M2 respeta cabecera `Retry-After`, detiene/reduce ante limitación y no intenta eludir bloqueos. | `m2-downloader-impl` | pendiente | |
| R37 | §7 M2 Downloader | "Verifiquen código HTTP, tipo de contenido y éxito de escritura" | M2 valida código HTTP 2xx, `Content-Type` HTML y escritura exitosa; no guarda páginas de error como libros válidos. | `m2-downloader-impl` | pendiente | |
| R38 | §7 M2 Downloader | "Hagan el proceso reanudable: no descarguen nuevamente archivos válidos ya registrados" | Reejecutar M2 omite archivos válidos ya registrados en `crawl_log.csv`/disco salvo actualización explícita. | `m2-downloader-impl` | pendiente | |
| R39 | §7 M2 Downloader | "Registren en crawl_log.csv doc_id, source_url, final_url, status, http_status" | `crawl_log.csv` registra las 11 columnas obligatorias (incluyendo `fetched_at` UTC, `elapsed_ms`, `bytes`, `html_path`, `sha256`, `error`) y conserva fallos. | `m2-downloader-impl` | pendiente | |
| R40 | §7 M2 Downloader | "Reporten cobertura de adquisición = fichas válidas adquiridas / URLs únicas descubiertas." | M2 calcula y reporta la cobertura de adquisición verificable contra `urls.csv` y `crawl_log.csv`. | `m2-downloader-impl`, `m2-downloader-review` | pendiente | |
| R41 | §7 M2 Downloader | "timeout, HTTP 404, HTTP 429 simulado, contenido no HTML, respuesta válida, reanudación" | Pruebas independientes de M2 cubren los 7 escenarios (incluido fallo de escritura) sin solicitudes masivas a Internet. | `m2-downloader-review` | pendiente | |

## §8 M3 — Extracción clásica mediante selectores

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R42 | §8 M3 Clásico | "Con Beautiful Soup o lxml, implementen un extractor determinista" | M3 procesa HTML locales con Beautiful Soup/lxml y genera `books_classical.csv` (UTF-8, una fila por ficha válida). | `m3-classical-impl` | pendiente | |
| R43 | §8 M3 Clásico | "doc_id, book_id, title, category, description, price, currency, rating" | `books_classical.csv` respeta los 13 campos y tipos (incluyendo `available_stock`, `number_of_reviews`, `image_url`, `source_url`, `scraped_at` UTC). | `data-contracts-dict`, `m3-classical-impl` | pendiente | |
| R44 | §8 M3 Clásico | "usen nulos (campo vacío en CSV), distinguiendo cero de desconocido." | Atributos ausentes se guardan vacíos en CSV en M3 y M4 sin imputar ceros ni suposiciones. | `m3-classical-impl`, `m4-llm-impl` | pendiente | |
| R45 | §8 M3 Clásico | "Normalicen espacios y codificación sin eliminar contenido sustantivo" | Texto limpio sin HTML residual ni recorte de `description`; `image_url` resuelta a URL absoluta sin descargarla. | `m3-classical-impl` | pendiente | |
| R46 | §8 M3 Clásico | "Los campos de procedencia e identificación del manifiesto se asignan por código" | `doc_id`, `source_url` y `scraped_at` se asignan determinísticamente por código en M3 y M4, nunca por LLM. | `m3-classical-impl`, `m4-llm-impl` | pendiente | |
| R47 | §8 M3 Clásico | "UPC conservado como cadena, ausencia de duplicados de doc_id, errores registrados" | `book_id` se mantiene como cadena, sin `doc_id` duplicados, errores registrados por campo y UPC duplicados reportados sin borrado silencioso. | `m3-classical-impl` | pendiente | |
| R48 | §8 M3 Clásico | "precio con símbolo monetario, título largo, descripción ausente, valoración o stock" | Pruebas independientes de M3 cubren los 7 casos (incluyendo URL relativa, Unicode y cambios locales de etiquetas/clases). | `m3-classical-review` | pendiente | |

## §9 Gold standard de extracción

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R49 | §9 Gold standard | "seleccionen 50 fichas con una semilla reproducible sobre el listado ordenado por doc_id." | `sample_50.csv` se genera con semilla fija documentada sobre `doc_id` ordenado, cubriendo categorías variadas y campos ausentes. | `sample-50-selection` | pendiente | |
| R50 | §9 Gold standard | "Cada estudiante anota 25 fichas y verifica las 25 de su compañero" | Anotación manual de 10 campos (25 A + 25 B), verificación cruzada, registro de desacuerdos/resolución y sin usar salida de Beautiful Soup. | `gold-annotate-a`, `gold-annotate-b`, `gold-verify-freeze` | pendiente | |
| R51 | §9 Gold standard | "Guarden gold_extraction.csv y notas de anotación." | `data/gold_standard/gold_extraction.csv` y notas de anotación quedan congelados antes de medir resultados finales. | `gold-verify-freeze` | pendiente | |
| R52 | §9 Gold standard | "Definan antes de evaluar reglas idénticas de comparación para ambos métodos" | Reglas idénticas de normalización (espacios, moneda, números, URL, mayúsculas, nulos; no aceptar resúmenes por descripción literal) definidas antes de evaluar. | `eval-comparison-rules` | pendiente | |
| R53 | §9 Gold standard | "Utilicen otras fichas (fuera de las 50) para desarrollar y ajustar selectores y prompts." | Ajuste de selectores (M3) y prompts (M4) emplea solo fichas fuera de `sample_50.csv`. | `m3-classical-impl`, `m4-llm-impl` | pendiente | |

## §10 M4 — Extracción mediante LLM

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R54 | §10 M4 LLM | "Entreguen al LLM el HTML local. No le proporcionen el CSV de M3" | M4 procesa únicamente HTML locales de las 50 fichas sin acceder a `books_classical.csv` ni `gold_extraction.csv`. | `m4-llm-impl` | pendiente | |
| R55 | §10 M4 LLM | "prompt y un esquema JSON explícito para los diez atributos" | Prompt versionado con esquema JSON explícito, instrucción de nulo sin evidencia y tratamiento del HTML como datos (anti prompt injection). | `m4-llm-impl` | pendiente | |
| R56 | §10 M4 LLM | "Soliciten evidencias por campo y comprueben programáticamente su presencia y correspondencia" | Verificador programático comprueba presencia literal de la evidencia en el HTML fuente y su correspondencia con el valor. | `m4-llm-impl`, `m4-llm-review` | pendiente | |
| R57 | §10 M4 LLM | "Validen JSON, campos obligatorios, tipos y rangos mediante JSON Schema, Pydantic" | Validación con Pydantic sin inventar valores para reparar salidas inválidas; reintentos acotados y estado final registrado. | `m4-llm-impl` | pendiente | |
| R58 | §10 M4 LLM | "Guarden books_llm.csv con el mismo esquema de M3 y llm_evidence.jsonl" | `books_llm.csv` (13 campos, 50 filas incluyendo fallos) y `llm_evidence.jsonl` con evidencias, estado de validación y errores. | `m4-llm-impl` | pendiente | |
| R59 | §10 M4 LLM | "soliciten al LLM temática principal, temáticas secundarias, palabras clave y público objetivo" | `books_enriched.jsonl` en las 50 fichas con `doc_id`, inferencias sustentadas en título/descripción, evidencias y validación; nulo sin evidencia. | `m4-llm-impl` | pendiente | |
| R60 | §10 M4 LLM | "Registren modelo y versión, configuración, prompt exacto, tokens de entrada/salida" | Registro completo de modelo/versión, parámetros, prompt exacto, tokens (si disponibles), latencia/doc, reintentos y costo API o hardware/tiempo local. | `m4-llm-impl` | pendiente | |
| R61 | §10 M4 LLM | "JSON inválido, tipo incorrecto, valor inventado, evidencia incongruente, campo ausente" | Pruebas independientes de M4 cubren los 7 casos (incluyendo timeout y prompt injection) con respuestas simuladas offline. | `m4-llm-review` | pendiente | |

## §11 M5 — Evaluación de calidad y robustez

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R62 | §11 M5 Validación | "Comparen M3 y M4 contra el gold standard en las mismas 50 fichas" | 500 comparaciones por método alineadas por `doc_id`; fallos de extracción no se eliminan del denominador. | `m5-validation-impl` | pendiente | |
| R63 | §11 M5 Validación | "Distingan valores correctos, omisiones, valores erróneos y valores inventados" | Reporte por campo y global separa exactitud global, exactitud sobre campos presentes, omisiones, erróneos, inventados y tasa de valores sin evidencia. | `m5-validation-impl` | pendiente | |
| R64 | §11 M5 Validación | "errores de ejecución y latencia media/mediana. Informen costo por documento" | Resumen reporta errores de ejecución, latencia media/mediana (alcance temporal excluyendo descarga común) y costo por doc cuando aplique. | `m5-validation-impl` | pendiente | |
| R65 | §11 M5 Validación | "Seleccionen 10 fichas de la muestra y creen copias modificadas localmente" | 10 variantes HTML locales (clases cambiadas, reorganización o ruido) preservando hechos y valoración, sin alterar originales, con transformaciones documentadas y gold válido. | `robustness-variants` | pendiente | |
| R66 | §11 M5 Validación | "Ejecuten ambos métodos congelados, sin ajustar selectores ni prompts" | M3 y M4 congelados ejecutados sobre las 10 originales y 10 variantes emparejadas, calculando $\Delta Accuracy$. | `m5-validation-impl` | pendiente | |
| R67 | §11 M5 Validación | "tablas por campo, gráfico de exactitud y latencia, análisis de al menos cinco errores" | Entregable de M5 incluye tablas por campo, gráfico exactitud/latencia, análisis de ≥ 5 errores con evidencia HTML y prueba con ejemplo calculado a mano. | `m5-validation-impl`, `m5-validation-review` | pendiente | |

## §12 M6 — Construcción de tres representaciones del corpus

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R68 | §12 M6 Corpus | "A: texto no selectivo ... excluir scripts y estilos" | Corpus A (catálogo completo y A50) contiene texto visible del cuerpo HTML excluyendo `<script>` y `<style>`. | `m6-corpus-impl` | pendiente | |
| R69 | §12 M6 Corpus | "B: extracción selectiva — Título, categoría y descripción extraídos mediante M3" | Corpus B (catálogo completo y B50) concatena título, categoría y descripción de M3 de forma documentada y sin pesos especiales. | `m6-corpus-impl` | pendiente | |
| R70 | §12 M6 Corpus | "C: enriquecido — Corpus B más atributos semánticos inferidos y validados" | Corpus C50 (y opcionalmente catálogo completo) combina Corpus B con atributos semánticos inferidos y validados de M4. | `m6-corpus-impl` | pendiente | |
| R71 | §12 M6 Corpus | "construyan también A50, B50 y C50, exactamente con los mismos 50 doc_id." | Verificación automatizada comprueba conjuntos de `doc_id` idénticos entre A50/B50/C50 y entre A/B completos, sin descartar registros parciales o vacíos. | `m6-corpus-impl`, `m6-corpus-review` | pendiente | |
| R72 | §12 M6 Corpus | "No indexen IDs, precios, URLs, logs ni timestamps como si fueran texto semántico." | Archivos de corpus guardan solo `doc_id` y `text` sin marcadores artificiales para faltantes; metadatos se conservan aparte. | `m6-corpus-impl` | pendiente | |
| R73 | §12 M6 Corpus | "informe con tamaño, cobertura, nulos, duplicados y distribución de longitud" | Reporte estadístico de M6 incluye tamaño, cobertura, nulos, textos vacíos, duplicados y distribución de longitud de documentos. | `m6-corpus-impl`, `m6-corpus-review` | pendiente | |

## §13 M7 — Motor de búsqueda

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R74 | §13 M7 Búsqueda | "Usen la misma tokenización, normalización y parámetros BM25 entre corpus." | BM25 usa tokenización, normalización y parámetros idénticos en A/B/C, calculando estadísticas sobre cada índice. | `m7-retrieval-impl` | pendiente | |
| R75 | §13 M7 Búsqueda | "Seleccionen un único modelo de embeddings. Documenten modelo, configuración, tratamiento" | Dense Retrieval fija un único modelo de embeddings documentado (configuración, textos largos, normalización y búsqueda coseno exacta o índice fijo). | `m7-retrieval-impl` | pendiente | |
| R76 | §13 M7 Búsqueda | "Recuperen los diez primeros resultados por consulta. Registren query_id, doc_id, rank" | Rankings top-10 exportados con `query_id,doc_id,rank,score,corpus,model` y desempate determinista. | `data-contracts-dict`, `m7-retrieval-impl` | pendiente | |
| R77 | §13 M7 Búsqueda | "Experimento principal: BM25 sobre A, B y C en la colección común de 50" | Se ejecutan BM25 y Dense Retrieval en A50/B50/C50 y BM25 obligatorio en A y B del catálogo completo. | `m7-retrieval-impl` | pendiente | |
| R78 | §13 M7 Búsqueda | "colección pequeña con resultados conocidos, consultas sin coincidencias, empates, alineación" | Pruebas independientes de M7 cubren los 6 escenarios (incluyendo documentos vacíos y reproducibilidad de rankings). | `m7-retrieval-review` | pendiente | |

## §14 M8 — Evaluación de Recuperación de Información

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R79 | §14 M8 Evaluación | "Construyan al menos cinco necesidades de información en inglés" | `queries.csv` define ≥ 5 consultas en inglés con intención de búsqueda, creadas antes de ver rankings, sin títulos exactos ni temas inexistentes ni precio/rating. | `ir-queries-design` | pendiente | |
| R80 | §14 M8 Evaluación | "Ambos estudiantes juzgarán los 50 libros para cada consulta." | Juicios independientes A y B en escala 0/1/2 con criterios por consulta y resolución de desacuerdos congelada en `qrels_50.csv` (`query_id,doc_id,relevance`). | `qrels-judge-a`, `qrels-judge-b`, `qrels-reconcile-freeze` | pendiente | |
| R81 | §14 M8 Evaluación | "Precision@5 considera relevante un documento con grado 1 o 2." | Implementación de Precision@5 (relevante si `relevance >= 1`) aplicada con los mismos qrels a todos los sistemas. | `m8-evaluation-impl` | pendiente | |
| R82 | §14 M8 Evaluación | "Utilicen NDCG@10 con ganancia 2^rel-1 y descuento log2(i+1)." | Implementación de NDCG@10 con ganancia $2^{rel}-1$ y descuento $\log_2(i+1)$, reportando por consulta y media macro. | `m8-evaluation-impl` | pendiente | |
| R83 | §14 M8 Evaluación | "Verifiquen las fórmulas con ejemplos calculados a mano." | Pruebas unitarias e independientes validan Precision@5 y NDCG@10 frente a ejemplos calculados manualmente. | `m8-evaluation-impl`, `m8-evaluation-review` | pendiente | |

## §15 Integración continua y revisión cruzada

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R84 | §15 CI y revisión | "Configuren pytest y un workflow de GitHub Actions que ejecute las pruebas" | `.github/workflows/ci.yml` ejecuta `ruff` y `pytest` en cada PR sobre Ubuntu y Windows. | `setup-repo-env` | pendiente | |
| R85 | §15 CI y revisión | "No dependan de solicitudes web reales ni de una API LLM para las pruebas" | Toda la suite `pytest` pasa sin red real ni llamadas a APIs/modelos LLM reales usando mocks y fixtures. | `setup-repo-env`, `m1-crawler-review`, `m2-downloader-review`, `m4-llm-review` | pendiente | |
| R86 | §15 CI y revisión | "Incluyan una prueba de integración con una colección local pequeña desde el manifiesto" | Prueba de integración en `tests/` recorre el flujo local completo desde manifiesto `urls.csv`/HTML hasta rankings y métricas. | `integration-e2e-test` | pendiente | |
| R87 | §15 CI y revisión | "el mínimo es ocho PR de implementación revisados y ocho suites de pruebas" | `docs/review_log.md` enlaza ≥ 8 Issues, ≥ 8 PRs de implementación aprobados, revisiones, suites de pruebas, commits integrados y responsables. | `review-log-maintenance` | pendiente | |

## §16 Notebook, entregables y conclusiones requeridas

| ID | Sección | Frase literal corta | Criterio verificable | Módulo/Issue | Estado | Evidencia |
|---|---|---|---|---|---|---|
| R88 | §16 Entregables | "README con instalación, configuración, ejecución y reproducción de experimentos; dependencias y versiones fijadas." | `README.md` cubre instalación, configuración, ejecución y reproducción con comandos verificados; dependencias fijadas en `pyproject.toml`, `uv.lock` y `requirements.txt`. | `setup-repo-env`, `docs-repo-guides` | pendiente | |
| R89 | §16 Entregables | "notebooks/experiments.ipynb ejecutable con código, tablas, gráficos, análisis de errores y conclusiones." | `notebooks/experiments.ipynb` ejecuta de principio a fin invocando `src/books_scraping_ri/` (sin duplicar lógica) y genera tablas y gráficos. | `notebook-experiments` | pendiente | |
| R90 | §16 Entregables | "¿qué se ganó y qué se perdió al extraer selectivamente?" | Informe y notebook responden con evidencia las 5 conclusiones requeridas (extracción selectiva, LLM vs reglas, efecto en ranking, errores hallados por revisión humana y limitaciones). | `report-conclusions` | pendiente | |
| R91 | §16 Entregables | "No presenten resultados ficticios. Si un método falla ... documenten la falla" | Todos los números reportados provienen de ejecuciones reales reproducibles; cualquier falla o recurso ausente se documenta con evidencias e impacto. | `report-conclusions`, `final-delivery-release` | pendiente | |
| R92 | §16 Entregables | "enlace al repositorio, el hash del commit final de main o etiqueta" | Entrega final contiene enlace al repositorio, hash/etiqueta de `main` y copia/captura de datos según instrucciones del profesor. | `final-delivery-release` | pendiente | |
