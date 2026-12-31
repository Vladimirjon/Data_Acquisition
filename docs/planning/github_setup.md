# Ajustes de GitHub: estado

Todo es **gratis** en un repositorio público; nada de esto dispara cobros.

## Aplicado el 2026-12-17 (con `gh api`)

- Colaborador: `Almejandro04` con permiso `write` (Johann, `Vladimirjon`, es admin).
- Protección de `main`: PR obligatorio, 1 aprobación, aprobación descartada si hay commits nuevos, la aprobación no puede ser de quien hizo el último push, comentarios resueltos, historial lineal, sin force push ni borrado, `enforce_admins` activo (el admin tampoco puede saltarse las reglas). Nadie puede aprobar su propio PR.
- Repo: la rama se borra al integrar y se permite actualizar la rama del PR desde `main`. Al 2026-12-30 GitHub tiene activados los tres modos de integración; el historial lineal impide los merge commits en `main`, donde solo se ha usado `squash`.
- Seguridad: Dependabot alerts y security updates activados; secret scanning y push protection ya estaban activos.

## CI como check obligatorio (aplicado el 2026-12-17)

`main` exige los checks `Lint & Test (ubuntu-latest)` y `Lint & Test (windows-latest)`, y que la rama del PR esté al día con `main` (`strict`). `Dependency Audit (advisory)` es solo informativo.

Se activó con `PUT` sobre toda la protección, repitiendo las reglas de arriba: `PATCH .../required_status_checks` responde 404 mientras no haya checks configurados. Para consultar el estado:

```bash
gh api repos/Vladimirjon/Data_Acquisition/branches/main/protection --jq .required_status_checks
```

## Emergencia

Si un integrante no está disponible y hay que integrar, `enforce_admins` se puede desactivar en Settings → Branches. Es decisión de Johann y debe quedar anotada en `docs/review_log.md`.

## Backlog en GitHub

Labels, milestones, issues y Project se crean desde `docs/planning/backlog.json` (fuente de verdad). Las fechas límite de los milestones están en ese archivo.
