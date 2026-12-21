# Estado del proyecto

- **Última actualización:** 2026-12-19. Iteración 0 integrada; M1 (#6) implementado y con el catálogo real recorrido (1000 fichas), pendiente de la revisión de Jorge.
- **Plazos:** meta interna 24-dic-2026; entrega oficial lunes 4-ene-2027.
- **Hecho:**
  - Esqueleto `books_scraping_ri`, entorno `uv` con pines `==`, CI obligatoria en `main` (Ubuntu y Windows), Dependabot y plantillas.
  - `REQUISITOS.md` (R1 a R92) y backlog de 36 issues (`docs/planning/`).
  - Documentación base (#2) y exploración del sitio (#3), en `docs/architecture.md` §5.
  - Política de solicitudes CP-1 (#4), en `docs/architecture.md` §6 y `.env.example`.
  - Contratos, selectores y fixtures (#5), en `docs/data_dictionary.md` y `tests/test_contracts.py`.
- **Falta, en orden:**
  - M1 (#6, Johann): revisión de Jorge (#7) e integración.
  - M2 (#8, Jorge): reutilizar `fetcher.py` para CP-1.
  - El resto del backlog: M3 a M8, anotaciones manuales, robustez, notebook, informe y entrega.
- **Aprendido:**
  - `data/raw/**` va con `-text` en `.gitattributes`: en Windows Git alteraría los bytes y los `sha256` dejarían de coincidir.
  - El sitio no envía `charset`: parsear `response.content` como UTF-8, no `response.text`.
  - Las fichas incluyen precios y ratings de otros libros (`Products you recently viewed`): limitar los selectores a `.product_main`.
  - `uv sync --group X` quita los grupos opcionales no indicados; `dense` (`torch`) no se instala por defecto.
  - LLM por defecto: Ollama local; el costo es cómputo, no tarifa.
