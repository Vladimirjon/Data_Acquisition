# Notas de anotación del gold standard

Referencia humana de `gold_extraction.csv` (issue [#20](https://github.com/Vladimirjon/Data_Acquisition/issues/20), [enunciado §9](../../docs/enunciado.md)). Los formatos son los del [diccionario §3 y §5.2](../../docs/data_dictionary.md) y las reglas de comparación, las de §9.

## 1. Procedimiento

1. Cada integrante anota a mano sus 25 fichas según la columna `annotator` de `sample_50.csv`.
2. La fuente es la ficha original. El valor de referencia es el de la captura local `data/raw/books/<doc_id>.html`: si la página publicada difiere, manda la captura y se anota en §3.
3. No se consultan `books_classical.csv`, `books_llm.csv` ni otra salida de un extractor, y no se pide a una herramienta que rellene ni sugiera valores.
4. Solo se anota el libro principal, nunca los de `Products you recently viewed`.
5. Cada integrante verifica las 25 fichas del otro contra la ficha original. Los desacuerdos se registran en §3 antes de corregir.
6. `gold_extraction.csv` se crea al terminar, con las 50 filas en el orden de `sample_50.csv`. Queda congelado al integrarse en `main`.

Se anota en una página local que muestra la captura junto a los diez campos. La persona elige cada valor; la página no lo extrae ni lo sugiere. Solo adapta el formato de lo elegido: quita el símbolo del precio, escribe `£` como `GBP`, deja el número en existencias y reseñas, reduce los espacios y completa la dirección de la portada. «No existe» se guarda como `null` y pasa a `""` en el CSV; un campo sin revisar queda como pendiente.

## 2. Estado

| Tarea | Responsable | Fecha | Resultado |
|---|---|---|---|
| Anotación de las 25 fichas `A` | A (`Vladimirjon`) | 2026-12-22 | 25 fichas, 250 valores |
| Anotación de las 25 fichas `B` | B (`Almejandro04`) | 2026-12-22 | 25 fichas, 250 valores |
| Verificación de las fichas `B` | A (`Vladimirjon`) | 2026-12-23 | 250 valores revisados; 5 desacuerdos, resueltos en §3 |
| Verificación de las fichas `A` | B (`Almejandro04`) | 2026-12-23 | 250 valores revisados; sin desacuerdos |
| 10 variantes HTML de robustez y su registro de cambios | B (`Almejandro04`) | 2026-12-23 | 10 variantes, [PR #56](https://github.com/Vladimirjon/Data_Acquisition/pull/56) |
| Verificación de las 10 variantes | A (`Vladimirjon`) | 2026-12-23 | 10 de 10 con los diez campos iguales al gold (comprobación automática); 3 revisadas a la vista |

Las fechas de anotación y verificación son las de recepción de cada archivo.

## 3. Desacuerdos y dudas

| `doc_id` | Campo | Valor anotado | Valor del verificador | Resolución y motivo |
|---|---|---|---|---|
| `book_973fc5f133f1` | `price` | `48.71` | `8.71` | Se mantiene el valor de B. A cortó los primeros caracteres al seleccionar; lo comprobó de nuevo en la ficha y lo corrigió. |
| `book_9b74214e419c` | `price` | `28.88` | `8.88` | Se mantiene el valor de B. A cortó los primeros caracteres al seleccionar; lo comprobó de nuevo en la ficha y lo corrigió. |
| `book_9b74214e419c` | `book_id` | `8010c7c148057fd3` | `0c7c148057fd3` | Se mantiene el valor de B. A cortó los primeros caracteres al seleccionar; lo comprobó de nuevo en la ficha y lo corrigió. |
| `book_b6244c96b2a2` | `book_id` | `5b987e54ee72525c` | `b987e54ee72525c` | Se mantiene el valor de B. A cortó los primeros caracteres al seleccionar; lo comprobó de nuevo en la ficha y lo corrigió. |
| `book_d8b3bb008249` | `book_id` | `0baf71623648413a` | `f71623648413a` | Se mantiene el valor de B. A cortó los primeros caracteres al seleccionar; lo comprobó de nuevo en la ficha y lo corrigió. |
| `book_a64516c4183e` | `description` | `Kindle Paperwhite User's Guide` | Igual | Duda de A: la descripción solo repite el título. Se anota tal cual, porque el campo es literal y no está vacío. B la confirmó. |

`book_f8e15b2dd641` no tiene descripción en su ficha: es el único valor nulo de los 500.

## 4. Comprobación con herramienta

Después de cada anotación, un asistente de IA (Claude Code) comparó los valores con el texto de las capturas `data/raw/books/`, sin usar la salida de M3 ni de M4. No escribió ni cambió valores:

- En las fichas `A`, antes de la verificación de B, señaló que `category` de `book_a64516c4183e` decía `onfiction`. A la revisó y la corrigió a `Nonfiction`.
- En las fichas `B` no encontró diferencias.
- En la verificación de A señaló que los 5 desacuerdos de §3 parecían selecciones cortadas. A decidió cada uno mirando la ficha.

`gold_extraction.csv` se generó con un script a partir de los valores que ambos integrantes dejaron iguales. `tests/test_gold_extraction.py` comprueba su formato y que cada valor esté completo en la captura; es un control de errores de copia, no la fuente de los valores.

## 5. Parte de B y cumplimiento de R50

B hizo la anotación de sus 25 fichas y la verificación de las 25 de A, y entregó a A los dos archivos resultantes (`gold_B.json` y `verificacion_A.json`).

R50 se cumple: cada integrante anotó 25 fichas y verificó las 25 del otro, los desacuerdos y su resolución están en §3, y ningún valor de referencia sale de Beautiful Soup, M3 ni M4.
