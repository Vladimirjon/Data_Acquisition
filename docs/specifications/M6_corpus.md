# Especificación — M6: Construcción de corpus

- **Módulo:** `M6`
- **Issue vinculado:** [#22](https://github.com/Vladimirjon/Data_Acquisition/issues/22)
- **Responsable (Desarrollador):** `B (Almejandro04)`
- **Revisor:** `A (Vladimirjon)`
- **Requisitos cubiertos:** R9, R13, R15, R17, R18, R30, R68–R73, R85.

## 1. Propósito

Construir dos representaciones del catálogo completo y tres de la misma muestra de 50
libros, con identidades compartidas y metadatos separados, para comparar las técnicas de
recuperación de M7 sin confundir tamaño y representación. M6 no descarga, extrae nuevos
atributos, consulta modelos, modifica salidas previas ni indexa. Se ajusta al
[enunciado §12](../enunciado.md) y al [diccionario §6](../data_dictionary.md).

## 2. Entradas, salidas y tipos de datos

### Entradas

- `data/processed/urls.csv`, `crawl_log.csv` y `data/raw/books/<doc_id>.html`: manifiesto,
  trazabilidad y capturas locales de M2 según diccionario §§1–2. El universo completo son
  las capturas vigentes verificadas por M2, no las filas completas de M3 ni los archivos
  encontrados por glob. Se valida tamaño, SHA-256 y UTF-8 estricto de los bytes utilizados.
- `data/gold_standard/sample_50.csv`: exactamente 50 IDs distintos de ese universo, con
  URL coincidente con M2 y 25 anotadores A/25 B. No leer ni modificar valores del Gold.
- `data/processed/books_classical.csv`: esquema de 13 columnas (§3), tipos CSV como
  cadenas, uso de título, categoría, descripción y metadatos. Nulo es cadena vacía;
  conservar cero y valores literales no vacíos (no interpretar `N/A` o `null` como nulos).
- `data/processed/books_enriched.jsonl` (§4.2): 14 claves, estados y evidencias producidos
  por M4 congelado; verificar la huella de este artefacto contra
  `data/processed/llm_run_report.json` (§4.3). No usar las extracciones literales del LLM.

### Salidas

Todas en `data/processed/`, UTF-8 sin BOM, LF, orden ascendente por `doc_id`. JSONL con
una línea y dos claves por documento, `doc_id: str`, `text: str` (nunca null). El texto
vacío se serializa como `""`. Se generan:

| Archivo | Universo / contenido |
|---|---|
| `corpus_a.jsonl` | Capturas vigentes M2, cuerpo visible no selectivo |
| `corpus_b.jsonl` | Mismo universo, concatenación selectiva M3 |
| `corpus_a50.jsonl` | Subconjunto literal de A, los mismos 50 IDs de la muestra |
| `corpus_b50.jsonl` | Subconjunto literal de B, los mismos 50 IDs de la muestra |
| `corpus_c50.jsonl` | B50 más inferencias retenidas y respaldadas de M4 |
| `corpus_metadata.csv` | Una fila por ID del catálogo, columnas exactas: doc_id, price, currency, rating, available_stock, number_of_reviews, image_url, source_url |
| `corpus_report.json` | Cobertura, nulos, textos vacíos, duplicados, longitudes y controles de identidad |

El reporte incluye el tamaño de cada universo (manifiesto, capturas, muestra), cobertura
de captura respecto al manifiesto, conteos por corpus, bytes de cada archivo de corpus,
cobertura e IDs comparados, textos vacíos y duplicados de texto (número de filas excedentes
sobre un representante por texto idéntico, incluyendo vacío; no se quita ninguna), duplicados
de ID (0 tras validar), distribución de longitudes en palabras separadas por espacios
(mínimo, máximo, media, mediana, conteos en intervalos 0, 1–100, 101–500, >500), nulos por
atributo textual y de metadatos de M3 y por atributo semántico M4, conteos de estados M4, y
cantidad de filas C50 que copian B50 sin atributos retenidos. Incluir SHA-256 de los seis
artefactos generados (los cinco corpus y metadatos), para reconocer una corrida incompleta.
Sin fecha de ejecución ni rutas locales; con los mismos datos, los siete archivos son idénticos.

## 3. Precondiciones, restricciones y comportamiento ante errores

- Publicar esta especificación sola en el primer commit y enlazarla en el Issue #22 antes
  de escribir código. M3 y M4 deben estar integrados para la corrida real; M5 puede avanzar
  en paralelo. No leer datos de evaluación ni rankings, no usar red ni Ollama.
- Reusar `downloader.load_current_captures` y el contrato M2. Una captura registrada
  como vigente que falta o no pasa verificación es error de integridad; nunca se reduce
  silenciosamente un universo ya capturado. Una URL nunca capturada no entra al corpus
  y queda reflejada en cobertura. Revalidar tamaño y huella de los bytes leídos para A.
- **A/A50:** extraer texto del `body` con el parser HTML ya instalado, sin atributos como
  href/src/alt. Excluir script, style, noscript, template, elementos con atributo HTML
  hidden o texto con estilo en línea display:none/visibility:hidden. No ejecutar CSS ni
  JS (aproximación explícita a visibilidad). Mantener navegación, botones y ruido visible.
  Excluir únicamente valores de metadatos explícitamente prohibidos por R72 y #22:
  nodos `.price_color` y filas de tablas cuya cabecera identifica UPC, ID del libro,
  precio con/sin impuestos, impuesto, URL o fecha de captura. No eliminar números
  legítimos de la prosa ni el texto humano de enlaces, ni seleccionar título/descripción
  para A; las disponibilidades visibles y otros ruidos del sitio permanecen. No anexar
  ningún ID, precio, URL, log o timestamp. Ningún original se altera.
- **B/B50:** concatenar solo título, categoría y descripción de M3, en ese orden, ninguno
  con peso especial ni nombre de campo; quitar exclusivamente un marcador final
  `...more` de la descripción (elipsis en prosa no se retira), igual que diccionario §9.
  No añadir marcador para faltantes; no deduplicar palabras o campos.
- **C50:** texto B50 seguido de componentes no vacíos `primary_topic`,
  `secondary_topics`, `keywords`, `target_audience` en ese orden, preservando el orden
  de cada lista y repeticiones. Incluir solo atributos que M4 retuvo con estado
  `valid` o `partial` y cuyo mapa de evidencias satisface §4.2 (correspondencia de
  valores y orden, cita no vacía y campo origen permitido); no se reevalúa la semántica,
  ni se agrega la cita. `invalid` y `error` producen exactamente B50. Sin inferencias
  retenidas, copiar B50 aun si está vacío. No descartar ni reparar valores semánticos.
- Normalizar cada componente con división por espacios Unicode y unión por un espacio
  ASCII; no aplicar minúsculas, stemming, stopwords, normalización de puntuación ni
  tokenización de recuperación (pertenecen a M7). El parser decodifica entidades HTML.
- Metadatos originales M3 sin reinterpretar números (0 no es nulo); `source_url` del
  manifiesto M2 y comprobación de congruencia con M3. Si una captura válida carece de
  fila M3, mantener B vacío y los metadatos faltantes como `""`, excepto source_url;
  contar la fila ausente. Si falta una fila M4 de la muestra, rechazar artefacto
  incompleto, sin descartar la ficha. Estados explícitos de fallo sí se incluyen.
- Las filas M3 duplicadas/ajenas al universo y las filas M4 duplicadas o fuera de la
  muestra son errores. Validar estructura, IDs, URLs, estado, tipos semánticos y
  evidencias antes de publicar. No depender de red, no ajustar M3/M4 ni modificar sus
  resultados. Sin dependencias nuevas.
- Entradas faltantes, ilegibles, inválidas o alteradas: error de entrada, código 2, no
  publicar. Escribir primero los siete archivos en un directorio temporal seguro del
  mismo volumen y luego reemplazar los destinos individualmente; publicar reporte al
  final. Fallo de escritura: código 1, no declarar la corrida correcta; el reporte y
  sus huellas permiten detectar mezcla de archivos. No mostrar excepciones ni rutas
  personales. Éxito: código 0 y resumen JSON.

## 4. Interfaces con otros módulos

En `src/books_scraping_ri/corpus.py`:

```python
def extract_visible_text(html: str) -> str: ...
def build_selective_text(row: dict[str, str]) -> str: ...
def build_enriched_text(base: str, row: dict) -> str: ...
def build_corpora(project_root: Path) -> dict: ...
def main(argv: list[str] | None = None) -> int: ...
```

Las tres primeras funciones son puras. La última expone el comando sin red:
`uv run --frozen python -m books_scraping_ri.corpus --project-root .`
(`--project-root` opcional, directorio actual por defecto). M7 lee exclusivamente los
cinco JSONL y usa los IDs compartidos; metadatos permanecen en CSV.

## 5. Ejemplos de entrada y salida

Para una ficha ficticia, cuerpo
`<body><nav>Home</nav><script>ignore()</script><h1>Atlas 2025</h1><p class="price_color">£2.10</p><p>Maps &amp; stories</p></body>`
produce A `Home Atlas 2025 Maps & stories`. M3 con title `Atlas 2025`, category `Travel`,
description `Maps & stories ...more`, price `2.10`, currency `GBP`, number_of_reviews `0`
produce B `Atlas 2025 Travel Maps & stories`; esos tres metadatos solo en CSV. Si M4
`partial` retiene `primary_topic=maps`, `keywords=["stories"]` con evidencia de la
descripción, C50 es `Atlas 2025 Travel Maps & stories maps stories`. Si M4 es
`invalid`/ `error`, C50 es exactamente B50. Con título, categoría y descripción vacíos,
B50 es `""`, nunca un marcador; sigue en el índice de IDs.

## 6. Criterios de aceptación verificables

- [ ] Commit inicial solo de especificación enlazado en #22 antes del código.
- [ ] Cinco corpus, CSV de metadatos y reporte generado por comando local reproducible
  conforme §§2–3. Dos corridas consecutivas producen iguales huellas.
- [ ] A y B cubren toda captura válida y A50/B50/C50 exactamente los mismos 50 `doc_id`,
  con A50/B50 idénticos al subconjunto y sin borrar vacíos o datos parciales.
- [ ] A sin scripts/estilos/noscript ni metadatos prohibidos en nodos conocidos; B sin
  marcadores, C solo atributos retenidos de M4; los metadatos no se añaden al texto.
- [ ] Reporte de tamaño, cobertura, nulos, vacíos, duplicados y longitudes; controles de
  identidad e integridad; entrada inválida no publica una salida nueva.
- [ ] Pruebas propias y `tests/test_reviewer_m6.py` independiente de A, sin red ni LLM;
  CI verde, aprobación de A y fila M6 en `docs/review_log.md`.
- [ ] `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .` y
  `uv run --frozen pytest -q` pasan.

## 7. Casos de prueba previstos

### Pruebas propias del desarrollador

- Mini HTML con navegación, etiquetas excluidas, atributos, entidades, precios y UPC,
  texto visible con números y nombres de enlaces; verificar texto exacto.
- B con campos vacíos, N/A, 0, espacios Unicode, descripción con marcador final y
  elipsis legítima. C con listas en orden, estados valid/partial e invalid/error,
  evidencia inválida, valores repetidos y B vacío.
- Fixture de universo común que conserve documentos vacíos y filas M3 ausentes;
  CSV conserva cero y nulos y no infiltra metadatos en textos. A50/B50 son subconjuntos.
- Captura alterada, duplicados, fila de muestra ausente/ajena, M4 incompleto, tipos o
  esquemas inválidos: no escribir. Huella incorrecta y relectura de bytes detectadas.
- Conteos y estadísticos exactos en corpus pequeño (incluido vacío/duplicado);
  dos corridas idénticas y sin red.

### Pruebas independientes previstas para el revisor

- Ejemplo pequeño propio de A contra reglas de transformación de §12 (A visible no
  selectivo, B concatenación, C conserva B en fallos, metadatos aparte).
- Verificar conjuntos, conservación de documentos vacíos, nulos/cero, texto duplicado,
  orden de atributos, métricas del reporte y determinismo; errores de entrada sin
  mutar fuentes, sin red ni LLM.\n