# Especificación - M3: Extracción clásica mediante selectores

- **Módulo:** `M3`
- **Issue vinculado:** [#15](https://github.com/Vladimirjon/Data_Acquisition/issues/15)
- **Responsable (Desarrollador):** `A (Vladimirjon)`
- **Revisor:** `B (Almejandro04)`
- **Requisitos cubiertos (`REQUISITOS.md`):** `R8, R9, R13, R15, R17, R18, R30, R42–R48, R53, R85`

## 1. Propósito

Convertir las capturas vigentes de M2 en una tabla determinista de 13 columnas. M5 la compara con el gold standard y M6 construye con ella los corpus. M3 trabaja solo con archivos locales.

## 2. Entradas, salidas y tipos de datos

### Entradas

- `data/processed/urls.csv` ([diccionario §1](../data_dictionary.md#1-manifiesto-de-urls--dataprocessedurlscsv-m1)): aporta `doc_id`, `source_url` y el orden de las filas.
- `data/processed/crawl_log.csv` y `data/raw/books/<doc_id>.html`: solo cuentan las capturas vigentes según el [diccionario §2](../data_dictionary.md#2-log-de-adquisición--dataprocessedcrawl_logcsv-m2).
- `data/gold_standard/sample_50.csv`: solo en el modo de desarrollo, para excluir sus `doc_id`.

### Salidas

- `data/processed/books_classical.csv`: las 13 columnas del [diccionario §3](../data_dictionary.md#3-extracción-de-libros--dataprocessedbooks_classicalcsv-m3-y-dataprocessedbooks_llmcsv-m4), en UTF-8 sin BOM y LF. Una fila por captura vigente, en el orden de `urls.csv`, incluidos los registros parciales. Los nulos son `""`.
- `data/processed/classical_report.json`, en UTF-8 y LF:
  - `scraped_at`: el mismo valor de la columna.
  - `counts`: `manifest`, `rows`, `missing_captures`, `partial_rows` (filas con al menos un error).
  - `null_counts`: nulos por campo extraído.
  - `missing_captures`: `doc_id` del manifiesto sin captura vigente.
  - `field_errors`: lista de `doc_id`, `field` y `cause`.
  - `duplicate_book_ids`: cada UPC repetido con sus `doc_id`. Las filas se conservan.

El reporte es un artefacto nuevo. Su esquema se añade al diccionario §3 en el mismo PR.

## 3. Precondiciones, restricciones y comportamiento ante errores

### Reglas generales

- Sin red y sin descargar portadas. Los HTML no se modifican.
- Los bytes se decodifican como UTF-8 estricto, admitiendo BOM. Si falla, la fila se conserva con los diez campos extraídos vacíos y causa `invalid_encoding`: sustituir caracteres alteraría el texto sin avisar.
- `doc_id` y `source_url` salen del manifiesto. `scraped_at` se toma una vez al iniciar y es igual en todas las filas. Con las mismas entradas, dos corridas solo difieren en ese valor.
- En los textos, cada secuencia de espacios, saltos o espacios duros se reduce a un espacio y se recortan los extremos. `<br>` equivale a un espacio. No se normaliza Unicode ni se recorta contenido; `...more` se conserva porque forma parte del HTML servido.
- Cada campo se extrae por separado: un fallo no impide leer los demás.

### Reglas por campo

Los selectores son los del [diccionario §8](../data_dictionary.md#8-selectores-css--xpath-descubiertos). Las filas de la tabla se buscan por el texto de su `th`, con los espacios ya normalizados, nunca por posición.

| Campo | Regla de conversión |
|---|---|
| `book_id` | Texto del `td` de `UPC`, siempre cadena. Conserva los ceros iniciales. |
| `title` | Texto del `h1` de `.product_main`. |
| `category` | Tercer elemento del breadcrumb, solo si tiene cuatro niveles y el segundo es `Books`. `Default` es un valor válido. |
| `description` | Párrafo inmediato a `#product_description`. Si falta ese `id` pero hay un `h2` con el texto `Product Description`, es un cambio de plantilla y no una ausencia: `missing_element`. |
| `price` | Decimal no negativo, escrito siempre con dos decimales. Admite comas de millares y hasta dos decimales en el origen (`£20` da `20.00`). Un signo, una coma decimal, más de dos decimales o texto adicional es `invalid_value`; no se redondea ni se repara. |
| `currency` | `£` se convierte en `GBP`. Otro símbolo monetario, o ninguno, deja `currency` vacía con `invalid_value` y conserva el precio. |
| `rating` | Única clase entre `One` y `Five` del elemento `.star-rating`, convertida a 1–5. |
| `available_stock` | Entero de `(<N> available)`. `In stock` u `Out of stock` sin cantidad quedan vacíos: no se deduce `0`. Una cantidad con otro formato es `invalid_value`. |
| `number_of_reviews` | Entero no negativo del `td` de `Number of reviews`. `0` es un valor observado. |
| `image_url` | `src` resuelto con `urljoin(source_url, src)`. El resultado debe ser una URL absoluta `https://` sin caracteres de espacio. |

### Nulos y causas

Todo campo vacío lleva una causa en el reporte, con una excepción: si no existen ni `#product_description` ni su encabezado visible, la ausencia es legítima y solo se suma en `null_counts`.

| Causa | Cuándo |
|---|---|
| `invalid_encoding` | El archivo no es UTF-8. |
| `missing_container` | Falta `.product_main`, `#product_gallery`, el breadcrumb o la tabla. |
| `missing_element` | Existe el contenedor, pero no el elemento. Incluye el encabezado de descripción sin su párrafo. |
| `ambiguous` | El selector devuelve más de un elemento. No se elige el primero. |
| `empty_value` | El elemento existe sin texto o sin atributo. |
| `invalid_value` | El valor no cumple la regla del campo. |
| `unexpected_structure` | El breadcrumb no tiene la jerarquía esperada. |
| `quantity_not_shown` | La disponibilidad no indica unidades. |

El reporte no incluye el valor rechazado, texto de excepciones ni rutas absolutas.

### Errores de la corrida

- Manifiesto o log ausente, ilegible, vacío o que incumpla su esquema del diccionario, incluido un `doc_id` duplicado en el manifiesto: causa `invalid_input` y código 2, sin escribir nada.
- Ninguna captura vigente, incluido un log con solo el encabezado: causa `no_current_captures` y código 2, sin sustituir la salida anterior.
- Con `--exclude-sample`, muestra ausente, ilegible o que incumpla su esquema: causa `invalid_sample` y código 2.
- Si hay al menos una captura vigente, las que faltan o ya no coinciden con el log se omiten de la tabla y se listan en `missing_captures`. La corrida termina con 0, porque la cobertura corresponde a M2.
- CSV y reporte se escriben con temporal en el mismo directorio y `os.replace`, primero el CSV. Un fallo de escritura informa `write_error`, devuelve 1 y el archivo que falló conserva su versión anterior. Si solo falla el reporte, su `scraped_at` no coincide con el del CSV y hay que repetir la corrida.

### Separación entre desarrollo y evaluación (R53)

1. El código se desarrolla con los fixtures sintéticos de `tests/fixtures/`.
2. Con `sample_50.csv` ya congelado, `--exclude-sample` imprime en la salida estándar el reporte completo de §2 en JSON, limitado a las fichas fuera de la muestra, y no escribe la tabla ni el reporte. Cualquier ajuste se decide solo con esa salida.
3. Se registra en el PR el commit que congela el extractor y después se hace la corrida completa. Desde ahí no se cambian selectores ni reglas por lo observado en la muestra.

**Limitación conocida:** los selectores se fijaron antes de existir la muestra, inspeccionando las siete fichas reales que constan en [`architecture.md` §5](../architecture.md). Dos de ellas no tienen descripción, y la [regla de selección propuesta en M2](https://github.com/Vladimirjon/Data_Acquisition/blob/c02a895f148ee3602dbfb66a45a84ee86082822a/docs/specifications/M2_downloader.md) reserva una ficha de ese tipo, así que alguna puede salir en `sample_50.csv`. El PR cruzará las siete con la muestra, declarará las que coincidan y no cambiará la muestra para evitarlo.

## 4. Interfaces con otros módulos

Firmas públicas en `src/books_scraping_ri/classical_scraper.py`:

```python
extract_book(content: bytes, source_url: str) -> tuple[dict[str, str], dict[str, str]]
extract_all(project_root: Path, *, exclude_sample: bool = False) -> int
```

- `extract_book` es pura. Devuelve los diez campos extraídos, ya en formato CSV, y las causas por campo. M5 puede usarla con las variantes de robustez sin tocar archivos del proyecto.
- `extract_all` devuelve el código de salida. Comando: `uv run --frozen python -m books_scraping_ri.classical_scraper [--exclude-sample]`, desde la raíz.
- M2 expone `load_current_captures(project_root: Path) -> tuple[Capture, ...]` en `downloader.py`. M3 la usa para obtener las capturas vigentes en el orden del manifiesto.

## 5. Ejemplos de entrada y salida

Con las fichas sintéticas de `tests/fixtures/html/`:

| Entrada | Salida |
|---|---|
| `book_c6019083101c.html`, con otros libros en `Products you recently viewed` | `price=24.50`, `rating=4`, `available_stock=15`, `book_id=0011223344556677`. No aparecen `99.99` ni otros datos ajenos. |
| `book_214ad77593af.html`, sin descripción | `description=""` y ningún error. |
| `book_c6019083101c.html` con `In stock` sin cantidad | `available_stock=""` y causa `quantity_not_shown`. |
| `book_c6019083101c.html` con `.product_main` renombrado | `title`, `price`, `currency`, `rating` y `available_stock` vacíos con `missing_container`. Los otros cinco campos se conservan. |

## 6. Criterios de aceptación verificables

- [ ] El primer commit de la rama contiene solo esta especificación y está enlazado en el #15 antes del código.
- [ ] `books_classical.csv` tiene las 13 columnas, tipos válidos y exactamente una fila por captura vigente, sin `doc_id` duplicados.
- [ ] Todo campo vacío tiene causa en el reporte, salvo la descripción ausente. Los UPC duplicados se reportan y no se borran.
- [ ] Dos corridas con las mismas entradas solo difieren en `scraped_at`.
- [ ] En las fichas fuera de la muestra, `price` coincide con `Price (incl. tax)` de la tabla. Las diferencias se explican en el PR.
- [ ] El PR muestra la salida de `--exclude-sample`, el commit que congela el extractor y las fichas inspeccionadas que cayeron en la muestra.
- [ ] `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .` y `uv run --frozen pytest -q` pasan sin red real.

## 7. Casos de prueba previstos

### Pruebas propias del desarrollador

- Las cuatro fichas sintéticas producen los valores de `tests/fixtures/artifacts/books_classical.csv`, salvo `scraped_at`, que se comprueba aparte con un reloj fijo.
- Cada causa de la tabla de nulos, con el resto de los campos intactos.
- `0` observado frente a vacío en existencias y reseñas; ceros iniciales en el UPC.
- UTF-8 inválido, espacios duros, `<br>` y etiquetas dentro de la descripción.
- UPC duplicado, captura faltante o alterada, manifiesto, log o muestra inválidos, y fallo de escritura que conserva el archivo afectado.
- Dos corridas con reloj fijo generan archivos idénticos; `--exclude-sample` omite la muestra y no escribe archivos.

### Pruebas independientes previstas para el revisor

- Precio con símbolo monetario, título largo, descripción ausente, valoración o existencias no disponibles, URL relativa, texto Unicode y cambios locales de etiquetas o clases.
