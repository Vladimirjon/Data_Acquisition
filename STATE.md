# Estado del proyecto

- **Última actualización:** 2026-12-17. Fundación del repositorio lista para PR; ningún módulo implementado.
- **Plazos:** meta interna 24-dic-2026; entrega oficial lunes 4-ene-2027.
- **Hecho:**
  - Esqueleto `books_scraping_ri` (layout `src/`, 8 módulos vacíos, `tests/test_smoke.py`), entorno `uv` con pines `==`, Python 3.12, `uv.lock`, `requirements.txt`.
  - CI (Ubuntu + Windows), Dependabot, plantillas de PR/issues, `CODEOWNERS`, `SECURITY.md`.
  - `REQUISITOS.md` (R1 a R92) y backlog (`docs/planning/`, 36 issues, módulos 4/4, Johann ~61 % de los puntos).
  - GitHub: `main` protegida, Jorge colaborador, solo squash (ver `docs/planning/github_setup.md`).
- **Falta:**
  - Activar CI como check obligatorio tras su primera ejecución en `main`.
  - Todo el backlog: exploración del sitio (`docs/architecture.md` y `docs/data_dictionary.md` tienen secciones `PENDIENTE`), M1 a M8, anotaciones manuales, robustez, notebook, informe y entrega.
- **Aprendido:**
  - `data/raw/**` va con `-text` en `.gitattributes`: en Windows Git alteraría los bytes y los `sha256` del log dejarían de coincidir.
  - `sentence-transformers` (`torch`) va en el grupo `dense`, no se instala por defecto.
  - LLM por defecto: Ollama local; el costo es cómputo, no tarifa.
