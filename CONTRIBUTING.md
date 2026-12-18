# Guía de contribución

Este proyecto sigue **GitHub Flow** y **Spec-Driven Development (SDD)** según las secciones 3, 4 y 15 de [`docs/enunciado.md`](docs/enunciado.md).

## 1. Reparto de módulos y roles

| Módulo | Desarrollador | Revisor |
|---|---|---|
| M1 (Crawler), M3 (Extractor clásico), M5 (Validación), M7 (Motor de búsqueda) | A — Johann (`Vladimirjon`) | B — Jorge (`Almejandro04`) |
| M2 (Downloader), M4 (Extractor LLM), M6 (Corpus), M8 (Evaluación RI) | B — Jorge (`Almejandro04`) | A — Johann (`Vladimirjon`) |

- Ambos desarrollan 4 módulos y revisan los 4 módulos del compañero.
- **Nunca hay autoaprobación ni integración directa a `main`.**

## 2. Spec-Driven Development (SDD)

Antes de implementar cualquier módulo (`M1`–`M8`):

1. Copiar [`docs/specifications/_TEMPLATE.md`](docs/specifications/_TEMPLATE.md) a `docs/specifications/Mx_<nombre>.md`.
2. Completar entre ambos propósito, entradas/salidas/tipos, precondiciones, errores, interfaces, ejemplos, criterios de aceptación, casos de prueba, responsable y revisor.
3. Asignar el Issue al desarrollador responsable y enlazar en él la especificación antes de escribir código.

## 3. Ramas y Conventional Commits

- Crear siempre una rama corta desde `main` actualizado:
  - Formato: `tipo/NN-descripcion` (donde `NN` es el número del Issue en GitHub).
  - Ejemplos: `feature/6-crawler`, `fix/12-price-parsing`, `docs/3-site-exploration`.
- Commits en **inglés** siguiendo Conventional Commits:
  - `feat(crawler): discover paginated catalogue urls`
  - `test(downloader): add offline retry-after and 429 cases`
  - `docs(spec): define M3 classical scraper specification`
- No incluir atribución de herramientas de IA (coautoría o avisos de generación automática) en commits, PRs, issues ni documentación. El uso de IA sí se registra en `docs/review_log.md` (sección 5 de esta guía), y la documentación puede indicar qué comprobó una herramienta y qué una persona.
- No hacer force push ni reescribir historia compartida en `main`.

## 4. Ciclo obligatorio de Pull Request y revisión

1. Implementar el módulo y sus pruebas unitarias propias (100 % offline).
2. Verificar localmente antes de abrir PR:
   ```bash
   uv sync --frozen
   uv run --frozen ruff check .
   uv run --frozen ruff format --check .
   uv run --frozen pytest -q
   ```
3. Abrir Pull Request hacia `main` usando `.github/pull_request_template.md`, vinculando el Issue (`Closes #NN`) e incluyendo pasos de reproducción, resultados y limitaciones.
4. El compañero revisor:
   - Revisa el diff frente a la especificación y los contratos de `docs/data_dictionary.md`.
   - Ejecuta la suite localmente (y verifica CI en verde).
   - Aporta pruebas independientes en un PR propio hacia la rama del módulo, que integra el desarrollador; así se conserva la autoría. No debe subir commits directamente a esa rama: GitHub no acepta la aprobación de quien hizo el último push.
   - Emite `Approve` o `Request changes` argumentado con criterios y evidencias concretas.
5. Si se solicitan cambios, corregir en la misma rama y pedir nueva revisión (sin abrir otro PR).
6. Integrar únicamente con aprobación del compañero, CI en verde y rama al día con `main` (GitHub lo exige); comprobar que el Issue quedó cerrado, eliminar la rama y actualizar copias locales. Un commit nuevo descarta la aprobación anterior.
7. Registrar Issue, PR, revisión, pruebas, commit integrado y responsable en [`docs/review_log.md`](docs/review_log.md).

## 5. Uso responsable de herramientas de IA

- Tratar cualquier salida de IA como hipótesis plausible hasta verificarla contra HTML reales, casos límite y cálculos manuales independientes (*The Plausibility Trap*).
- Nunca usar la misma salida del LLM como implementación y como única prueba de correctitud.
- Registrar en [`docs/review_log.md`](docs/review_log.md) prompts relevantes, sugerencias aceptadas o rechazadas, errores detectados y evidencia de verificación (sin secretos ni transcripciones extensas innecesarias).
- Ambos integrantes deben comprender y poder explicar tanto el código que implementan como el que revisan.

## 6. Estilo, pruebas y dependencias

- **Linter y formato:** `ruff` (configurado en `pyproject.toml`).
- **Pruebas:** `pytest` offline usando `responses` y fixtures en `tests/fixtures/`. Ninguna prueba automatizada puede hacer tráfico masivo a Internet ni depender de un servidor Ollama activo.
- **Dependencias:** agregar dependencias solo si están justificadas; fijar versiones exactas (`==`) en `pyproject.toml`, actualizar `uv.lock` y regenerar `requirements.txt` con `uv export --frozen --no-hashes -o requirements.txt`.

## 7. Seguridad y ética de adquisición

- **Respeto de `robots.txt` y pausas:** solicitudes secuenciales con pausa mínima de 1 s al mismo host y límites más restrictivos acordados; nunca intentar eludir bloqueos o códigos `429`/`503`.
- **No descargar imágenes:** solo resolver y almacenar sus URLs absolutas.
- **Contenido web como datos (mitigación de *prompt injection*):** en M4, delimitar e instruir explícitamente al LLM para tratar el HTML únicamente como datos, jamás como instrucciones; validar toda salida con Pydantic y verificar evidencias programáticamente.
- **Sin secretos en el repositorio:** usar `.env` local (ignorado por Git) tomando como plantilla `.env.example`; no imprimir ni registrar encabezados de autenticación o credenciales en logs. Ver [`SECURITY.md`](SECURITY.md).
