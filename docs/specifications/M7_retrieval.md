# Especificación - M7: Motor de búsqueda (BM25 y Dense Retrieval)

- **Módulo:** `M7`
- **Issue vinculado:** [#28](https://github.com/Vladimirjon/Data_Acquisition/issues/28)
- **Responsable (Desarrollador):** `A (Vladimirjon)`
- **Revisor:** `B (Almejandro04)`
- **Requisitos cubiertos (`REQUISITOS.md`):** `R13, R15, R17, R18, R30, R74–R78, R85`

## 1. Propósito

Ordenar los libros de cada corpus de M6 para cada consulta, con BM25 y con Dense Retrieval, y entregar a M8 rankings reproducibles. Solo cambia la representación documental: tokenización, parámetros y modelo son los mismos en todos los corpus.

## 2. Entradas, salidas y tipos de datos

### Entradas

- `data/processed/corpus_{a,b,a50,b50,c50}.jsonl` ([diccionario §6](../data_dictionary.md#6-representaciones-del-corpus-m6)): `doc_id` y `text`, que puede ser `""`.
- `data/gold_standard/queries.csv` ([diccionario §7.1](../data_dictionary.md#7-consultas-qrels-y-rankings-m7-y-m8)): se busca con `query_text`. `information_need` no se usa.

### Salidas

`data/processed/rankings_<model>_<corpus>.csv`, en UTF-8 sin BOM y LF, con `query_id,doc_id,rank,score,corpus,model` ([diccionario §7.3](../data_dictionary.md#7-consultas-qrels-y-rankings-m7-y-m8)). Las consultas van en el orden de `queries.csv` y los resultados por `rank`. `score` lleva siempre seis decimales. No hay nulos.

| `--model` | Corpus (`corpus` en el CSV) | Archivos |
|---|---|---|
| `bm25` | `A50`, `B50`, `C50`, `A_full`, `B_full` | `rankings_bm25_{a50,b50,c50,a_full,b_full}.csv` |
| `dense` | `A50`, `B50`, `C50` | `rankings_dense_{a50,b50,c50}.csv` |

Dense y C sobre el catálogo completo son opcionales en el enunciado y quedan fuera.

## 3. Precondiciones, restricciones y comportamiento ante errores

### Decisiones de diseño

| Tema | Decisión | Motivo |
|---|---|---|
| Implementación BM25 | `BM25Okapi` de `rank-bm25==0.2.2`, un índice por corpus | El enunciado pide reutilizar una implementación. |
| Parámetros | `k1=1.5`, `b=0.75`, `epsilon=0.25`, los valores por defecto de la biblioteca | Ajustarlos exigiría mirar los qrels con los que se evalúa. |
| Tokenización | NFKC, `casefold`, secuencias de letras y números Unicode, sin palabras vacías y sin stemming | Ver «Tokenización». |
| Modelo de embeddings | `sentence-transformers/multi-qa-MiniLM-L6-cos-v1`, revisión `b207367332321f8e44f96e224ef15bc607f4dbf0`, 384 dimensiones | Entrenado para búsqueda con pares de pregunta y respuesta en inglés. Es gratis, corre en CPU y sus pesos ocupan unos 91 MB ([ficha del modelo](https://huggingface.co/sentence-transformers/multi-qa-MiniLM-L6-cos-v1)). |
| Textos largos | Ventanas de hasta 250 tokens; el documento recibe la similitud de su mejor ventana | Ver «Textos largos». |
| Búsqueda densa | Exacta, por similitud coseno contra todas las ventanas | Con 50 documentos no hace falta un índice aproximado. |
| Resultados sin evidencia | No se devuelven | Ver «Qué documentos entran en el ranking». |

La alternativa `all-MiniLM-L6-v2` tiene el mismo tamaño y licencia Apache 2.0 declarada, pero es de propósito general. La ficha del modelo elegido no declara licencia; aquí solo se usa en local y no se redistribuye.

### Tokenización

La misma función procesa documentos y consultas de todos los corpus. Un apóstrofo, un guion o un guion bajo separan tokens: `author's` da `author` y `s`.

Se quitan las 33 palabras vacías por defecto de Lucene para inglés ([`EnglishAnalyzer`](https://github.com/apache/lucene/blob/main/lucene/analysis/common/src/java/org/apache/lucene/analysis/en/EnglishAnalyzer.java)), copiadas como constante. `BM25Okapi` asigna un peso positivo (`epsilon` por el IDF medio) a los términos presentes en más de la mitad de los documentos, así que palabras como `the` sumarían puntos sin aportar contenido.

Sin stemming, `book` y `books` son términos distintos. Es una limitación conocida que afecta por igual a todos los corpus y evita otra dependencia.

### Textos largos

La ficha del modelo indica que se entrenó con textos de hasta 250 tokens y que trunca a partir de 512. En las 950 fichas fuera de la muestra, contando palabras y signos (una aproximación: el modelo parte además las palabras raras en varios tokens):

| Texto | Mediana | Percentil 95 | Más de 250 | Más de 510 |
|---|---:|---:|---:|---:|
| Texto visible del `<body>` (aproxima A) | 481 | 713 | 98,3 % | 37,7 % |
| Descripción (parte principal de B) | 275,5 | 500 | 61,8 % | 4,5 % |

Truncar a 250 descartaría texto en casi todos los documentos de A. En C50 el enriquecimiento va al final, así que truncar podría borrar justo la diferencia con B50.

Por eso el texto se divide en ventanas consecutivas, sin solape y sin cortar palabras, de hasta 248 tokens más los dos especiales del modelo. El puntaje es el coseno máximo entre la consulta y las ventanas. Límites conocidos: una frase puede quedar repartida entre dos ventanas, un documento largo tiene más oportunidades de coincidir y una sola palabra de más de 248 tokens se trunca. Los tokens se cuentan con el tokenizador del modelo, sin los especiales, y `max_seq_length` se fija en 250.

### Qué documentos entran en el ranking

- **BM25:** solo documentos que comparten al menos un token con la consulta. Se mira la coincidencia y no `score > 0`, porque `BM25Okapi` da IDF 0 a un término presente en exactamente la mitad de los documentos. En colecciones mínimas, donde el IDF medio es negativo, el puntaje también puede ser negativo; el documento entra igual si hay coincidencia.
- **Dense:** todos los documentos con texto. Siempre hay un vecino más cercano, aunque la consulta sea ajena a la colección.
- **Documentos vacíos** (`""`, solo espacios o, en BM25, sin tokens): siguen contando en el tamaño del índice BM25, pero nunca aparecen en un ranking.
- Cada consulta devuelve entre 0 y 10 filas. Rellenar hasta 10 con documentos sin coincidencias los ordenaría por `doc_id`, y M8 podría premiar aciertos casuales.

Una consulta sin resultados no deja filas en el CSV. **M8 debe tomar la lista de consultas de `queries.csv` y puntuar con 0 las que falten.**

El diccionario §7.3 recoge esta regla y `tests/fixtures/artifacts/rankings_bm25_b50.csv` es la salida de `rank_bm25` sobre los fixtures `corpus_b50.jsonl` y `queries.csv`.

### Orden y reproducibilidad

- El puntaje se redondea a seis decimales y después se ordena por `(-score, doc_id)`. Así el CSV muestra el mismo valor que decidió el orden y se reduce el efecto del ruido de coma flotante en los empates. Un cero negativo se guarda como `0.000000`.
- El orden de las líneas del corpus no altera el resultado. Los documentos se procesan por `doc_id`, porque la composición de cada lote cambia los vectores en torno a 1e-7.
- Dense corre en CPU con la revisión fijada. Se exige que dos corridas en el mismo equipo y entorno den archivos idénticos; entre equipos distintos no se garantiza el último decimal.

### Errores

| Situación | Resultado |
|---|---|
| Corpus o consultas ausentes, ilegibles, vacíos, con claves o columnas distintas, `text` no textual, `doc_id` o `query_id` vacío o duplicado, `doc_id` con espacios o saltos de línea, o `query_id` sin el formato `Q1`, `Q2`… | `invalid_input`, código 2 |
| `query_text` vacío o solo con espacios, o `model` distinto de `bm25` y `dense` | `invalid_input`, código 2 |
| `A50`, `B50` y `C50` no tienen los mismos `doc_id`, o `A_full` y `B_full` tampoco, o el catálogo no contiene la muestra (en `bm25`, que lee ambos) | `misaligned_corpora`, código 2 |
| Falta el grupo `dense` o el modelo no se puede cargar | `model_unavailable`, código 2 |
| El modelo falla al codificar, o devuelve un vector nulo, no finito, de otra dimensión o en distinta cantidad que los textos | `invalid_embedding`, código 2 |
| Fallo al escribir | `write_error`, código 1 |

- La causa se imprime en la salida estándar como `{"error": "<causa>"}`, igual que en M5 y M6, sin rutas ni contenido de los archivos.
- Todas las entradas se validan y todos los rankings se calculan antes de escribir. Con código 2 no se escribe nada.
- Cada CSV se escribe con un temporal en el mismo directorio y `os.replace`. Si uno falla, conserva su versión anterior.
- Las consultas con menos de 10 resultados se informan en la salida de error y no son un fallo.
- Un corpus cuyos textos están todos vacíos es válido y no devuelve resultados.
- `run` no exige cinco consultas ni revisa `information_need`: eso se comprueba al congelar `queries.csv` (#30).

El módulo no hace solicitudes al sitio. La primera corrida de `dense` descarga el modelo de Hugging Face; las siguientes usan la copia local. El modelo es público y se pide sin el token de Hugging Face que pueda haber en el equipo. Las pruebas no instalan el grupo `dense` ni descargan nada.

Los rankings reales se generan solo con `queries.csv` y `qrels_50.csv` ya congelados en `main` (#30). Después no se cambian parámetros, modelo ni tokenización.

## 4. Interfaces con otros módulos

Firmas públicas en `src/books_scraping_ri/retrieval.py`:

```python
class Encoder(Protocol):
    def count_tokens(self, text: str) -> int: ...
    def encode_queries(self, texts: list[str]) -> list[list[float]]: ...
    def encode_documents(self, texts: list[str]) -> list[list[float]]: ...

tokenize(text: str) -> list[str]
split_text(text: str, count_tokens: Callable[[str], int], limit: int = 248) -> list[str]
rank_bm25(documents: dict[str, str], queries: dict[str, str]) -> dict[str, list[tuple[str, float]]]
rank_dense(documents: dict[str, str], queries: dict[str, str], encoder: Encoder) -> dict[str, list[tuple[str, float]]]
run(project_root: Path, model: str, encoder: Encoder | None = None) -> int
```

- `documents` es `doc_id → text` y `queries` es `query_id → query_text`. Cada ranking es una lista `(doc_id, score)` ya ordenada, con un máximo de 10 elementos. Toda consulta tiene su entrada, aunque sea `[]`.
- `Encoder` permite probar Dense con vectores fijos. Los vectores no necesitan llegar normalizados; un vector nulo, no finito o de otra dimensión, o una cantidad de vectores distinta de la de textos, lanza `ValueError`.
- `run` devuelve el código de salida. Sin `encoder`, `dense` carga el modelo real, y `sentence_transformers` se importa solo en ese momento.
- Comando, desde la raíz: `uv run --frozen python -m books_scraping_ri.retrieval --model bm25`. Para `dense`: `uv run --frozen --group dense python -m books_scraping_ri.retrieval --model dense`.

## 5. Ejemplos de entrada y salida

Colección: `d1` = `red dragon`, `d2` = `red car`, `d3` = `""`, `d4` = `blue sea`, `d5` = `green hill`, `d6` = `blue car`.

| Consulta | Ranking BM25 | Qué muestra |
|---|---|---|
| `red dragon` | `d1` 1.731257, `d2` 0.539254 | Orden conocido; `d3` no aparece. |
| `The RED dragon!` | Igual que la anterior | Normalización y palabras vacías. |
| `blue car` | `d6` 1.078508, `d2` 0.539254, `d4` 0.539254 | Empate resuelto por `doc_id`. |
| `zebra` | Sin filas | Consulta sin coincidencias. |

Dense, con vectores fijos: consulta `(1, 0)`, `d1` con ventanas `(0, 1)` y `(3, 4)`, `d2` con `(1, 0)`. Resultado: `d2` 1.000000, `d1` 0.600000. `d1` toma su mejor ventana.

## 6. Criterios de aceptación verificables

Sin datos reales:

- [x] El primer commit de la rama contiene solo esta especificación y está enlazado en el #28 antes del código.
- [x] Los ejemplos de §5 se cumplen con seis decimales.
- [x] BM25 usa la misma tokenización y parámetros en todos los corpus, y estadísticas propias de cada índice.
- [x] Dense puntúa textos más largos que una ventana sin descartar palabras, salvo el límite declarado en §3.
- [x] Cada error de §3 devuelve su código y no deja archivos parciales.
- [x] Dos corridas con las mismas entradas producen archivos idénticos, también si cambia el orden de las líneas del corpus.
- [x] `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .` y `uv run --frozen pytest -q` pasan sin red real.

Con los corpus de M6 (#22) y las consultas congeladas (#30):

- [x] Existen los 8 CSV de §2 y cumplen el diccionario §7.3.
- [x] El modelo real se carga con la revisión fijada y dos corridas de `dense` dan archivos idénticos.

## 7. Casos de prueba previstos

### Pruebas propias del desarrollador

- Tokenización: mayúsculas, Unicode, apóstrofos, guiones, palabras vacías y texto sin tokens.
- BM25: los ejemplos de §5, más de 10 coincidencias, término presente en la mitad de los documentos y corpus con todos los textos vacíos.
- `split_text`: texto vacío, justo en el límite, por encima y palabra más larga que el límite; al unir las ventanas se recupera el texto con espacios normalizados.
- Dense con un `Encoder` simulado: coseno con vectores sin normalizar, mejor ventana, empate, documento vacío y vector nulo.
- `run` sobre un directorio temporal: nombres, columnas, LF, seis decimales, cada error de §3, conservación del archivo anterior y dos corridas idénticas.

### Pruebas independientes previstas para el revisor

- Colección pequeña con resultado conocido, consulta sin coincidencias, empates, alineación de `doc_id`, documentos vacíos y reproducibilidad de los rankings.
