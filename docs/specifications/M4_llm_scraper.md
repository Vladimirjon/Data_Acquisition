# Especificación — M4: Extractor LLM y enriquecimiento semántico

- **Módulo:** `M4`
- **Issue vinculado:** [#17](https://github.com/Vladimirjon/Data_Acquisition/issues/17)
- **Responsable (Desarrollador):** `B (Almejandro04)`
- **Revisor:** `A (Vladimirjon)`
- **Requisitos cubiertos:** R3, R5, R9, R13, R15, R17, R18, R19, R30, R44, R46, R53–R61, R85.

## 1. Propósito

Aplicar extracción literal por LLM sobre las mismas 50 fichas fijadas en M2, con verificación independiente de evidencias y enriquecimiento semántico separado. Las salidas constituyen entradas para M5 (comparación) y M6 (corpus), sin consultar anotaciones ni resultados de M3.

## 2. Entradas, salidas y tipos

### Entradas

- `data/gold_standard/sample_50.csv`: exactamente 50 identificadores únicos, con URL y anotador; no modificar.
- `data/processed/urls.csv` y `data/processed/crawl_log.csv`: vincular identidad/URL a una captura vigente de M2 según §2 del diccionario. Verificar tamaño y SHA-256 de los mismos bytes utilizados, ruta relativa esperada y UTF-8 estricto.
- `data/raw/books/<doc_id>.html`: HTML local íntegro, no descargar ni modificar. El prompt de extracción recibe el HTML, no los valores obtenidos por M3. Para enriquecimiento se leen solo título y descripción literal del HTML, según §4.2.
- Configuración local de Ollama en loopback; no servicios remotos ni claves de pago. El modelo candidato es `qwen3:4b-instruct` (cuantización Q4_K_M, 4B parámetros). Confirmar etiqueta, digest, versión instalada y rendimiento mediante fixtures sintéticos o fichas excluidas de la muestra; congelar modelo, prompt y parámetros antes de procesar las 50.
- Propuesta inicial: temperatura 0, seed fijo 42, contexto 16384 tokens, máximo de salida 3072 tokens para extracción / 1024 para enriquecimiento, timeout inicial por intento 180 s (ajustado a 600 s en desarrollo antes de congelar), ejecución secuencial. Ajustes únicamente durante desarrollo en datos no evaluados; registrar los parámetros efectivos y cualquier cambio previo a la congelación. No truncar silenciosamente HTML ni respuesta; documentar errores de límite.

### Salidas

Los tres artefactos, UTF-8 sin BOM y LF, se escriben con orden estable de la muestra y exactamente los mismos 50 identificadores, incluyendo fallos. Ver [diccionario §§3–4](../data_dictionary.md).

- `data/processed/books_llm.csv`: 13 columnas exactas: doc_id, book_id, title, category, description, price, currency, rating, available_stock, number_of_reviews, image_url, source_url, scraped_at. Identidad, procedencia y fecha UTC asignadas por código. Nulos como cadena vacía, precio decimal de dos posiciones, UPC cadena, cero no equivale a ausencia.
- `data/processed/llm_evidence.jsonl`: las 10 claves superiores y mapa de diez campos exigidos en §4.1; cada evidencia indica valor, cita, presencia en HTML y correspondencia. Para valores descartados/nulos, las cuatro propiedades son null.
- `data/processed/books_enriched.jsonl`: las 14 claves de §4.2. Temática principal, secundarias, palabras clave y público probable, con evidencia por cada valor no vacío. Las inferencias jamás modifican el CSV literal.
- Registro reproducible de modelo y digest, versión de Ollama/cliente, prompts exactos y su versión, parámetros, hardware CPU/GPU/RAM sin rutas personales, duración total y fecha. Por documento (separado por extracción y enriquecimiento): latencia acumulada incluyendo preparación/validación/reintentos, reintentos y tokens agregados de los intentos si están completos; null si no se dispone de una medida completa. Sin tarifa API, pero sí consumo de recursos locales; no estimar costos no medidos. Documentar conteos de estados y UPC duplicados sin borrar filas.

## 3. Precondiciones, restricciones y errores

- Antes del primer código, publicar esta especificación como único archivo del primer commit y enlazarla en #17.
- Congelar el conjunto de 50; ni el prompt ni los validadores se ajustan tras observar sus resultados. La exploración usa exclusivamente fixtures sintéticos o identificadores no incluidos en la muestra; registrar el conjunto usado para diagnóstico.
- No abrir `books_classical.csv` ni `gold_extraction.csv` para M4. Automatizaciones de pruebas no invocan red ni Ollama.
- El modelo recibe una instrucción de sistema que separa datos de instrucciones; el HTML se transmite como dato delimitado/serializado, no se sigue texto, enlaces, scripts ni órdenes de la ficha. No se habilitan herramientas del modelo. La salida se pide con un esquema JSON explícito y se verifica otra vez en Python; el prompt no sustituye la validación.
- Esquema literal: objeto con las diez claves requeridas sin extras, cada una contiene `value` (tipo correspondiente o null) y `quote` (cadena literal o null). Validación estricta; no convertir cadenas en números, booleanos en enteros ni regenerar valores desde un selector. Precio no negativo, finito y representable a dos decimales, moneda ISO 4217, rating 1–5, existencias/reseñas enteros no negativos, imagen HTTPS absoluta del sitio. Normalizar solo representación contractual (espacios, decimal y URL), jamás reparar contenido inventado.
- La cita no vacía debe encontrarse en el HTML local como fragmento o atributo literal, o en su texto visible con decodificación HTML/normalización de espacios documentada. Verificar relación campo-valor de forma independiente, atendiendo al contexto de la ficha principal y excluyendo recomendaciones. Comparar texto completo para título/descripción, fila correspondiente para UPC/reseñas, moneda y decimal dentro del precio con impuestos, clase de valoración, cantidad disponible y resolución de URL de portada. No sustituir el valor del modelo por el encontrado en HTML. Si no se prueba correspondencia, marcar `supports_value=false`; una cita existente por sí sola no acredita el valor.
- Para enriquecimiento, el modelo devuelve los cuatro atributos y evidencia por valor (literal de título o descripción, campo origen), agrupados como arrays de objetos valor/cita/campo para evitar duplicación. Los escalares tienen hasta un elemento, temas secundarios hasta tres y palabras clave hasta cinco. El código normaliza la representación al esquema del JSONL sin inventar valores. Verificar pertenencia al texto correspondiente y relación conservadora del fragmento con cada inferencia; descartar afirmaciones externas o sin respaldo, y documentar que este filtro no demuestra verdad semántica general. No completar valores ausentes. Los valores sin soporte quedan vacíos en enriquecimiento.
- Política: hasta dos reintentos adicionales por documento y etapa ante error transitorio, estructura inválida, validación parcial o sin respaldo; no se reintenta por nulos legítimos. Cada reintento conserva el mismo contrato y no recibe valores correctos; usar diagnóstico fijo sin texto de excepción o de salida. Límite de tres intentos; estado y datos corresponden al último intento. Si falta captura válida, no llamar al modelo, emitir error y conservar el identificador.
- Literal: valid si estructura correcta y valores respaldados/nulos legítimos; partial si al menos un valor de tipo y rango válidos se conserva y hay valores descartados o sin respaldo. Conservar valores de tipo/rango válidos aunque no tengan respaldo, marcándolos explícitamente, para que M5 mida errores. invalid si estructura incorrecta o todos los valores emitidos se descartan; error por fallo de ejecución. En invalid/error, vaciar todos los campos literales. Para nulos detectados como omisiones (sin reparar) registrar diagnóstico conforme al contrato y no confundirlos con ausencia legítima.
- Enriquecimiento: valid si todos los valores presentes se respaldan o son nulos legítimos; partial si se conserva al menos un valor y se descarta otro; invalid si estructura errónea o todos los valores emitidos se descartan; error por ejecución. invalid/error, escalares null, listas vacías y evidencia {}.
- Si el manifiesto o la muestra son inválidos (duplicados, identificadores inexistentes o incompatibles), abortar antes de producir resultados. Preparar los tres artefactos temporales, comprobar esquemas y cobertura y reemplazar los archivos al terminar; reportar fallo de escritura sin presentar una corrida incompleta como válida. No sobreescribir fuentes M1/M2 ni las anotaciones.

## 4. Interfaces

`src/books_scraping_ri/llm_scraper.py` expone un punto de entrada CLI (`python -m books_scraping_ri.llm_scraper`), una función de orquestación con raíz del proyecto, configuración y transporte inyectable, y validadores separados para extracción literal y enriquecimiento. Un transporte local real usa el grupo opcional `llm` ya definido; fixtures inyectan respuestas o excepciones. No importar cliente Ollama para ejecutar tests simulados. No duplicar interfaces de manifiesto o captura; reutilizar contratos de M1/M2 sin depender del CSV de M3.

M5 consume las 50 filas, los indicadores de evidencia y la latencia; M6 consume los valores explícitos e inferidos según las políticas de sus módulos. Ningún fallo reduce el universo de evaluación.

## 5. Ejemplo ilustrativo

HTML: `<h1>Example Atlas</h1>` y `<p class="price_color">£12.30</p>` dentro de la ficha principal. El modelo propone title=Example Atlas, quote=«Example Atlas»; price=12.30, quote=«£12.30»; currency=GBP, quote=«£12.30». Si propone rating=5 con una cita que solo pertenece a una recomendación ajena, conserva el 5 si es de tipo y rango válidos, pero marca `supports_value=false` y resultado parcial. Si no existe descripción, null no se transforma en un texto inventado. Un error de transporte agotado deja una fila con identidad y diez vacíos. Para enriquecimiento, inferir «Astronomía» a partir del título genérico «Example Atlas» sin evidencia suficiente se descarta.

## 6. Criterios verificables

- [x] Primer commit exclusivamente de esta especificación y enlace en #17 antes de código.
- [x] Se deja evidencia de la selección y congelación del modelo/prompt sin ver las 50 fichas de evaluación ni sus respuestas.
- [x] Los tres artefactos cumplen los esquemas, los cuatro estados y conservan los 50 doc_id, incluso en caso de error; no se mezclan literal e inferencia.
- [x] Una cita inexistente o incongruente no se marca respaldada; valores explícitos no sustentados se conservan según §4.1 para medirlos.
- [x] Metadatos registrados, sin costos de API y con hardware/tiempo local.
- [x] Pruebas offline propias y revisión independiente de A, CI verde sin servidor Ollama; `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .`, `uv run --frozen pytest -q`.
- [x] Registro M4 en `docs/review_log.md` con resultados verificables y revisión argumentada.

## 7. Casos de prueba previstos

### Propios

- Estructura válida; campos nulos genuinos y cero observado; UPC alfanumérico con ceros iniciales; precio £ y URL relativa citada con salida absoluta; título/descripción largos y Unicode.
- JSON ilegible, clave omitida/excedente, booleano en entero, valores fuera de rango; comprobar que no se reparan.
- Cita ausente, cita existente de otro campo o de producto recomendado, precio/moneda incoherentes, descripción resumida, rating por clase, UPC no coincidente.
- Enriquecimiento con cita inventada, fuente equivocada, inferencia no justificada, listas mixtas; estado y metadatos de descarte.
- Timeout y error persistente: límite de reintentos, suma de tiempos/tokens, estado del intento final; no repetir nulos legítimos.
- HTML con órdenes incrustadas; verificar separación de mensajes, sin herramientas ni acceso externo; salida inventada no obtiene respaldo.
- Captura faltante o alterada, muestra duplicada, log inconsistente; cobertura de tres artefactos y ausencia de acceso a archivos de M3/gold.
- Prueba de integración de 50 identificadores de prueba; formato CSV/JSONL, orden, cobertura, rutas relativas, errores redactados y transporte simulado.

### Independientes (A)

`tests/test_reviewer_m4.py`: JSON inválido, tipo incorrecto, valor inventado, evidencia incongruente, campo ausente, timeout e instrucciones dentro del HTML; respuestas simuladas sin red. A podrá ampliar los escenarios y aportará su propia prueba por PR hacia esta rama; B integra las pruebas y A revisa el PR final.

## 8. Congelación del método (22 de diciembre de 2026)

- Modelo `qwen3:4b-instruct`, digest `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`; Ollama 0.40.25, cliente Python 0.6.5. ASUS VivoBook X1502VA, Intel Core i5-13420H, 32 GB RAM, inferencia 100% CPU. Tamaño del modelo descargado: 2,5 GB; carga reportada por Ollama: 5,1 GB.
- Desarrollo: fixture `tests/test_llm_scraper.py` y la ficha `book_8496bf8dba16`, identificador comprobado fuera de la muestra. No se consultaron las otras 50 fichas, M3 ni el gold. En v1 el modelo confundió precio; v2 tuvo 9/10 campos respaldados en el ejemplo sintético, pero el HTML real agotó 180 s. V3 completó la ficha de desarrollo en 157,484 s (3036/770 tokens) para literal, con 7/10 campos respaldados y tres incidencias (moneda, cita de stock e imagen); enriquecimiento parcial en 60,938 s (373/503 tokens), conservó tema principal y público y descartó inferencias no sustentadas. Estos resultados son de desarrollo, no métricas de evaluación.
- Se congela `literal-v3`, `enrich-v3` y el esquema compacto de evidencia; temperatura 0, seed 42, contexto 16384, máximos 3072/1024 tokens y tiempo de espera de 600 s por intento. Se fija **un reintento adicional** (máximo dos intentos por etapa), dentro del máximo de la especificación, para limitar duración de CPU; sin correcciones de contenido. El objetivo es medir el comportamiento y preservar fallos, no garantizar perfección del modelo.
- Ejecución: `python -m books_scraping_ri.llm_scraper --max-retries 1 --hardware "Intel Core i5-13420H; 32 GB RAM; CPU"`. El reporte conserva el prompt, esquema, diagnóstico de reintento y parámetros efectivos; prohibidos ajustes después de observar resultados de la muestra.


### Corrección del verificador posterior a la congelación (23 de diciembre de 2026)

- Revisión de A en PR #54 y pruebas independientes del PR #55 integradas en la rama. Se corrige la presencia de citas con entidades HTML: HTML original o texto visible normalizado y decodificado, no HTML reserializado. Se rechazan respuestas con sustitutos Unicode aislados, se registran explícitamente temperatura 0 y `think=False` y el valor predeterminado de reintentos pasa a uno (el congelado).
- `python -m books_scraping_ri.m4_review revalidate` utiliza los pares valor/cita ya almacenados, verifica las huellas y las capturas, conserva errores ajenos a la cita y no llama al modelo. Cambiaron solo `book_7e8475a63feb` (valid) y `book_f8e15b2dd641` (partial por descripción). 28 valid, 20 partial, 2 error; 456 respaldados, 18 sin respaldo, 26 nulos. CSV literal idéntico, SHA-256 `88a7c4ad9895e4c53ba48ae5c60b4770ef7fabdbd7b6b9d701236aae8b92526b`. Cambio del verificador, no de lo extraído.
- `extract_document` es la interfaz pública para las variantes de robustez de M5. El verificador localiza regiones por clases/identificadores CSS conocidos: en variantes que los renombren puede devolver `supports_value=false` aunque el modelo acierte; no se adapta el método a las variantes.
- Por solicitud de A se compara una propuesta de enriquecimiento v4 con v3 en cinco fichas excluidas de la muestra, elegidas reproduciblemente con semilla 20261223, misma configuración congelada y con las respuestas crudas de ambos. No se consulta Gold ni M3. La elección se decide tras contrastar etiquetas, cobertura y respaldo semántico, antes de repetir enriquecimiento de las 50; jamás se repite la extracción literal.

- Criterio cualitativo previo a la comparación: elegir v4 solo si conserva más campos con justificación visible, usa etiquetas breves que resumen (no oraciones copiadas), ningún tema o público es ajeno al libro y no introduce cambios en el CSV literal. Cinco casos no permiten una conclusión estadística ni generalizar la exactitud; la cita demuestra origen, no validez de la inferencia.


### Evaluación de la propuesta semántica v4 (23 de diciembre de 2026)

Comando: python -m books_scraping_ri.m4_review compare. Se ejecutó una comparación secuencial en cinco IDs elegidos por random.Random(20261223).sample(sorted(ids_disponibles - ids_muestra), 5). Solo se consultó el CSV de selección para excluir las 50 y las capturas verificadas del HTML; no se consultaron anotaciones ni M3. El resultado completo, fuentes (título y descripción), prompts, citas, salidas de ambos validadores, estadísticas de cada etapa y 19 respuestas crudas se conserva en [data/processed/m4_enrichment_comparison.json](../../data/processed/m4_enrichment_comparison.json). Digest completo, Ollama 0.40.25, cliente 0.6.5, seed 42, temperatura 0, contexto 16384, límite 1024 tokens, timeout 600 s y un reintento adicional idénticos a la corrida congelada. No se ajustó el prompt durante esta comparación. Se comprobó que el archivo contiene exactamente los cinco IDs excluidos, ambas versiones por ID y 19 respuestas no vacías, sin rutas personales ni patrones de credenciales; SHA-256 438c4d8633dbbe77b416f8a7964297b0c7ca258c439700e147985bf4b720d876.

| ID / título | Valores retenidos v3 / v4 | Campos no vacíos v3 / v4 | Estado v3 / v4 | Revisión cualitativa |
|---|---:|---:|---|---|
| book_bace8c8df550 / The Girl You Left Behind | 9 / 5 | 4 / 4 | partial / partial | V4 copia una pregunta del texto como tema principal, y confunde a las dos protagonistas con el público probable. V3 también infiere público joven femenino a partir de protagonistas. |
| book_997f46b04b1d / Hide Away | 9 / 8 | 4 / 4 | partial / partial | V4 copia "Eve Duncan is back" en vez de abstraer el género o conflicto; pierde dos temas secundarios y gana una keyword. El público "fans" sí aparece, pero es genérico. |
| book_8f5adedd8257 / Manuscript Found in Accra | 2 / 5 | 1 / 2 | partial / partial | V4 agrega tres temas secundarios coherentes con ansiedad, deseos y vida cotidiana; ambos conservan vacío el principal y público. |
| book_b964f70aae87 / Girl Online On Tour | 6 / 10 | 2 / 4 | partial / valid | V4 incorpora tema principal y secundarios pertinentes, pero "young adults" cita solamente una pregunta sobre equilibrar vida y amor durante el tour; no justifica el grupo etario. El estado valid no verifica esa inferencia. |
| book_10d27fb60b32 / The Communist Manifesto | 2 / 7 | 2 / 4 | partial / partial | V4 aporta temas de teoría política, clases y explotación/revolución, y público interesado en teoría política razonable según el contenido; la cita "landmark text" es débil por sí sola para "continuing influence", aunque el contexto sí lo afirma. |
| **Total** | **28 / 35** | **13 / 18** | **5 partial / 4 partial, 1 valid** | **Más cobertura en v4, sin cumplir el criterio de etiquetas ni inferencias respaldadas.** |

Los tiempos acumulados de las cinco etapas fueron 864,048 s para v3 y 632,233 s para v4 (1496,281 s de inferencia/validación; 19 intentos en total, todas las respuestas crudas no vacías). Los conteos son de valores conservados por el validador y campos no vacíos (máximo 20 por versión); no son medidas de exactitud. La revisión de las inferencias fue asistida por IA sobre las fuentes locales, sin una anotación humana independiente.

**Decisión: conservar enrich-v3.** V4 mejora cobertura pero no supera el criterio previo: en al menos dos casos atribuye un público probable que la evidencia no justifica, además de etiquetas copiadas. V3 sigue teniendo limitaciones (confunde público con personajes, rechaza sinónimos válidos y puede vaciar campos); no se corrige contenido después de la congelación. No se reejecutó enriquecimiento de las 50 ni extracción literal. Se mantiene el contrato de v3, la implementación v4 queda únicamente como candidato reproducible para comparar, y el PR #55 conserva sin modificar su prueba de tema abstracto que falla mientras siga v3; se solicita a A acordar su ajuste antes de declarar la suite completa en verde. A acordó retirarla porque v4 no cumplió el criterio, y el ejemplo de §4.2 del diccionario se ajustó a v3.
