# Especificación — M2: Descarga de fichas y muestra reproducible

- **Módulo:** `M2`
- **Issue vinculado:** [#8](https://github.com/Vladimirjon/Data_Acquisition/issues/8)
- **Responsable (desarrollador):** B (`Almejandro04`)
- **Revisor:** A (`Vladimirjon`)
- **Requisitos cubiertos:** R1, R2, R7, R8, R13, R15, R17, R18, R30, R33–R41, R49 y R85 de [REQUISITOS.md](../../REQUISITOS.md).
- **Estado:** integrado en `main` (PR #49). Semilla fija `20261220` y regla v1 [acordadas en #8](https://github.com/Vladimirjon/Data_Acquisition/issues/8#issuecomment-7935131588).

## 1. Propósito

Descargar los HTML originales de las fichas identificadas por M1 y conservar su procedencia. La captura vigente y su log alimentan M3; una muestra fija de 50 fichas habilita M4 y la anotación manual. M2 no descarga imágenes, no extrae atributos del dataset final y no realiza anotación.

## 2. Entradas, salidas y tipos de datos

### Entradas

- `data/processed/urls.csv`: `doc_id,source_url,catalogue_url,discovered_at`, según el [diccionario §1](../data_dictionary.md). Se valida el manifiesto antes de la primera petición.
- En reanudación, el log anterior, los HTML locales y, si existe, `data/processed/m2_run_state.json`; el operador aporta `resume_reason` cuando la corrida previa quedó incompleta o en progreso. Para generar la muestra se usa únicamente la captura vigente y una semilla entera acordada.

### Salidas

- `data/raw/books/<doc_id>.html`: bytes originales recibidos, sin recodificar ni transformar.
- `data/processed/crawl_log.csv`: `doc_id,source_url,final_url,status,http_status,fetched_at,elapsed_ms,bytes,html_path,sha256,error`, en ese orden. Registra cada intento de red de una ficha, incluidos reintentos fallidos, y una fila por reutilización verificada. Los saltos permitidos no se cuentan como intentos aparte. El chequeo de robots no se atribuye a ningún libro.
- `data/processed/m2_run_state.json`: objeto JSON UTF-8/LF persistido atómicamente antes de adquirir y al finalizar, con estado de ejecución, causa de parada, marcas UTC, decisión de reanudación y, al terminar, estado de robots y resumen. Contrato en [diccionario §2.1](../data_dictionary.md#21-estado-de-ejecución---dataprocessedm2_run_statejson-m2).
- Resumen de corrida: al terminar o detenerse, reportar por separado `N` (URLs únicas del manifiesto), `V` (capturas vigentes verificadas), `N − 1000` (diferencia del manifiesto frente al catálogo esperado), `N − V` (pendientes) y `V/N` (cobertura). Si hay parada, preservar su causa y distinguir fichas no alcanzadas de las ya intentadas pero sin captura válida. Una ficha cuya descarga nueva falló sigue contando si su captura previa continúa verificable. Captura completa significa `V = N`; cualquier diferencia frente a 1000 se justifica por separado.
- `data/gold_standard/sample_50.csv`: `doc_id,source_url,annotator`, 50 filas únicas ordenadas por `doc_id`, 25 de A y 25 de B. Los dos CSV usan UTF-8 sin BOM, LF y campos vacíos para datos ausentes.

## 3. Precondiciones, restricciones y comportamiento ante errores

- Requerir un manifiesto no vacío, con encabezado exacto, IDs consistentes con la URL canónica de cada ficha y correspondencia uno a uno entre ambos. Ante duplicados, colisión, URL fuera de alcance o esquema incorrecto, abortar antes de la red con una causa fija.
- Un único ejecutor coordinado por equipo. Usar el `Fetcher` existente y respetar [CP-1](../architecture.md#6-revisión-de-robotstxt-y-política-de-solicitudes): HTTPS y destinos permitidos, robots, espera mínima de un segundo entre peticiones al host, timeouts de 10 s de conexión y 10 s de lectura y hasta dos reintentos con esperas de 2/4 s cuando procedan; respetar `Retry-After` y las causas de parada del fetcher. Si la espera exigida supera 30 s, detener la corrida en vez de acortarla. No implementar una segunda política ni sortear bloqueos.
- Registrar los estados y campos vacíos del [diccionario §2](../data_dictionary.md#2-log-de-adquisición--dataprocessedcrawl_logcsv-m2). `final_url` conserva el destino final saneado; en `redirect_rejected` conserva el destino rechazado saneado si se puede analizar. Se deja vacío en `timeout`, `connection_error`, `skipped_existing` o si el destino no se puede analizar. Sin credenciales, query, fragmentos, rutas absolutas locales ni texto crudo de excepciones. Conservar códigos inesperados de tres dígitos (100–999) recibidos; los 600–999 no son éxitos y no deben invalidar el historial al releerlo.
- Validar HTTP 200 y `text/html`; en los bytes HTML exigir un título no vacío en `.product_main h1`, la tabla de información con fila `UPC` y cierre explícito de `body` y `html` (sin distinguir mayúsculas), como controles mínimos contra páginas ajenas o respuesta truncada. Una ficha puede ser válida sin descripción ni categoría. Verificar los controles con fixtures de ficha válida y truncada antes de la captura real; no extraer atributos para el dataset de M3/M4.
- Escribir los bytes originales en un temporal del mismo directorio que el destino. Verificar estructura, tamaño y SHA-256 leyendo ese temporal; reemplazar el destino de forma atómica solo si pasa. Un fallo previo al reemplazo o del reemplazo produce `write_error`, conserva el HTML anterior y deja `bytes`, `html_path` y `sha256` vacíos en esa fila.
- **Vigencia y reanudación.** Tomar la última fila `ok` o `skipped_existing` de cada `doc_id`, en orden de registro. Verificar ruta esperada `data/raw/books/<doc_id>.html`, tamaño y SHA-256; si la candidata es `ok`, esa fila basta. Si es `skipped_existing`, la última fila `ok` anterior debe respaldar esos mismos valores. Un fallo posterior no anula esa captura si todavía coincide. No buscar una fila histórica alternativa si la candidata más reciente no coincide. Si el archivo falta, difiere o no tiene respaldo, se vuelve a solicitar conforme a CP-1. Si el archivo se reemplazó pero se interrumpió el registro, solo se reutiliza cuando el archivo sigue coincidiendo con la última captura respaldada; si cambió, no se reconstruye un `ok` a partir del archivo local. Una actualización explícita vuelve a solicitar incluso una ficha vigente, pero un fallo de red no borra su HTML.
- **Persistencia del log.** Por cada ficha incorporar al CSV, en orden, los intentos que devolvió el fetcher y el resultado de almacenamiento de su último intento exitoso. Guardar el lote de filas mediante temporal y reemplazo atómico del CSV, conservando el historial previo sin recortarlo. Tras reiniciar, no fabricar filas de intentos que no alcanzaron a persistirse ni copiar filas anteriores como si fueran nuevas. Si no se puede persistir el log, detener y marcar la corrida incompleta; el archivo publicado sin registro se reconcilia según la regla de vigencia. Si un log previo tiene esquema incorrecto o filas corruptas, detener y pedir revisión, no repararlo en silencio.
- **Estado de ejecución.** Si la corrida previa consta como `in_progress` o `incomplete`, exigir motivo explícito antes de adquirir. Opciones: `reviewed_policy`, `local_failure_resolved`, `interruption_recovered` y `retry_pending`. Si la causa previa no es nula, `write_error` o `crawl_log_write_error`, aceptar únicamente `reviewed_policy`; nunca reanudar automáticamente tras un bloqueo. Si el JSON es ilegible o presenta estado inválido, abortar. El estado es evidencia de control, no sustituye el log ni los hashes.
- No generar ni sustituir la muestra oficial si falta la semilla acordada, si no hay 50 capturas vigentes, si no existen al menos dos categorías identificables o si no hay una ficha sin descripción. La generación es explícita y separada de la corrida de descarga.

## 4. Interfaces con otros módulos

Firmas públicas propuestas para `src/books_scraping_ri/downloader.py`:

```python
download_books(
    project_root: Path, *, refresh: bool = False, resume_reason: str | None = None
) -> DownloadSummary
build_sample(project_root: Path, *, seed: int) -> list[SampleRow]
```

`DownloadSummary` expone contadores, cobertura y causa de parada; `SampleRow` contiene los tres campos de §5.1. La escritura de la muestra es explícita, después de validar sus 50 filas. Para pruebas se podrán inyectar sesión HTTP, reloj y pausa. La CLI exige `--execute` para adquirir y admite `--resume-reason` con los valores de §3; `--freeze-sample SEED` es independiente y no acepta opciones de adquisición.

`Fetcher.fetch(url)` aporta `response`, `attempts` y `stop_cause`. M2 conserva la clasificación y los campos de cada intento y convierte solo el último `ok` en `write_error` si falló la escritura o el reemplazo del HTML. `stop_cause` va al resumen tal como lo reporta el fetcher, sin una fila sintética adicional. Si `Retry-After` obliga a parar, no alterar el estado del intento registrado: el HTTP 429 es `blocked`, con causa `rate_limited`; `retry_delay_exceeded` es motivo de parada, no estado del CSV. Si falla el log, el resumen distingue ese fallo local de una parada dictada por el fetcher. M1 entrega el manifiesto; M3 usa las capturas vigentes y M4 la muestra, conforme a los [contratos §1, §2 y §5.1](../data_dictionary.md).

## 5. Ejemplos y selección de la muestra

- **Cobertura:** con tres URLs únicas, dos capturas verificadas y una ficha con 404 sin respaldo, la cobertura es 2/3 y queda una pendiente. Si esa ficha conserva una captura anterior verificable pese al 404, quedan 3/3 y ninguna pendiente.
- **Log:** timeout seguido de descarga guardada → `timeout, ok`. HTTP 429 recuperado tras la espera → `blocked, ok`. HTTP 200 con fallo de escritura → una fila `write_error`, no una `ok` adicional.

### Regla de selección (versión `v1`)

1. Usar solo capturas vigentes, ordenadas por `doc_id`. Leer del HTML local la categoría del enlace `ul.breadcrumb li:nth-of-type(3) a` solo si respeta la estructura `Home > Books > categoría > título`. Normalizar espacios y comparar sin distinguir mayúsculas. Un enlace ausente o vacío no cuenta como categoría conocida. Para la reserva «sin descripción», exigir ausencia de `#product_description` en una ficha válida. Si el encabezado existe pero su párrafo no se puede leer, no inferir ausencia. Estos criterios se apoyan en los [selectores observados del diccionario](../data_dictionary.md#8-selectores-css--xpath-descubiertos) y no dependen de M3/M4.
2. Barajar la lista ordenada con un generador local `random.Random(seed)`. Reservar la primera ficha sin descripción en el orden barajado y contabilizar su categoría si es conocida. Recorrer el resto, tomando la primera ficha por categoría conocida aún no representada hasta representar 25 categorías distintas, incluida la de la ficha reservada si es conocida, o agotar las categorías conocidas. Después completar hasta 50 fichas con las no seleccionadas, en el mismo orden barajado y sin filtrar por categoría. En el universo oficial, esto reserva 25 plazas para categorías distintas y deja 25 para el relleno; el resultado final puede incluir más de 25 categorías. Validar 50 IDs únicos, al menos dos categorías y la ficha reservada.
3. Asignar A a las primeras 25 fichas seleccionadas y B a las 25 siguientes, **antes** de ordenar por `doc_id`. La operación explícita de congelación verifica los 50 registros y persiste el CSV de tres columnas con temporal y reemplazo atómico. En caso de fallo no sustituye la muestra anterior.
4. Documentar en la especificación final y en la evidencia del PR la semilla acordada, versión exacta de Python, versión de la regla y huella del universo. La huella es el SHA-256 de un listado CSV UTF-8/LF ordenado por `doc_id`, con encabezado `doc_id,source_url,sha256` y una fila por captura vigente. Enlazar en el PR el commit inmutable que contiene el manifiesto, el log y los HTML utilizados. A verificará esa huella y regenerará la muestra para comparar el **CSV completo byte a byte**, incluidas las asignaciones.

### Evidencia de la muestra congelada

- Captura y muestra: [commit 8b85aa6](https://github.com/Vladimirjon/Data_Acquisition/commit/8b85aa672a0c72316f36ce16e05c50a877bfd948).
- Universo: 1 000 URLs y 1 000 HTML vigentes verificados; 0 pendientes. Fin de la captura: 2026-12-21 23:53:55 UTC.
- Reproducción local sin red: `uv run --frozen python -m books_scraping_ri.downloader --freeze-sample 20261220`. Python `3.12.13`; regla `v1`.
- SHA-256 del universo: `65a6a365ca394780dc13f0a706b21a430b13695c2eb0c84ae683ac3f23f518da`.
- SHA-256 del CSV: `1884e1418aed97132eec809f34704d625583a04fdf3fbdac8f428447bfebd118`.
- Resultado: 50 fichas distintas, 25 para A y 25 para B, 25 categorías en total (10 aparecen más de una vez) y una ficha sin descripción. Dos generaciones locales produjeron el mismo CSV; A la reprodujo de forma independiente sobre `fc58f4b`, con la misma huella del universo y el mismo CSV ([revisión del #49](https://github.com/Vladimirjon/Data_Acquisition/pull/49)).

## 6. Criterios de aceptación verificables

- [ ] El primer commit de la rama contiene únicamente esta especificación y queda enlazado en #8 antes de escribir código.
- [ ] La captura del manifiesto de M1 es completa (`V = N`); para cada ficha coinciden ruta, tamaño y SHA-256 con la última captura vigente. Se conservan los fallos y se explican diferencias frente a 1000.
- [ ] A regenera el CSV completo byte a byte usando el universo verificable, la semilla acordada y la versión documentada; comprueba 50 IDs vigentes, varias categorías, al menos una ficha sin descripción y reparto 25/25.
- [ ] `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .` y `uv run --frozen pytest -q` pasan; las pruebas no usan red real.
- [ ] El PR de B a `main` incluye la captura y la muestra, enlaza `Closes #8`, tiene CI verde y aprobación argumentada de A. Incluye las pruebas independientes en `tests/test_reviewer_m2.py`, que B integra desde la rama del revisor, y la trazabilidad en `docs/review_log.md` según el flujo del repositorio.

## 7. Casos de prueba previstos

### Pruebas propias del desarrollador

- Manifiesto vacío, duplicado, colisión o URL inválida: error antes de la primera solicitud.
- Ficha válida sin descripción frente a HTML truncado: la primera se conserva, el segundo no.
- Fallo antes del reemplazo: conserva HTML anterior y escribe `write_error`. Interrupción entre reemplazo y log: con bytes distintos se vuelve a solicitar; con bytes idénticos y respaldo se reutiliza. No se publican filas a medias ni se inventa evidencia.
- Códigos HTTP inesperados 600–999: registro como fallo, lectura posterior y reanudación sin perder el historial.
- Una sola fila `ok` verificable permite reutilizar sin solicitar la ficha.
- Historial con `ok`, `skipped_existing` y fallos: no usar filas históricas como sustituto de la última candidata. Un log corrupto detiene la corrida antes de la red.
- Hash o tamaño distinto: nueva descarga; fallo posterior con archivo intacto: la captura válida se conserva.
- Muestra reproducible aunque cambie el orden de entrada, con 50 IDs, tope de 25 categorías en la pasada de diversidad, relleno sin filtro y balance A/B. Universo insuficiente: diagnóstico y ningún CSV parcial.

### Pruebas independientes previstas para el revisor

Timeout, HTTP 404, HTTP 429 con `Retry-After`, contenido no HTML, respuesta válida, reanudación y fallo de escritura. Se usarán fixtures, HTTP simulado y un reloj de prueba. A entrega las pruebas mediante un PR dirigido a la rama M2; B integra ese PR antes de solicitar la revisión final hacia `main`.
