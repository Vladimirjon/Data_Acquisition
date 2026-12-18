---
name: Especificación / Módulo
about: Especificación e implementación o revisión de un módulo (M1–M8)
title: "Mx: "
labels: ["type:spec"]
assignees: ""
---

## Contexto

## Módulo y roles

- Módulo: `M?`
- Desarrollador: `@Vladimirjon` / `@Almejandro04`
- Revisor: `@Almejandro04` / `@Vladimirjon`
- Especificación: `docs/specifications/Mx_<nombre>.md`

## Alcance

## Terminado cuando

- [ ] Especificación creada y acordada en `docs/specifications/`
- [ ] Implementación en rama `feature/<numero>-<descripcion>`
- [ ] Pruebas unitarias con mocks/fixtures locales (sin red real ni LLM real)
- [ ] `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .` y `uv run --frozen pytest -q` pasan
- [ ] PR vinculado revisado y aprobado por el compañero (con pruebas independientes)
- [ ] `docs/review_log.md` actualizado

## Dependencias

## Referencias

- Enunciado: `docs/enunciado.md` (sección ...)
- Requisitos: `REQUISITOS.md` (`R...`)
