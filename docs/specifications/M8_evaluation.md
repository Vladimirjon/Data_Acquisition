# Especificación — M8: Evaluación de Recuperación de Información

- **Módulo:** `M8`
- **Issue vinculado:** [#30](https://github.com/Vladimirjon/Data_Acquisition/issues/30)
- **Responsable (Desarrollador):** `B (Almejandro04)`
- **Revisor:** `A (Vladimirjon)`
- **Requisitos cubiertos:** R13, R15, R17–R19, R30, R79–R83, R85.

## 1. Propósito

Medir Precision@5 y NDCG@10 de los ocho rankings de M7, por consulta y media
macro, usando los mismos juicios graduados de la colección común de 50 libros.
El experimento principal compara A50/B50/C50; el complementario A_full/B_full
tiene juicios incompletos y requiere cobertura juzgada explícita. M8 consume
resultados congelados y no cambia consultas, relevancia, corpus ni rankings.

Se ajusta al [enunciado §14](../enunciado.md), al
[diccionario §7](../data_dictionary.md) y a la especificación M7 acordada.

## 2. Entradas, salidas y tipos de datos

### Entradas

- `data/gold_standard/queries.csv`: ≥ 5 consultas, cada una con
  `query_id,query_text,information_need` (diccionario §7.1). Los criterios
  temáticos 0/1/2 son los aprobados en el PR 1 de #30.
- `data/gold_standard/sample_50.csv`: universo de exactamente 50 IDs compartidos;
  estructura `doc_id,source_url,annotator` del contrato M2.
- `data/gold_standard/qrels_50.csv`: columnas exactas `query_id,doc_id,relevance`,
  producto cartesiano completo de consultas × 50 IDs, con grado entero 0/1/2;
  clave compuesta única. Los 250 pares resultan de cinco consultas, no un límite
  si se aprueban más. No leer anotaciones individuales ni reconciliar desde M8.
- `data/processed/corpus_{a,b,a50,b50,c50}.jsonl`: `doc_id,text` según §6;
  inspeccionar únicamente identidad y esquema para validar referencias.
- Ocho rankings `data/processed/rankings_<model>_<corpus>.csv`, contratos
  §7.3 y M7: `query_id,doc_id,rank,score,corpus,model` (sin nulos).

| Experimento | Corpus y modelos | Archivos |
|---|---|---|
| Principal | BM25 y dense en A50/B50/C50 | `rankings_{bm25,dense}_{a50,b50,c50}.csv` (6) |
| Complementario | BM25 en A_full/B_full | `rankings_bm25_{a_full,b_full}.csv` (2) |

### Salidas

En `data/processed/`, UTF-8 sin BOM, LF, orden fijo de sistemas de la tabla de
§2 (bm25 A50, B50, C50; dense A50, B50, C50; bm25 A_full, B_full) y consultas
en orden de `queries.csv`. No hay nulos. Se generan tres archivos:

| Archivo | Esquema |
|---|---|
| `evaluation_by_query.csv` | `query_id,corpus,model,precision_at_5,ndcg_at_10,retrieved_at_10,judged_at_10,unjudged_at_10,judged_coverage_at_10`, una fila por consulta × sistema |
| `evaluation_macro.csv` | `corpus,model,query_count,mean_precision_at_5,mean_ndcg_at_10,mean_judged_coverage_at_10,retrieved_at_10,judged_at_10,unjudged_at_10`, una fila por sistema; conteos recuperados/juzgados/no juzgados son sumas sobre todas las consultas |
| `evaluation_report.json` | Versiones de política métrica (cortes/ganancia/descuento, grade ≥1, IDCG cero y no juzgados), números de consultas/documentos/juicios/filas (incluido `idcg_zero_query_count`), sistemas en orden fijo y SHA-256 de los archivos de entrada y de los dos CSV generados |

Los IDs y etiquetas de sistema son cadenas; conteos son enteros no negativos;
métricas/medias son decimales en [0,1] con seis decimales en CSV. Calcular con
precisión completa y redondear solo al serializar, no promediar valores ya
redondeados. Sin timestamps ni rutas locales en el reporte.

## 3. Precondiciones, restricciones y comportamiento ante errores

### Protocolo y aislamiento de evaluación

- PR 1 (`Refs #30`): consultas y juicios humanos independientes de A y B,
  reconciliación documentada y `qrels_50.csv` congelados en `main` antes de
  generar/inspeccionar rankings reales de M7. No adaptar consultas, juicios,
  parámetros de M7 ni métricas después de ver los rankings.
- PR 2 (`Closes #30`): publicar y enlazar en #30 esta especificación como
  único archivo del primer commit antes del código. Desarrollo/test con
  fixtures sintéticos; corrida real solo tras PR 1 y M7 (#28) integrados.
- No usar precio o rating ficticios como criterio de juicio, ni juzgar catálogo
  completo. No acceder a red, modelos, datos de M4 ni fuentes remotas en M8.
  Las pruebas automáticas no consultan rankings reales ni anotaciones humanas.

### Cálculos por consulta

Sea `r_i` el grado del documento en la posición i. Si el ranking tiene menos
filas que el corte, las posiciones finales ausentes tienen ganancia / relevancia
0 (no se añaden filas al ranking). Una consulta sin resultados sigue evaluada.

Con $rel_i$ como el grado del documento en el puesto $i$:

$$P@5=\frac{1}{5}\sum_{i=1}^{5}\mathbf{1}(rel_i\ge 1)$$

$$DCG@10=\sum_{i=1}^{10}\frac{2^{rel_i}-1}{\log_2(i+1)}$$

$$NDCG@10=\frac{DCG@10}{IDCG@10}$$

- **Precision@5:** cuenta las posiciones relevantes (grado $\ge 1$) entre las
  primeras cinco y divide por **5 fijo**, incluso con menos de cinco
  documentos recuperados. No usar el número de resultados encontrados como
  denominador ni considerar el grado 2 dos aciertos.
- **DCG@10:** las ganancias son 0 para el grado 0, 1 para el grado 1 y 3 para
  el grado 2.
- **IDCG@10:** la misma suma ordenando los 50 juicios de la consulta de mayor a
  menor y tomando los diez primeros. No construir el ideal a partir del top-10
  recuperado ni de los resultados juzgados de ese sistema. Si $IDCG@10=0$,
  entonces **$NDCG@10=0$**. Una consulta sin resultados
  tiene Precision y NDCG iguales a 0 aunque existan juicios relevantes. Informar
  en el reporte cuántas consultas tienen IDCG cero (`idcg_zero_query_count`),
  contado una vez sobre los qrels compartidos, no ocho veces por sistema.
- **Media macro:** media aritmética de cada métrica por consulta con denominador
  igual a todas las consultas de `queries.csv`, incluso las que no tienen
  resultados o IDCG es cero. No usar promedio micro por documentos.

### Documentos no juzgados y cobertura

En A50/B50/C50 un documento recuperado sin juicio es error de integridad:
los qrels ya contienen toda la matriz consulta × muestra. En A_full/B_full
pueden aparecer documentos válidos fuera de los 50 IDs: son **no juzgados** y
aportan ganancia/relevancia 0 solo al cálculo conservador de métricas. No se
les asigna un juicio humano ni se escribe su grado en qrels. No eliminarlos,
comprimir posiciones ni elevar los resultados posteriores por falta de juicio.

En todos los sistemas se reportan `retrieved_at_10` (filas recuperadas, 0..10),
`judged_at_10` (con juicio explícito, incluso grado 0),
`unjudged_at_10 = retrieved_at_10 - judged_at_10` y
`judged_coverage_at_10 = judged_at_10 / retrieved_at_10`; si no se recupera
ninguno, cobertura = 0. Una fila faltante no es un documento no juzgado.
Se conserva la cantidad recuperada para distinguir cobertura de tamaño del top-10.
La macro de cobertura incluye todas las consultas y no divide sumas globales.

Para el catálogo completo, P@5 es conservadora (límite inferior respecto a
juicios adicionales). NDCG@10 usa IDCG de los **50** juzgados y no un ideal
desconocido del catálogo completo; es una medida parcial con qrels
incompletos, no una estimación garantizada por debajo del NDCG verdadero del
catálogo. Interpretar y comparar junto a cobertura; no atribuir calidad de
relevancia temática a los libros sin juicio.

### Validaciones de integridad antes de calcular

- Cada CSV tiene encabezado exacto, filas completas, UTF-8/LF estricto. Los
  archivos JSONL respetan §6, claves `doc_id,text` únicas, sin duplicados de
  ID; texto es cadena (puede ser vacío). No se utiliza el texto para
  juzgar relevancia. Todos los archivos obligatorios deben existir.
- Consultas identificadas por `Q[1-9][0-9]*`, IDs únicos, texto e intención
  no vacíos. M8 valida estructura, no intenta deducir si la consulta es inglesa
  o adecuada temáticamente (lo garantiza PR 1). Muestra: 50 IDs únicos,
  no vacíos, URLs no vacías, 25 anotadores A y 25 B.
- Qrels con todos y solo los pares esperados, grados literales `0`, `1`, `2`
  (no booleanos, decimales, vacíos, otros grados ni IDs desconocidos), sin
  pares duplicados. No sustituir ningún juicio faltante por 0.
- A50/B50/C50 tienen exactamente los mismos 50 IDs que la muestra; A_full y
  B_full comparten su universo y contienen la muestra. No comparar como si
  fueran válidos universos divergentes. IDs son cadenas no vacías, sin espacios.
- Cada ranking tiene etiqueta de modelo/corpus exacta según nombre del archivo,
  IDs de consulta/corpus existentes y `rank` entero canónico 1..10. Un mismo
  documento o posición no puede repetirse dentro de una consulta y sistema.
  Los rangos deben ser consecutivos desde 1 (se permiten 0..10 filas por
  consulta). Una ausencia final está permitida; saltos internos, rank 0 o
  fuera de corte son inválidos. El archivo solo con encabezado es válido si
  todas las consultas dan cero resultados.
- M7 escribe `score` finito decimal con exactamente seis decimales, puntos,
  sin exponente ni cero negativo (se aceptan valores negativos finitos).
  La secuencia por rank debe estar ordenada por `(-score, doc_id)`: en
  empate, menor ID primero. Validar los ranks de cada consulta, sin
  reordenar por juicio ni reparar un ranking inválido; el orden físico
  de filas entre consultas no afecta las métricas.
- Validar todas las entradas antes de escribir. Leer exclusivamente archivos
  locales; no modificar fuentes ni recalcular rankings. Usar entradas leídas
  y verificadas para generar resultados y huellas sin depender de fecha/equipo.

| Situación | Resultado CLI |
|---|---|
| Esquema, código de consulta, universo, juicio, ranking, score o referencia inválidos, hash/lectura inconsistente, archivo obligatorio ausente o ilegible | `invalid_input`, código 2, ninguna salida nueva |
| Archivo válido y cálculo reproducible | código 0, resumen JSON |
| Fallo de escritura | `write_error`, código 1 |

Sin nuevas dependencias. Preparar los tres archivos completos en un temporal
seguro del mismo directorio antes de reemplazarlos individualmente, publicar
el reporte al final. Los hashes de las salidas del reporte permiten detectar
una corrida interrumpida que mezcle versiones: no declarar éxito si falla
la escritura. No mostrar excepciones completas, rutas locales ni datos
privados. Dos corridas sobre idénticos bytes de entrada generan idénticos
bytes de salida.

## 4. Interfaces con otros módulos

En `src/books_scraping_ri/evaluation.py`:

```python
precision_at_5(ranked_ids: list[str], qrels: dict[str, int]) -> float
ndcg_at_10(ranked_ids: list[str], qrels: dict[str, int]) -> float
evaluate_ranking(ranked_ids: list[str], qrels: dict[str, int]) -> dict
run(project_root: Path) -> int
main(argv: list[str] | None = None) -> int
```

Las tres primeras funciones son puras, con ranking ordenado de IDs distintos y
qrels por consulta; un ID no juzgado aporta grado 0 solo para calcular las
métricas. Admiten colecciones sintéticas de cualquier tamaño para verificar
fórmulas; `run` valida el contrato completo y distingue experimentos.
`evaluate_ranking` devuelve las métricas y los cuatro campos de cobertura
de la fila por consulta sin etiquetas de sistema. Comando desde la raíz:

```bash
uv run --frozen python -m books_scraping_ri.evaluation --project-root .
```

`--project-root` opcional (directorio actual por defecto).
No depende de Ollama, Dense ni embeddings: solo consume los artefactos M7.

## 5. Ejemplos de entrada y salida calculados a mano

Consulta de ejemplo Q1, juicios completos de una colección mínima:
d1=2, d2=1, d3=0. Su ideal (grados 2,1,0) es

$$IDCG@10=\frac{3}{\log_2 2}+\frac{1}{\log_2 3}=3.630929753571\ldots$$

| Ranking | Cálculo | P@5 | NDCG@10 |
|---|---|---:|---:|
| d1, d2, d3 (perfecto) | $DCG=IDCG$; $P@5=\frac{2}{5}$ | 0.400000 | 1.000000 |
| d3, d2, d1 (invertido) | $DCG=\frac{1}{\log_2 3}+\frac{3}{\log_2 4}=2.130929753571\ldots$ | 0.400000 | 0.586883 |
| d1 solamente (ranking corto) | $DCG=3$; $P@5=\frac{1}{5}$ | 0.200000 | 0.826235 |
| sin resultados | cero recuperados, juzgados y cobertura | 0.000000 | 0.000000 |
| x, d2, d1 (catálogo completo; x sin juicio) | DCG igual al invertido; cobertura $\frac{2}{3}$, no juzgado 1 | 0.400000 | 0.586883 |

Todos son ejemplos sintéticos, no resultados de M7. En Q2, si todos los grados
son 0, el IDCG es 0 y Precision/NDCG son 0 por definición, aun si hay resultados.
Si el sistema devuelve el ranking invertido de Q1 y ningún resultado para Q2,
la macro sobre esas dos consultas ilustrativas es $P@5=0.2$ y
$NDCG@10=0.293441335718\ldots$ (no se elimina Q2). Los fixtures del comando
conservarán ≥5 consultas y exactamente 50 IDs aunque estos ejemplos puros
usen tres documentos.

## 6. Criterios de aceptación verificables

- [x] PR 1 de #30 congeló consultas/qrels y registro independiente antes de rankings reales.
- [x] PR 2: primer commit contiene solo esta especificación, enlazada en #30
      antes de escribir código.
- [x] Ocho sistemas evaluados por consulta y macro con los mismos qrels
      completos; cobertura top-10 y limitación de catálogo completo explícitas.
- [x] Fórmulas producen resultados de §5 y ejemplos manuales independientes;
      no excluir consultas vacías, IDCG cero, docs sin juicio ni ranks finales ausentes.
- [x] Validaciones de §3 y errores sin sustituir entradas ni exponer detalles
      personales; salida consistente y reporte con huellas reproducibles.
- [x] Dos corridas idénticas byte a byte; `uv run --frozen ruff check .`,
      `uv run --frozen ruff format --check .`, `uv run --frozen pytest -q`
      pasan sin red ni modelos. Firma/contrato documentados en diccionario y README.
- [x] `tests/test_reviewer_m8.py` aportado de forma independiente por A y
      contrastado con ejemplos calculados manualmente; fila M8 de
      `docs/review_log.md`, CI verde y aprobación argumentada de A antes de main.

## 7. Casos de prueba previstos

### Pruebas propias del desarrollador

- Ganancias 0/1/2 y descuento; ranking perfecto/invertido, menos de 5/10,
  relevante en rank 6/10 fuera/dentro del corte, IDCG cero y ranking vacío.
- IDCG incluye juicios no recuperados; promediar todas las consultas, sin
  redondeo intermedio; un grado 2 es un acierto P@5.
- Catálogo completo: unjudged entre resultados mantiene ranks; grado cero
  explícito cuenta como juzgado; cobertura cero sin filas, 2/3 con tres filas,
  top-10 íntegramente no juzgado. Muestra no admite resultados sin juicio.
- Fixture de integración de 50 IDs y ≥5 consultas, 8 CSV y un query sin filas;
  CSV solo encabezado, esquema/valores/nombres exactos, cardinalidades y
  resultados verificables. Comprobar huellas, orden, dos ejecuciones
  idénticas y entradas intactas.
- Errores de duplicado en consulta/qrels/rank/doc, juicio ausente/ajeno/grado
  inválido, rank no consecutivo o >10, score no finito/formato inválido,
  desempate incorrecto, etiqueta y referencia incorrectas, corpus
  desalineados, archivo omitido y fallo de escritura; sin red.

### Pruebas independientes previstas para el revisor

- A aporta fixture propio con cálculo manual de Precision y NDCG, incluyendo
  ranking perfecto/invertido, IDCG cero, menos de diez resultados, unjudged,
  macro con consulta ausente y top-10 con grados 0/1/2.
- A verifica cobertura, IDCG de todos los qrels, corte fijo, formato,
  conservación de entradas, errores y determinismo sin red ni modelos.
  Las pruebas irán en `tests/test_reviewer_m8.py` vía PR a la rama del
  módulo, integrado por B; no sustituye la revisión formal de A.
