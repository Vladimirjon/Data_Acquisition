# Especificación - M5: Evaluación de calidad y robustez

- **Módulo:** `M5`
- **Issue vinculado:** [#20](https://github.com/Vladimirjon/Data_Acquisition/issues/20)
- **Responsable (Desarrollador):** `A (Vladimirjon)`
- **Revisor:** `B (Almejandro04)`
- **Requisitos cubiertos (`REQUISITOS.md`):** `R13, R15, R17–R19, R30, R62–R64, R66, R67, R85`

## 1. Propósito

Medir cuánto aciertan M3 y M4 frente al gold standard en las mismas 50 fichas, y cuánto cambia ese acierto cuando se altera el HTML. M5 solo mide: no corrige salidas ni ajusta extractores.

## 2. Entradas, salidas y tipos de datos

### Entradas

| Archivo | Uso |
|---|---|
| `data/gold_standard/sample_50.csv`, `gold_extraction.csv` | Universo de 50 fichas y valores de referencia |
| `data/processed/books_classical.csv` | Salida de M3, filtrada a la muestra |
| `data/processed/books_llm.csv`, `llm_evidence.jsonl`, `llm_run_report.json` | Salida congelada de M4, evidencias, latencia, configuración y huellas |
| `data/raw/books/<doc_id>.html` y `crawl_log.csv` | Latencia de M3 y corrida de las 10 fichas originales |
| `data/gold_standard/robustness/` | 10 variantes y `change_log.json` con sus huellas |

### Salidas

Todas en `data/processed/`, en UTF-8 y LF. Su esquema se añade al diccionario en el mismo PR.

| Archivo | Contenido |
|---|---|
| `m5_robustness.jsonl` | Salida sin evaluar de la corrida de robustez: 40 líneas (10 fichas × 2 versiones × 2 métodos). Claves: `method`, `version` (`original` o `variant`), `doc_id`, `html_sha256`, `values`, `supports_value`, `status`, `errors`, `retries`, `latency_s`. |
| `m5_robustness_run.json` | Modelo y digest, versiones de Ollama y del cliente, configuración, hardware y fecha UTC de esa corrida. También la latencia de M3 en las 50 fichas y la huella de `books_classical.csv`. |
| `m5_comparisons.csv` | Una fila por comparación: `dataset` (`sample`, `original` o `variant`), `method`, `doc_id`, `field`, `gold`, `output`, `outcome`, `supports_value`. Son 1.400: 1.000 de la muestra y 400 de robustez. |
| `m5_metrics.json` | Métricas globales y por campo, latencias, costo y robustez. |
| `m5_accuracy_latency.png` | Gráfico de exactitud por campo y latencia por método. |

El análisis de errores y la lectura de resultados van en `docs/m5_results.md`.

## 3. Precondiciones, restricciones y comportamiento ante errores

### Comparación

Se aplica el [diccionario §9](../data_dictionary.md#9-reglas-de-normalización-y-comparación-m5) sin añadir reglas. `outcome` vale `correct`, `omission`, `wrong` o `invented`.

### Métricas

Se calculan por método, de forma global y por campo. Junto a cada proporción se guardan numerador y denominador.

| Métrica | Definición |
|---|---|
| Exactitud global | $\frac{\text{correctas}}{\text{comparaciones}}$ (500 por método, 50 por campo) |
| Exactitud sobre presentes | $\frac{\text{correctas con gold no nulo}}{\text{comparaciones con gold no nulo}}$ |
| Completitud | $\frac{\text{salidas no nulas con gold no nulo}}{\text{comparaciones con gold no nulo}}$. Mide si hay valor, no si es correcto. |
| Omisiones, erróneos, inventados | Conteo de cada `outcome` |
| Sin evidencia | $\frac{\text{salidas sin respaldo}}{\text{salidas no nulas}}$, donde «sin respaldo» es `supports_value=false`. Solo M4: M3 no emite evidencias, así que se informa `null` («no aplica»), no `0`. Se desglosa en correctos, erróneos e inventados: un valor correcto sin respaldo no es un error de extracción. |
| Errores de ejecución | M4: fichas con estado `error`; las `invalid` se cuentan aparte. M3: fichas sin fila o con `invalid_encoding`. |
| Latencia media y mediana | Segundos por ficha |
| Costo de API | `null`: ambos métodos corren en local, sin tarifa. No significa ausencia de costo de cómputo. |

Una proporción con denominador cero es `null`.

### Latencia

- **Alcance:** lectura y verificación del HTML local, extracción, validación y reintentos. Se excluyen la descarga y el enriquecimiento de M4. En la corrida de robustez, la latencia de M4 es la del registro literal (`latency_s`) más la preparación del HTML.
- **M4, 50 fichas:** `latency_s` de `llm_evidence.jsonl`, medida en el equipo de B (Intel Core i5-13420H, solo CPU).
- **M3, 50 fichas:** no quedó registrada en su corrida. Se mide una sola vez, al iniciar la corrida de robustez en el equipo de A, como mediana de 5 repeticiones por ficha. Los valores extraídos deben coincidir con `books_classical.csv`; si no, la corrida se detiene.
- **Consecuencia:** en las 50 fichas, las latencias vienen de equipos distintos y solo indican orden de magnitud. La comparación directa es la de las 10 originales de robustez, donde ambos métodos corren en el equipo de A. Las tablas y el gráfico indican el equipo.

### Robustez

1. M3 (`extract_book`) y M4 (`extract_document`) procesan las 10 originales y las 10 variantes en el equipo de A. No se cambian selectores, prompts, parámetros ni validadores.
2. Las originales de M4 **se vuelven a correr**; no se reutilizan las filas de la corrida de 50. Aquella usó otro equipo y tuvo dos timeouts, y mezclar equipos confundiría el efecto del HTML con el del hardware. `books_llm.csv` no se modifica.
3. Antes de empezar se comprueba que el digest del modelo, la versión de Ollama, la del cliente y la configuración sean los de `llm_run_report.json`.
4. Se hace una llamada corta de calentamiento, sin medir, para que la carga del modelo no recaiga en la primera ficha. Después van las 10 originales y luego las 10 variantes, para que una variante no aproveche la caché del prompt de su original.
5. Se calcula $\Delta Accuracy = Accuracy_{modificado}-Accuracy_{original}$ sobre 100 comparaciones por versión y método, global y por campo. También se cuentan los valores que pasan de correctos a incorrectos y al revés.
6. Se informa cuántos de los 100 valores de las originales coinciden con la corrida de 50. Mide la repetibilidad de M4 entre equipos y ayuda a leer un $\Delta$ pequeño.

`extract_document` también ejecuta el enriquecimiento. Su resultado se descarta y no entra en la latencia: separarlo exigiría tocar un método congelado.

### Límites de interpretación

- El verificador de M4 busca regiones por clases e identificadores conocidos. En una variante puede marcar `supports_value=false` en un valor correcto y provocar un reintento, así que la tasa sin evidencia de las variantes no mide por sí sola la calidad de la extracción.
- Hay una variante por tipo de cambio. Los resultados describen estos 10 casos y no permiten estimar la robustez general.

### Errores

| Situación | Comportamiento |
|---|---|
| Entrada ausente, ilegible o con esquema inválido; huella distinta de la registrada; `doc_id` duplicado o ajeno en la salida restringida a la muestra | `invalid_input`, código 2, sin escribir |
| La medición de M3 no reproduce `books_classical.csv` | `classical_mismatch`, código 2, sin escribir |
| Modelo, versión o configuración distintos de los congelados | `config_mismatch`, código 2, sin llamar al modelo |
| Falta una fila de M3 o M4 | 10 salidas nulas; la ficha sigue en el denominador |
| Timeout o fallo de M4 en una ficha, con el modelo todavía activo | Línea con estado `error` y 10 nulos; la corrida continúa |
| El modelo no responde al calentamiento, o deja de responder tras un timeout o un fallo de ejecución | `model_unavailable`, código 2. La ficha en curso no se guarda y se repite al reanudar: un servidor caído no es un error de extracción. |
| Corrida de robustez interrumpida | Cada línea se guarda al terminar su ficha. Al repetir el comando se conservan las completas y sigue con las que faltan, si modelo, configuración, hardware y huellas son los mismos; si no, `config_mismatch`. |
| Robustez incompleta al evaluar | `invalid_input`: no se publica un $\Delta$ parcial |
| Fallo de escritura | `write_error`, código 1; el archivo afectado conserva su versión anterior |

Los mensajes no incluyen rutas absolutas ni texto de excepciones.

## 4. Interfaces con otros módulos

Firmas públicas en `src/books_scraping_ri/validation.py`:

```python
classify(field: str, gold: str, output: str) -> str
summarize(comparisons: list[dict]) -> dict
run_robustness(project_root: Path, transport: Transport, metadata: dict) -> int
evaluate(project_root: Path) -> int
plot(project_root: Path) -> int
```

`classify` y `summarize` son puras. `Transport` es el de M4, para simular el modelo en las pruebas.

| Comando, desde la raíz | Necesita |
|---|---|
| `uv run --frozen --group llm python -m books_scraping_ri.validation robustness --hardware "<equipo>"` | Ollama local |
| `uv run --frozen python -m books_scraping_ri.validation evaluate` | Solo archivos locales |
| `uv run --frozen --group notebook python -m books_scraping_ri.validation plot` | `m5_metrics.json` |

`evaluate` se puede repetir sin Ollama y en cualquier equipo: con las mismas entradas genera archivos idénticos. El notebook final (#34) lee `m5_metrics.json` y `m5_comparisons.csv`.

## 5. Ejemplos de entrada y salida

Ejemplo ilustrativo de 3 fichas y 3 campos, calculado a mano:

| Ficha | Campo | Gold | Salida | Resultado |
|---|---|---|---|---|
| 1 | `title` | `Example Atlas` | `Example Atlas` | `correct` |
| 1 | `description` | | | `correct` (nulo/nulo) |
| 1 | `rating` | `5` | | `omission` |
| 2 | `title` | `Blue Moon` | `blue moon` | `wrong` |
| 2 | `description` | `A long story.` | `A long story. ...more` | `correct` |
| 2 | `rating` | `4` | `4` | `correct` |
| 3 | `title` | `Red Sea` | `Red Sea` | `correct` |
| 3 | `description` | | `A sea story.` | `invented` |
| 3 | `rating` | `2` | `Two` | `wrong` |

- Exactitud global: $\frac{5}{9} = 0{,}556$.
- Exactitud sobre presentes: $\frac{4}{7} = 0{,}571$. Salen del denominador las dos descripciones nulas.
- Completitud: $\frac{6}{7} = 0{,}857$.
- 1 omisión, 2 erróneos y 1 inventado; con las 5 correctas suman 9.
- Si solo el título de la ficha 2 tuviera `supports_value=false`, la tasa sin evidencia sería $\frac{1}{7} = 0{,}143$, porque hay 7 salidas no nulas. En el desglose, ese valor cuenta como erróneo.

## 6. Criterios de aceptación verificables

- [x] El primer commit de la rama contiene solo esta especificación y está enlazado en el #20 antes del código.
- [x] `m5_comparisons.csv` tiene 500 filas por método en `sample` y 100 por método y versión en robustez. Los cuatro resultados suman el total en cada grupo.
- [x] `m5_metrics.json` contiene todas las métricas de §3, globales y por campo, con numerador y denominador.
- [x] La corrida de robustez tiene 40 líneas, con las huellas de `crawl_log.csv` y `change_log.json`.
- [x] `git diff 20a1231 -- src/books_scraping_ri/classical_scraper.py src/books_scraping_ri/llm_scraper.py data/gold_standard` no muestra cambios al integrar M5 (`9ba228d`). Después, el PR #63 solo añadió a esa carpeta las consultas y los qrels.
- [x] `docs/m5_results.md` incluye las tablas por campo, el gráfico, la robustez y al menos cinco errores reales, cada uno con ficha, campo, valor esperado, valor obtenido y fragmento del HTML. La causa se marca como comprobada o inferida.
- [x] El ejemplo de §5 y otro independiente de B, en `tests/test_reviewer_m5.py`, pasan sin red.
- [x] La fila M5 de `docs/review_log.md` está completa.
- [x] `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .` y `uv run --frozen pytest -q` pasan sin red ni Ollama.

## 7. Casos de prueba previstos

### Pruebas propias del desarrollador

- El ejemplo de §5, con conteos y proporciones exactos.
- Cada regla del diccionario §9: `24.5` y `24.50`, `£24.50`, `0` frente a nulo, `N/A`, mayúsculas en `category` y en `title`, espacios duros, NFC, un solo `...more`, descripción recortada y URL relativa.
- `books_classical.csv` con filas fuera de la muestra: se filtran. Fila ausente, en M3 y en M4: 10 omisiones, o nulo/nulo donde el gold es nulo.
- `doc_id` duplicado, ajeno en M4, huella alterada y configuración distinta: se detienen sin escribir.
- Denominador cero: `null`.
- Robustez con transporte simulado: orden de ejecución, timeout en una ficha, reanudación sin repetir llamadas y $\Delta$ calculado a mano.
- `evaluate` dos veces: archivos idénticos, sin medir tiempos.

### Pruebas independientes previstas para el revisor

- Un ejemplo pequeño calculado a mano por B, distinto del de §5.
- Escenarios del [enunciado §11](../enunciado.md): nulos que podrían inflar la exactitud, valor inventado, omisión, fallo de extracción que permanece en el denominador y $\Delta Accuracy$.
