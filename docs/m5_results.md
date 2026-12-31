# M5: resultados de calidad y robustez

- **Especificación:** [`M5_validation.md`](specifications/M5_validation.md). **Reglas de comparación:** [diccionario §9](data_dictionary.md#9-reglas-de-normalización-y-comparación-m5).
- **Datos:** `m5_metrics.json`, `m5_comparisons.csv`, `m5_robustness.jsonl` y `m5_robustness_run.json`, en `data/processed/`.
- **Corrida de robustez:** 2026-12-24, 40 de 40 registros, sin errores de ejecución.

## 1. Resumen

1. En las 50 fichas, M3 acierta 500 de 500 valores y M4 460 de 500 (92 %).
2. La mitad de los 40 fallos de M4 viene de dos fichas que agotaron el tiempo. En las otras 48 acierta 460 de 480 (95,8 %).
3. Con el HTML modificado, M3 pasa de 100 a 89 aciertos de 100 y M4 de 94 a 93.
4. El único valor que M4 pierde en las variantes no se puede atribuir al cambio de HTML: al repetir esa ficha, salió correcto (§5).
5. En el mismo equipo, M4 tarda unas 9.500 veces más por ficha que M3.

M3 conviene mientras la plantilla del sitio no cambie. En las diez variantes evaluadas M4 perdió menos valores (1 frente a 11), pero es más lento y falla también en las páginas originales. Ese resultado no se extiende a otros cambios de HTML (§7).

## 2. Calidad en las 50 fichas

| Métrica | M3 | M4 |
|---|---:|---:|
| Exactitud global | 500/500 (100 %) | 460/500 (92,0 %) |
| Exactitud sobre presentes | 499/499 (100 %) | 459/499 (92,0 %) |
| Completitud | 499/499 (100 %) | 474/499 (95,0 %) |
| Omisiones | 0 | 25 |
| Erróneos | 0 | 15 |
| Inventados | 0 | 0 |
| Sin evidencia | no aplica | 18/474 (3,8 %) |
| Fichas con error de ejecución | 0 | 2 |

De los 18 valores sin evidencia de M4, 15 son erróneos y 3 correctos. Esos 15 son todos los erróneos: en esta muestra, el verificador de citas los señaló sin conocer el gold standard. No detecta las omisiones.

### Por campo

La exactitud de M3 es 50/50 en los diez campos. La de M4:

| Campo | Correctos | Exactitud | Omisiones | Erróneos | Completitud | Sin evidencia |
|---|---:|---:|---:|---:|---:|---:|
| `book_id` | 48 | 96 % | 2 | 0 | 48/50 | 0 |
| `title` | 47 | 94 % | 2 | 1 | 48/50 | 1 |
| `category` | 43 | 86 % | 2 | 5 | 48/50 | 5 |
| `description` | 39 | 78 % | 2 | 9 | 47/49 | 9 |
| `price` | 48 | 96 % | 2 | 0 | 48/50 | 0 |
| `currency` | 48 | 96 % | 2 | 0 | 48/50 | 0 |
| `rating` | 48 | 96 % | 2 | 0 | 48/50 | 0 |
| `available_stock` | 48 | 96 % | 2 | 0 | 48/50 | 0 |
| `number_of_reviews` | 48 | 96 % | 2 | 0 | 48/50 | 0 |
| `image_url` | 43 | 86 % | 7 | 0 | 43/50 | 3 |

Las dos omisiones que se repiten en todos los campos son las dos fichas con timeout. Solo `title`, `category`, `description` e `image_url` tienen otros fallos.

![Exactitud por campo y latencia mediana por método](../data/processed/m5_accuracy_latency.png)

## 3. Latencia y costo

| Conjunto | Método | Equipo | Media (s) | Mediana (s) |
|---|---|---|---:|---:|
| 50 fichas | M3 | A | 0,016 | 0,016 |
| 50 fichas | M4 | B | 677,3 | 662,7 |
| 10 originales | M3 | A | 0,018 | 0,019 |
| 10 originales | M4 | A | 217,7 | 179,4 |
| 10 variantes | M3 | A | 0,016 | 0,015 |
| 10 variantes | M4 | A | 271,0 | 235,9 |

- Equipo A: Dell G15 5515, Ryzen 7 5800H, RTX 3050 Ti de 4 GB. Equipo B: ASUS VivoBook X1502VA, Core i5-13420H, solo CPU.
- La comparación directa entre métodos es la de las 10 originales, en el equipo A. Las 50 fichas mezclan equipos y solo dan un orden de magnitud.
- El tiempo de M4 incluye los reintentos. En las variantes reintentó en las 10 fichas y en las originales en 8, lo que explica al menos parte de la diferencia.
- Ambos métodos corren en local, sin tarifa de API. El costo es de cómputo y no se midió en energía ni en dinero.

## 4. Robustez

$\Delta Accuracy = Accuracy_{modificado} - Accuracy_{original}$, sobre 100 comparaciones por versión.

| Método | Original | Variante | $\Delta$ | Correcto a incorrecto | Incorrecto a correcto |
|---|---:|---:|---:|---:|---:|
| M3 | 100/100 | 89/100 | -0,11 | 11 | 0 |
| M4 | 94/100 | 93/100 | -0,01 | 1 | 0 |

### Por campo

| Campo | M3 original | M3 variante | $\Delta$ M3 | M4 original | M4 variante | $\Delta$ M4 |
|---|---:|---:|---:|---:|---:|---:|
| `book_id` | 10 | 9 | -0,1 | 10 | 10 | 0 |
| `title` | 10 | 8 | -0,2 | 10 | 10 | 0 |
| `category` | 10 | 9 | -0,1 | 10 | 10 | 0 |
| `description` | 10 | 9 | -0,1 | 7 | 7 | 0 |
| `price` | 10 | 9 | -0,1 | 10 | 10 | 0 |
| `currency` | 10 | 9 | -0,1 | 10 | 10 | 0 |
| `rating` | 10 | 9 | -0,1 | 10 | 10 | 0 |
| `available_stock` | 10 | 9 | -0,1 | 10 | 10 | 0 |
| `number_of_reviews` | 10 | 9 | -0,1 | 10 | 10 | 0 |
| `image_url` | 10 | 9 | -0,1 | 7 | 6 | -0,1 |

### Por tipo de cambio

| Ficha | Cambio | Valores que pierde M3 | Valores que pierde M4 |
|---|---|---|---|
| `book_9ce5c6cb2780` | Clase `product_main` renombrada | `title`, `price`, `currency`, `rating`, `available_stock` | Ninguno |
| `book_e53d291c747c` | Título de `h1` a `h2` | `title` | Ninguno |
| `book_471d15d2b7c3` | Descripción envuelta en `section` | `description` | Ninguno |
| `book_124b714ad533` | Filas de la tabla reordenadas | Ninguno | Ninguno |
| `book_b4a2d0025e64` | Tabla convertida en lista `dl` | `book_id`, `number_of_reviews` | Ninguno |
| `book_f8e15b2dd641` | Nota añadida al pie | Ninguno | `image_url` (no atribuible, §5) |
| `book_0d83a3e4414c` | Libros vistos movidos antes del principal | Ninguno | Ninguno |
| `book_fff8dbcf4ed0` | Ruta de navegación de `ul` a `ol` | `category` | Ninguno |
| `book_899ccc2a0612` | Identificador de la galería renombrado | `image_url` | Ninguno |
| `book_7e8475a63feb` | Entidad del apóstrofo en hexadecimal | Ninguno | Ninguno |

M3 falla cuando cambia la etiqueta, la clase o el identificador que usa su selector, y tolera cambios de orden, texto añadido y entidades equivalentes. Sus 11 fallos son omisiones: no devuelve valores equivocados.

En las variantes, M4 tiene 13 valores sin evidencia, 10 de ellos correctos. Esos 10 son valores que M3 pierde. El verificador de M4 busca regiones por etiquetas, clases e identificadores conocidos, así que falla con los mismos cambios aunque el modelo extraiga bien.

## 5. Repetibilidad de M4

De los 100 valores de las 10 originales, 98 coinciden con la corrida de 50 en el equipo B. Los dos distintos son `image_url` de `book_124b714ad533` y `book_b4a2d0025e64`: correctos en B y omitidos en A.

Para averiguar la causa se repitieron el 2026-12-24, después de la corrida, tres fichas y una variante en el equipo A, con el mismo modelo y los mismos parámetros. Es un diagnóstico posterior y no entra en ninguna métrica. Resultado de `image_url`:

| Ficha | Corrida de M5 | Repetición |
|---|---|---|
| `book_b4a2d0025e64`, original | Omisión | Correcta en el segundo intento |
| `book_899ccc2a0612`, original | Omisión | Omisión |
| `book_f8e15b2dd641`, original | Correcta | Correcta en el segundo intento |
| `book_f8e15b2dd641`, variante | Omisión | Correcta en el segundo intento |

Con temperatura 0 y semilla fija, `image_url` cambió entre dos corridas del mismo equipo. El $\Delta$ de -0,01 de M4 cabe en esa variación, así que esta prueba no muestra un efecto del HTML modificado sobre M4. Tampoco demuestra que no exista.

## 6. Análisis de errores

«Comprobada» significa que la causa se ve en el HTML, la salida o el código. «Inferida» es la explicación más probable, sin prueba directa.

### E1. Título con la entidad sin decodificar

- **Ficha y campo:** `book_7bdc736a72cb`, `title`, M4.
- **Esperado:** `Shopaholic & Baby (Shopaholic #5)`
- **Obtenido:** `Shopaholic &amp; Baby (Shopaholic #5)`
- **HTML:** `<h1>Shopaholic &amp; Baby (Shopaholic #5)</h1>`
- **Causa (comprobada):** el modelo copió el código fuente sin convertir `&amp;` en `&`. Es el único título de la muestra con ese carácter.

### E2. Título del libro como categoría

- **Ficha y campo:** `book_1ca9478689da`, `category`, M4. Ocurre también en `book_5ad8f0b1a580` y `book_b12fef7298d8`.
- **Esperado:** `Nonfiction`
- **Obtenido:** `No Dream Is Too High: Life Lessons From a Man Who Walked on the Moon`
- **HTML:**

  ```html
  <li><a href="../category/books/nonfiction_13/index.html">Nonfiction</a></li>
  <li class="active">No Dream Is Too High: Life Lessons From a Man Who Walked on the Moon</li>
  ```

- **Causa (inferida):** el modelo tomó el último elemento de la ruta de navegación, que es el título, en lugar del último enlace. Los cinco errores de categoría son de libros de `Nonfiction`. En los otros dos (`book_05092867dd11` y `book_9b74214e419c`) devolvió `Books\nNonfiction`, es decir, dos niveles unidos.

### E3. Descripción sin su primera parte

- **Ficha y campo:** `book_899ccc2a0612`, `description`, M4. Ocurre también en `book_6da98fae3968`, `book_b8a5cb82c614` y `book_fff8dbcf4ed0`.
- **Esperado:** 926 caracteres: un avance cortado y después el texto completo.
- **Obtenido:** 550 caracteres: solo el texto completo.
- **HTML:** el párrafo que sigue a `#product_description` contiene los dos seguidos. Ambos empiezan por `A literary sensation and runaway bestseller`.
- **Causa:** está comprobado que faltan exactamente los primeros 376 caracteres, los del avance. Que el modelo los descartara por repetidos es una inferencia. El texto resultante se lee mejor, pero el prompt pide el párrafo entero y la regla exige coincidencia exacta.

### E4. Comillas tipográficas cambiadas

- **Ficha y campo:** `book_50b017f3b420`, `description`, M4. Ocurre también en `book_af17a398936b`, `book_c572bad62930`, `book_ce3bf4524850` y, junto con E3, en `book_6da98fae3968`.
- **Esperado:** `Some people call Eritrea the “North Korea of Africa.”`
- **Obtenido:** `Some people call Eritrea the "North Korea of Africa."`
- **HTML:** `<p>Some people call Eritrea the “North Korea of Africa.” But to two friends…`
- **Causa:** está comprobado que el resto del texto es idéntico y que solo cambian las comillas dobles. Que se deba a que la respuesta es JSON, donde `"` delimita las cadenas, es una inferencia. No ocurre siempre: `book_7e8475a63feb` las conserva.

El noveno error de descripción, `book_9ce5c6cb2780`, es similar: falta solo la comilla inicial.

### E5. Imagen con URL relativa

- **Ficha y campo:** `book_899ccc2a0612`, `image_url`, M4. En las 50 fichas hay cinco omisiones de este tipo.
- **Esperado:** `https://books.toscrape.com/media/cache/5e/4b/5e4b5ef50c54f173456606e70719cc84.jpg`
- **Obtenido:** nulo
- **HTML:** `<img src="../../media/cache/5e/4b/5e4b5ef50c54f173456606e70719cc84.jpg" alt="Memoirs of a Geisha" />`
- **Causa:** en la repetición de §5 el modelo devolvió la ruta relativa en los dos intentos y el validador la anuló por no ser una URL absoluta. Para esta ficha queda comprobada en esa repetición. Para las otras cuatro es una inferencia, porque la corrida no guarda la respuesta cruda. El esquema enviado exige una URL absoluta, pero la respuesta no lo cumplió.

### E6. Ficha completa perdida por tiempo

- **Ficha y campo:** `book_4fd702685dea`, los diez campos, M4. Ocurre también en `book_d8b3bb008249`.
- **Esperado:** por ejemplo, `book_id` = `cf3b86489890b9f2`
- **Obtenido:** diez nulos, tras dos intentos de 600 s.
- **HTML:** descripciones de 3.802 y 3.791 caracteres, las dos más largas de la muestra. La siguiente tiene 2.308.
- **Causa:** el timeout está comprobado en `llm_evidence.jsonl`. Que se deba a la longitud es una inferencia: el modelo debe escribir la descripción dos veces, como valor y como cita, y el equipo B trabaja solo con CPU.

### E7. Selector de M3 roto por una clase

- **Ficha y campo:** variante de `book_9ce5c6cb2780`, `price` y otros cuatro campos, M3.
- **Esperado:** `53.74`
- **Obtenido:** nulo
- **HTML:** `product_main` pasa a `product_details` en el contenedor. El precio no cambia.
- **Causa (comprobada):** los selectores de esos cinco campos parten de `.product_main`. Un solo cambio de nombre elimina cinco valores.

## 7. Límites

- El 100 % de M3 vale para la plantilla de este sitio. Sus selectores se escribieron para ella y las 50 fichas la comparten.
- Hay una variante por tipo de cambio. Los resultados describen estos 10 casos y no estiman la robustez general.
- Cuatro de los nueve errores de descripción difieren solo en las comillas. La regla de coincidencia exacta se fijó antes de medir y no se cambió, aunque trata igual una comilla y un texto recortado.
- El resultado de M4 corresponde a `qwen3:4b-instruct` con `literal-v3`. No representa a otros modelos ni prompts.
- M5 mide la extracción literal, no el enriquecimiento. El filtro de `enrich-v3` es léxico: conserva una inferencia solo si sus palabras informativas están en la cita ([diccionario §4.3](data_dictionary.md#43-reporte-reproducible--dataprocessedllm_run_reportjson)).
  - Puede descartar inferencias válidas expresadas con sinónimos o temas abstractos, como «Space exploration».
  - En las 50 fichas quedaron 20 con tema principal y 11 con público objetivo. Esos vacíos no demuestran que el libro carezca de esos datos ni que el modelo no los propusiera.
  - Una inferencia conservada tiene respaldo textual, pero eso no prueba que sea correcta.
- Los errores observados no se usaron para ajustar M3 ni M4.
