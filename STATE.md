# Estado del proyecto

- **Última actualización:** 2026-12-18. Fundación (#1) y exploración del sitio (#3) integradas; ningún módulo implementado.
- **Plazos:** meta interna 24-dic-2026; entrega oficial lunes 4-ene-2027.
- **Hecho:**
  - Esqueleto `books_scraping_ri`, entorno `uv` con pines `==`, CI obligatoria en `main` (Ubuntu y Windows), Dependabot y plantillas.
  - `REQUISITOS.md` (R1 a R92) y backlog de 36 issues (`docs/planning/`).
  - Exploración del sitio en `docs/architecture.md` §5.
- **Falta, en orden:**
  - #2 (Johann): corrección de la documentación base, en curso.
  - #4 (Jorge): `robots.txt` y política de solicitudes, `docs/architecture.md` §6.
  - #5 (Johann): contratos, selectores y fixtures; espera al #4 y desbloquea M1 (#6, Johann) y M2 (#8, Jorge).
  - El resto del backlog: M1 a M8, anotaciones manuales, robustez, notebook, informe y entrega.
- **Aprendido:**
  - `data/raw/**` va con `-text` en `.gitattributes`: en Windows Git alteraría los bytes y los `sha256` dejarían de coincidir.
  - El sitio no envía `charset`: parsear `response.content` como UTF-8, no `response.text`.
  - Las fichas incluyen precios y ratings de otros libros (`Products you recently viewed`): limitar los selectores a `.product_main`.
  - `uv sync --group X` quita los grupos opcionales no indicados; `dense` (`torch`) no se instala por defecto.
  - LLM por defecto: Ollama local; el costo es cómputo, no tarifa.
