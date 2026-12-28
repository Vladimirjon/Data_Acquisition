# Notas de los juicios de relevancia

Origen de `qrels_50.csv` (issue [#30](https://github.com/Vladimirjon/Data_Acquisition/issues/30), [enunciado §14](../../docs/enunciado.md)). El formato es el del [diccionario §7.2](../../docs/data_dictionary.md) y los criterios 0/1/2 de cada consulta están en `queries.csv`.

## 1. Procedimiento

1. Cada integrante juzgó por separado los 50 libros en las 5 consultas: 250 juicios cada uno, sin ver los del otro.
2. Solo se usaron el título, la categoría y la descripción. No se consultaron fuentes externas ni rankings; al cerrar los juicios no existía ningún ranking real.
3. A juzgó con el texto inicial de Q1 y Q2 (commit `d9731c2`) y B con el ajustado (`a792454`). Antes de comparar, A repasó 15 de sus respuestas a las que el ajuste podía afectar, sin ver las de B, y cambió 9.
4. Se midió el acuerdo y se resolvieron los desacuerdos (§3).

`qrels_judgments.csv` conserva los valores de cada paso: `judge_a_initial` (A antes del repaso), `judge_a` (A después), `judge_b`, `first_resolution` (propuesta de A en los 52 desacuerdos; vacía en el resto) y `final`. Los sistemas se evalúan solo con `qrels_50.csv`.

## 2. Acuerdo antes de resolver

| Consulta | Coinciden | Kappa de Cohen | Kappa con peso cuadrático |
|---|---:|---:|---:|
| Q1 | 40 de 50 | 0.448 | 0.600 |
| Q2 | 37 de 50 | 0.504 | 0.556 |
| Q3 | 36 de 50 | 0.335 | 0.706 |
| Q4 | 48 de 50 | 0.735 | 0.766 |
| Q5 | 37 de 50 | 0.468 | 0.648 |
| **Total** | **198 de 250 (79.2 %)** | **0.480** | **0.647** |

Antes del repaso de A coincidían 195 de 250 (kappa 0.461; con peso cuadrático, 0.654). De los 52 desacuerdos, 10 eran entre 0 y 2.

La mayoría de los juicios son 0, así que el porcentaje de acuerdo por sí solo exagera la coincidencia; por eso se incluye kappa.

## 3. Resolución de los 52 desacuerdos

- **33:** A revisó el caso con la respuesta y la nota de B a la vista y aceptó el valor de B.
- **3:** A había propuesto 1 y lo dejó en 0 porque el criterio escrito lo excluye: *The Name of God is Mercy* en Q1 (es no ficción), *A Girl's Guide to Moving On* y *Penny Maybe* en Q3 (son ficción).
- **16:** A propuso otro valor, B mantuvo el suyo y A lo aceptó. Motivo de B: se juzga solo con lo que dice la ficha. *Alice in Wonderland*, por ejemplo, no tiene descripción y nada en su ficha prueba magia.

| Consulta | Libro | Propuesta de A | Valor final |
|---|---|---:|---:|
| Q1 | Needful Things | 2 | 0 |
| Q1 | Patience | 1 | 0 |
| Q1 | The Little Prince | 2 | 0 |
| Q1 | Bright Lines | 1 | 0 |
| Q1 | Alice in Wonderland | 2 | 0 |
| Q1 | Do Androids Dream of Electric Sheep? | 1 | 0 |
| Q2 | Lean In | 1 | 0 |
| Q2 | The Elephant Tree | 0 | 1 |
| Q2 | This One Moment | 0 | 2 |
| Q2 | Someone Like You | 0 | 2 |
| Q2 | Alice in Wonderland | 1 | 0 |
| Q3 | Born to Run | 0 | 1 |
| Q3 | I Am Malala | 0 | 1 |
| Q4 | Critique of Pure Reason | 1 | 0 |
| Q5 | The Raven Boys | 1 | 0 |
| Q5 | Giant Days, Vol. 1 | 1 | 0 |

**Limitación:** tras la resolución, los 250 valores finales coinciden con los juicios de B. El acuerdo independiente es el de §2, no el del archivo final.

## 4. Comprobación con herramienta

Un asistente de IA (Claude Code) preparó las páginas locales donde A juzgó, repasó y resolvió, eligió las 15 respuestas del repaso, señaló los 3 casos que chocaban con el criterio escrito y calculó el acuerdo. No asignó valores: los decidieron A y B.
