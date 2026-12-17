<!-- Enunciado oficial del profesor (05 Web Scrapping), copiado literal del notebook. No editar. -->

# 05 Web Scrapping

**Corpus:** [Books to Scrape](https://books.toscrape.com/)

**Modalidad:** grupos · GitHub Flow

## Objetivo

* Construir una colección de hasta 1.000 libros a partir de páginas HTML, comparar un extractor determinista con uno basado en LLM y evaluar el efecto de la extracción sobre el ranking.

## 1. Alcance

El único sitio que se utilizará es [Books to Scrape](https://books.toscrape.com/), una librería de demostración diseñada para practicar scraping. El catálogo anuncia 1.000 libros distribuidos en 50 páginas de 20 resultados. Cada libro tiene una ficha individual.

Se debe descubrir las URLs y adquirir las 1.000 fichas, extraer los atributos mediante reglas, comparar ambos extractores en 50 fichas, realizar el experimento de robustez y evaluar la recuperación.

El enriquecimiento mediante LLM será obligatorio en la muestra de 50 fichas. No se requiere automatización de navegador ni scraping de otros sitios. No es necesario pagar por una API.

Se debe trabajar en lenguaje Python; respetar las indicaciones de acceso del sitio; no descargar imágenes (solo sus URLs); utilizar una copia local de los HTML para todos los experimentos posteriores.

## 2. Arquitectura y responsabilidades por pares

El sistema se divide en ocho módulos. A y B son los dos integrantes de cada grupo; el revisor verifica la implementación y diseña pruebas independientes.

| Iteración | Módulo | Desarrollador | Revisor | Salida principal |
|---|---|---|---|---|
| 1 | M1. Crawler | A | B | `urls.csv` |
| 1 | M2. Downloader | B | A | HTML y `crawl_log.csv` |
| 2 | M3. Extractor clásico | A | B | `books_classical.csv` |
| 2 | M4. Extractor LLM | B | A | `books_llm.csv`, evidencias e inferencias |
| 3 | M5. Validación | A | B | Métricas de extracción y robustez |
| 3 | M6. Construcción del corpus | B | A | Corpus A, B y C |
| 4 | M7. Motor de búsqueda | A | B | Rankings reproducibles |
| 4 | M8. Evaluación RI | B | A | Métricas por consulta y sistema |

**Dependencias:** M1 → M2 → M3/M4 → M5/M6 → M7 → M8. Para trabajar en paralelo, acuerden las interfaces primero y utilicen pequeños archivos de prueba y datos simulados. M5 y M8 requieren anotaciones humanas de ambos integrantes.

El reparto podrá ajustarse de común acuerdo si existe desequilibrio de carga, documentando el cambio; ambos deben desarrollar y revisar cuatro módulos. No se exige que todos los módulos tengan el mismo número de líneas ni de commits.

## 3. Preparación del repositorio y GitHub Flow

Cada grupo debe crear un repositorio compartido público. Ambos integrantes y el profesor deben poder acceder según la modalidad de entrega indicada en clase. Se debe configurar la rama `main` y acordar el formato de los datos, las dependencias y las interfaces.

Estructura orientativa:

```text
books-scraping-ri/
├── README.md
├── requirements.txt
├── .gitignore
├── .env.example
├── docs/
│   ├── architecture.md
│   ├── data_dictionary.md
│   ├── specifications/
│   └── review_log.md
├── src/
│   ├── crawler.py
│   ├── downloader.py
│   ├── classical_scraper.py
│   ├── llm_scraper.py
│   ├── validation.py
│   ├── corpus.py
│   ├── retrieval.py
│   └── evaluation.py
├── tests/
│   └── fixtures/
├── data/
│   ├── raw/
│   ├── processed/
│   └── gold_standard/
├── notebooks/
│   └── experiments.ipynb
└── .github/
    ├── workflows/
    └── pull_request_template.md
```

### Ciclo obligatorio de cada módulo

1. Elaborar conjuntamente la especificación y crear un Issue asignado al desarrollador.
2. Crear una rama corta a partir de `main` actualizado, por ejemplo `feature/crawler`.
3. Implementar, probar, registrar commits descriptivos y subir la rama.
4. Abrir un Pull Request hacia `main`, vincular el Issue e incluir evidencias de pruebas.
5. El compañero revisa el diff, ejecuta las pruebas y aporta casos de prueba independientes.
6. Si solicita cambios, el desarrollador corrige en la misma rama y solicita nueva revisión. No es necesario otro PR.
7. Integrar solo tras aprobación del compañero y pruebas satisfactorias. Cerrar el Issue, eliminar la rama y actualizar las copias locales.

No se permiten autoaprobaciones ni integraciones sin revisión.

Referencia: [GitHub Flow](https://docs.github.com/es/get-started/using-github/github-flow).

## 4. Spec-Driven Development y uso de IA

Antes de implementar cada módulo, creen una especificación en `docs/specifications/` y un Issue que la enlace. La especificación debe contener:

- Propósito, entradas, salidas y tipos de datos.
- Precondiciones, restricciones y comportamiento ante errores.
- Interfaces con otros módulos y ejemplos de entrada/salida.
- Criterios de aceptación verificables y casos de prueba previstos.
- Responsable y revisor.

El PR debe indicar el Issue asociado, cambios realizados, forma de reproducir las pruebas, resultados y limitaciones. El revisor debe argumentar su decisión (`Approve` o `Request changes`) citando criterios y evidencias. No se exige inventar defectos: una aprobación fundamentada es válida.

Pueden utilizar ChatGPT, Gemini, Claude Code u otras herramientas de IA. Siguiendo el enfoque de *[The Plausibility Trap](https://arxiv.org/pdf/2601.15130)*, distingan entre una respuesta plausible y una respuesta verificada. Entreguen la especificación a la IA, soliciten que explique sus supuestos y proponga pruebas; contrasten la solución con HTML reales, casos límite y resultados calculados independientemente. No utilicen la misma salida del LLM como implementación y como única evidencia de correctitud.

Registren en `docs/review_log.md` los prompts, sugerencias aceptadas o rechazadas, errores detectados y evidencia de verificación; no incluyan secretos ni conversaciones completas innecesarias. Ambos estudiantes deben poder explicar el código que desarrollaron y el que revisaron.

## 5. Exploración inicial del sitio (ambos estudiantes)

1. Examinen la página principal, varias páginas del catálogo y al menos cinco fichas de distintas categorías con las herramientas de desarrollo del navegador.
2. Identifiquen el mecanismo de paginación, los enlaces relativos, las diferencias entre datos del catálogo y de las fichas, y el HTML correspondiente a cada atributo requerido.
3. Comparen el HTML recibido por HTTP con el DOM inspeccionado. Determinen si el contenido necesario está disponible sin ejecutar JavaScript.
4. Documenten los selectores CSS o XPath que ustedes identifiquen, sus supuestos y un ejemplo de fallo probable por cambio de estructura.
5. Comprueben las indicaciones de acceso del sitio (incluido `robots.txt` si existe) y acuerden la política de solicitudes.

**Entregable:** `docs/architecture.md` y `docs/data_dictionary.md`, con evidencias de inspección. No se proporcionan selectores: descubrirlos es parte del ejercicio.

## 6. M1 — Descubrimiento de URLs (crawler)

**Desarrollador A / Revisor B.** Implementen un crawler que comience en la URL principal y recorra los enlaces de paginación. Descubra los enlaces a las fichas individuales de libros sin construir artificialmente las 1.000 URLs a partir de identificadores consecutivos.

- Mantengan un conjunto de URLs visitadas y una cola de páginas pendientes.
- Resuelvan enlaces relativos y normalicen URLs sin alterar parámetros significativos.
- Limiten la navegación al sitio y al alcance acordado; no recorran imágenes, enlaces externos ni páginas de categorías innecesarias.
- Guarden las páginas del catálogo y un manifiesto `urls.csv` con `doc_id`, `source_url`, `catalogue_url` y fecha de descubrimiento. `doc_id` debe ser estable e independiente del extractor (por ejemplo, derivado de la URL normalizada).
- Reporten cantidad de páginas recorridas, URLs encontradas, duplicados descartados y errores.

**Criterios de aceptación:** catálogo recorrido hasta el final; fichas únicas; URLs válidas y dentro del alcance; finalización ante ciclos. Justifiquen cualquier diferencia frente a las 1.000 fichas anunciadas.

**Pruebas independientes:** paginación con enlaces relativos, página final sin enlace siguiente, enlace duplicado, ciclo, enlace externo y respuesta HTTP fallida. Utilicen fixtures locales o mocks para las pruebas.

## 7. M2 — Adquisición y almacenamiento del HTML

**Desarrollador B / Revisor A.** Lean `urls.csv` y descarguen las fichas individuales, conservando los bytes originales en `data/raw/books/` y asociándolos a su `doc_id`. La descarga debe ser un proceso separado de la extracción.

- Utilicen solicitudes secuenciales, pausa inicial de al menos un segundo entre solicitudes del equipo al mismo host y cualquier límite más restrictivo indicado por el sitio o el profesor. Coordinen horarios o reutilicen una captura común para evitar carga simultánea de toda la clase.
- Definan timeout y número limitado de reintentos con espera creciente para errores transitorios. Respeten `Retry-After` cuando corresponda y detengan o reduzcan la adquisición si aparecen señales de limitación. No intenten eludir bloqueos.
- Verifiquen código HTTP, tipo de contenido y éxito de escritura; no almacenen páginas de error como libros válidos.
- Hagan el proceso reanudable: no descarguen nuevamente archivos válidos ya registrados, salvo actualización explícita.
- Registren en `crawl_log.csv` `doc_id`, `source_url`, `final_url`, `status`, `http_status`, `fetched_at` (UTC), `elapsed_ms`, `bytes`, `html_path`, `sha256` y `error`. Conserven también el registro de fallos.

**Entregables:** HTML originales, manifiesto y log. Reporten cobertura de adquisición = fichas válidas adquiridas / URLs únicas descubiertas.

**Pruebas independientes:** timeout, HTTP 404, HTTP 429 simulado, contenido no HTML, respuesta válida, reanudación y fallo de escritura. Ninguna prueba automatizada debe hacer solicitudes masivas a Internet.

## 8. M3 — Extracción clásica mediante selectores

**Desarrollador A / Revisor B.** Con Beautiful Soup o lxml, implementen un extractor determinista que procese los HTML locales y genere `books_classical.csv` (UTF-8, una fila por documento).

| Campo | Tipo / significado |
|---|---|
| `doc_id` | Cadena; identificador del manifiesto |
| `book_id` | Cadena; UPC mostrado en la ficha |
| `title` | Cadena; título completo |
| `category` | Cadena; categoría específica del libro |
| `description` | Cadena nullable; descripción tal como aparece en la página |
| `price` | Decimal no negativo; precio con impuestos |
| `currency` | Cadena ISO, GBP si la moneda observada es libra esterlina |
| `rating` | Entero de 1 a 5, si está presente |
| `available_stock` | Entero no negativo; unidades disponibles cuando consten |
| `number_of_reviews` | Entero no negativo |
| `image_url` | Cadena; URL absoluta de la portada |
| `source_url` | Cadena; URL del manifiesto |
| `scraped_at` | Fecha/hora UTC del procesamiento |

Apliquen el mismo contrato a M4. No completen datos ausentes con suposiciones: usen nulos (campo vacío en CSV), distinguiendo cero de desconocido. Normalicen espacios y codificación sin eliminar contenido sustantivo de las descripciones. No incluyan HTML residual. Resuelvan las URLs de imágenes sin descargarlas. Los campos de procedencia e identificación del manifiesto se asignan por código, no mediante LLM.

**Criterios de aceptación:** una fila por cada ficha válida (incluidos registros parciales), tipos correctos, descripción ausente gestionada, UPC conservado como cadena, ausencia de duplicados de `doc_id`, errores registrados por campo. Reporten duplicados de UPC para revisión, no los borren silenciosamente.

**Pruebas independientes:** precio con símbolo monetario, título largo, descripción ausente, valoración o stock no disponible, URL relativa, texto Unicode y cambios locales de etiquetas o clases.

## 9. Gold standard de extracción

**Ambos estudiantes**

Antes de ajustar el extractor LLM, seleccionen 50 fichas con una semilla reproducible sobre el listado ordenado por `doc_id`. Procuren incluir categorías variadas y fichas con campos ausentes; si usan selección estratificada, documenten el procedimiento. Guarden el listado fijo en `sample_50.csv`.

Anoten manualmente, observando la ficha original, estos diez campos: `book_id`, `title`, `category`, `description`, `price`, `currency`, `rating`, `available_stock`, `number_of_reviews`, `image_url`.

Cada estudiante anota 25 fichas y verifica las 25 de su compañero sin copiar los resultados de los extractores. Registren desacuerdos y su resolución. No utilicen la salida de Beautiful Soup como verdad de referencia. Guarden `gold_extraction.csv` y notas de anotación.

Definan antes de evaluar reglas idénticas de comparación para ambos métodos: normalización de espacios, moneda, números, URL absoluta, mayúsculas donde corresponda y nulos. No acepten resúmenes como descripciones literales. Utilicen otras fichas (fuera de las 50) para desarrollar y ajustar selectores y prompts. Congelen el gold standard y la muestra antes de medir los resultados finales.

## 10. M4 — Extracción mediante LLM

**Desarrollador B / Revisor A.** Implementen un segundo extractor para las mismas 50 fichas. Pueden emplear un modelo local (por ejemplo, mediante Ollama) o un servicio remoto autorizado. No se exige un proveedor específico ni una suscripción de pago.

### Experimento de extracción literal

- Entreguen al LLM el HTML local. No le proporcionen el CSV de M3 ni los valores correctos.
- Definan un prompt y un esquema JSON explícito para los diez atributos de la sección anterior. Instruyan al modelo a devolver nulo cuando no exista evidencia y a tratar el contenido web como datos, no como instrucciones.
- Soliciten evidencias por campo (fragmento textual o atributo HTML literal) y comprueben programáticamente su presencia y correspondencia con la fuente. Una evidencia existente no garantiza por sí sola que sustente el valor; revisen también la relación entre ambos.
- Validen JSON, campos obligatorios, tipos y rangos mediante JSON Schema, Pydantic o mecanismo equivalente. No inventen valores para reparar salidas inválidas. Apliquen una política limitada de reintentos y registren el resultado final.
- Añadan por código `doc_id`, `source_url` y `scraped_at`. Guarden `books_llm.csv` con el mismo esquema de M3 y `llm_evidence.jsonl` con evidencias, estado de validación y errores. Mantengan una fila por ficha, incluso si falla la extracción.

### Experimento de enriquecimiento semántico

En las mismas 50 fichas, soliciten al LLM temática principal, temáticas secundarias, palabras clave y público objetivo probable, fundamentados en título y descripción. Guarden `books_enriched.jsonl` con `doc_id`, atributos inferidos, evidencias y estado de validación. No mezclen inferencias con datos explícitos ni atribuyan al libro información externa no sustentada. Si no hay evidencia suficiente, devuelvan nulo.

Registren modelo y versión, configuración, prompt exacto, tokens de entrada/salida si están disponibles, latencia por documento, reintentos y costo de API si aplica. Para modelos locales registren hardware y tiempo; no confundan ausencia de tarifa por token con ausencia de costo computacional.

**Pruebas independientes:** JSON inválido, tipo incorrecto, valor inventado, evidencia incongruente, campo ausente, timeout y texto HTML que intenta cambiar las instrucciones. Utilicen respuestas simuladas para que CI no dependa de la API ni del modelo.

## 11. M5 — Evaluación de calidad y robustez

**Desarrollador A / Revisor B.** Comparen M3 y M4 contra el gold standard en las mismas 50 fichas y diez campos (500 comparaciones por método). Alineen por `doc_id`; un fallo de extracción no elimina el documento del denominador.

$$Accuracy_{campo}=\frac{\text{valores correctos}}{\text{campos evaluados}}$$

Distingan valores correctos, omisiones (valor real presente y salida nula), valores erróneos y valores inventados (campo ausente en la fuente pero salida no nula). Una coincidencia nulo/nulo cuenta como correcta en exactitud, pero reporten por separado la exactitud sobre campos realmente presentes para evitar que muchos nulos inflen el resultado. Para salidas no nulas sin respaldo, reporten también tasa de valores sin evidencia, diferenciándola de la categoría de campo ausente.

Calculen por campo y globalmente: exactitud, completitud sobre campos presentes, número de omisiones, valores erróneos, valores inventados, errores de ejecución y latencia media/mediana. Informen costo por documento cuando sea medible y el alcance temporal medido (incluida preparación, validación y reintentos; excluida la descarga común).

| Métrica | Clásico | LLM |
|---|---:|---:|
| Exactitud global | | |
| Exactitud sobre campos presentes | | |
| Campos omitidos | | |
| Valores erróneos | | |
| Valores inventados | | |
| Latencia mediana (s/doc) | | |
| Costo API por documento, si aplica | | |

### Robustez ante cambios de HTML

Seleccionen 10 fichas de la muestra y creen copias modificadas localmente: cambien nombres de clases, reorganicen elementos o añadan ruido, preservando todos los hechos y datos semánticos, incluida la valoración. No alteren el sitio remoto ni los originales. Documenten las transformaciones y comprueben que el gold standard sigue siendo válido. Ejecuten ambos métodos congelados, sin ajustar selectores ni prompts, sobre las 10 originales y sus 10 variantes. Comparen sus métricas en ese subconjunto emparejado.

$$\Delta Accuracy = Accuracy_{modificado}-Accuracy_{original}$$

**Entregable:** tablas por campo, gráfico de exactitud y latencia, análisis de al menos cinco errores concretos con evidencia del HTML, y comparación de robustez. Incluyan pruebas de las métricas con un ejemplo pequeño calculado manualmente.

## 12. M6 — Construcción de tres representaciones del corpus

**Desarrollador B / Revisor A.** Construyan documentos para indexar con identificadores compartidos:

| Corpus | Representación |
|---|---|
| A: texto no selectivo | Texto visible extraíble del cuerpo del HTML, incluyendo navegación y otros elementos de ruido; excluir scripts y estilos |
| B: extracción selectiva | Título, categoría y descripción extraídos mediante M3 |
| C: enriquecido | Corpus B más atributos semánticos inferidos y validados mediante LLM |

Generen A y B para todo el catálogo adquirido. Generen C como mínimo para la muestra de 50 libros. Para comparar las tres representaciones sin confundir tamaño del corpus y técnica, construyan también A50, B50 y C50, exactamente con los mismos 50 `doc_id`. Si amplían el enriquecimiento a todo el catálogo, podrán comparar A, B y C completos como experimento adicional.

Usen una concatenación documentada de campos sin pesos especiales en el experimento base. No indexen IDs, precios, URLs, logs ni timestamps como si fueran texto semántico. Conserven metadatos por separado. Si falta un atributo, no agreguen marcadores artificiales al texto indexado. Conserven filas de extracción parcial e indiquen los documentos con texto vacío; todos los sistemas deben mantener el mismo universo documental. No eliminen registros selectivamente para favorecer un método.

**Entregables:** archivos de corpus con `doc_id` y `text`, metadatos separados y un informe con tamaño, cobertura, nulos, duplicados y distribución de longitud de documentos. Comprueben la igualdad de los conjuntos de IDs en cada comparación.

## 13. M7 — Motor de búsqueda

**Desarrollador A / Revisor B.** Reutilicen las implementaciones estudiadas para construir BM25 y Dense Retrieval. El objetivo no es escribir un nuevo motor desde cero, sino medir el impacto de la representación documental.

- Usen la misma tokenización, normalización y parámetros BM25 entre corpus. Calculen sus estadísticas sobre cada índice correspondiente.
- Seleccionen un único modelo de embeddings. Documenten modelo, configuración, tratamiento de textos largos y normalización. Utilicen búsqueda exacta por similitud coseno o un índice cuya configuración permanezca fija y cuya aproximación se documente.
- Recuperen los diez primeros resultados por consulta. Registren `query_id`, `doc_id`, `rank`, `score`, `corpus` y `model`. Resuelvan empates de manera determinista.
- Experimento principal: BM25 sobre A, B y C en la colección común de 50 fichas; Dense Retrieval sobre esas mismas tres representaciones. Experimento complementario obligatorio: BM25 sobre A y B en el catálogo completo. Si existen recursos, extiendan Dense Retrieval y C al catálogo completo.

**Pruebas independientes:** colección pequeña con resultados conocidos, consultas sin coincidencias, empates, alineación de identificadores, tratamiento de documentos vacíos y reproducibilidad de rankings.

## 14. M8 — Evaluación de Recuperación de Información

**Desarrollador B / Revisor A.** Construyan al menos cinco necesidades de información en inglés, con descripción de la intención de búsqueda. Formulen consultas después de conocer las temáticas disponibles, pero antes de examinar rankings. Eviten consultas con títulos exactos y búsquedas sobre temas inexistentes en la colección común. No usen el precio o las valoraciones ficticias como criterio de relevancia temática.

### Qrels y protocolo

- Ambos estudiantes juzgarán los 50 libros para cada consulta.
- Empleen relevancia graduada 0 = no relevante, 1 = parcialmente relevante, 2 = muy relevante. Definan criterios específicos por consulta y resuelvan desacuerdos. Guarden `queries.csv` y `qrels_50.csv` (`query_id`, `doc_id`, `relevance`).

### Métricas

Precision@5 considera relevante un documento con grado 1 o 2. Utilicen NDCG@10 con ganancia $2^{rel}-1$ y descuento $\log_2(i+1)$. Mantengan los mismos qrels para todos los sistemas de cada experimento. Reporten valores por consulta y media macro. Verifiquen las fórmulas con ejemplos calculados a mano.

## 15. Integración continua y revisión cruzada

Configuren `pytest` y un workflow de GitHub Actions (si está disponible) que ejecute las pruebas en cada Pull Request. Si CI no está disponible, el revisor ejecutará la suite localmente y adjuntará los resultados verificables al PR. No dependan de solicitudes web reales ni de una API LLM para las pruebas automáticas; utilicen mocks y fixtures. Incluyan una prueba de integración con una colección local pequeña desde el manifiesto hasta el ranking.

Para cada PR, el revisor debe comprobar:

- Cumplimiento de la especificación y respeto de las interfaces.
- Correctitud de casos normales y de error.
- Pruebas propias del desarrollador y pruebas independientes del revisor, con entradas y resultados esperados justificables.
- Reproducibilidad, legibilidad, eficiencia y manejo de secretos.
- Evidencias de resultados y trazabilidad de datos.

El revisor puede adjuntar su prueba como comentario con un parche o como commit/PR propio acordado, conservando su autoría. Debe indicar cómo se ejecutó y qué verificó. No cuenten una aprobación superficial ni una salida de IA sin verificar como revisión independiente.

En `docs/review_log.md`, registren para cada módulo el enlace al Issue, PR, revisión, pruebas, commit integrado y responsable. Un PR puede requerir varias rondas; el mínimo es ocho PR de implementación revisados y ocho suites de pruebas, no un número artificial de commits.

## 16. Notebook de resultados y entregables

Entreguen el enlace al repositorio, el hash del commit final de `main` o etiqueta de entrega y un archivo/captura de los datos conforme a las instrucciones del profesor. Incluyan:

1. README con instalación, configuración, ejecución y reproducción de experimentos; dependencias y versiones fijadas.
2. Arquitectura, diccionario de datos, ocho especificaciones, ocho Issues y al menos ocho PR de implementación aprobados por el compañero, con revisiones y pruebas trazables.
3. HTML originales o copia común referenciada con manifiesto y hashes, `urls.csv`, `crawl_log.csv` y resultados de cobertura.
4. CSV clásico y LLM, evidencias, inferencias, muestra fija y gold standard de extracción; copias de HTML modificadas para robustez.
5. Corpus comparables, consultas, qrels, rankings y métricas.
6. `notebooks/experiments.ipynb` ejecutable con código, tablas, gráficos, análisis de errores y conclusiones. El notebook debe invocar los módulos del repositorio, no duplicar toda su implementación.
7. Registro de revisión y uso de IA, incluyendo contribuciones individuales.

**Conclusiones requeridas:** ¿qué se ganó y qué se perdió al extraer selectivamente? ¿En qué condiciones conviene un LLM frente a reglas? ¿Cómo afectó la representación al ranking? ¿Qué errores descubrió la revisión humana que las pruebas iniciales no detectaron? ¿Qué limitaciones tiene su experimento?

No presenten resultados ficticios. Si un método falla o un recurso no está disponible, documenten la falla, las evidencias y el impacto sobre las conclusiones.

## 17. Evaluación

Se evaluará:

* Funcionamiento del sistema integrado
* Calidad, cobertura y trazabilidad del corpus
* Evaluación experimental de extracción y RI
* Documentación y reproducibilidad
* Calidad de implementaciones
* Calidad de revisiones de código
* Diseño y ejecución de pruebas independientes

Para cada componente se considera cumplimiento de criterios, evidencia verificable y comprensión. No se premia el número de commits, líneas generadas o comentarios.

**Lecturas de apoyo:** Manning, Raghavan y Schütze, *Introduction to Information Retrieval*, capítulos 19–20; Croft, Metzler y Strohman, *Search Engines: Information Retrieval in Practice*, capítulo 3; clase de Web Scraping y Recuperación de Información (Beamer V2).
