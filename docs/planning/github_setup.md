# Ajustes de GitHub: estado

Todo es **gratis** en un repositorio público; nada de esto dispara cobros.

## Aplicado el 2026-12-17 (con `gh api`)

- Colaborador: `Almejandro04` con permiso `write` (Johann, `Vladimirjon`, es admin).
- Protección de `main`: PR obligatorio, 1 aprobación, aprobación descartada si hay commits nuevos, la aprobación no puede ser de quien hizo el último push, comentarios resueltos, historial lineal, sin force push ni borrado, `enforce_admins` activo (el admin tampoco puede saltarse las reglas). Nadie puede aprobar su propio PR.
- Repo: solo `squash merge`, la rama se borra al integrar, se permite actualizar la rama del PR desde `main`.
- Seguridad: Dependabot alerts y security updates activados; secret scanning y push protection ya estaban activos.

## Pendiente: CI como check obligatorio

El check solo existe tras la primera ejecución del workflow `CI` en `main` (si se exigiera antes, ningún PR podría integrarse). Después ejecutar:

```bash
gh api -X PATCH repos/Vladimirjon/Data_Acquisition/branches/main/protection/required_status_checks \
  -F strict=true \
  -f 'contexts[]=Lint & Test (ubuntu-latest)' \
  -f 'contexts[]=Lint & Test (windows-latest)'
```

## Emergencia

Si un integrante no está disponible y hay que integrar, `enforce_admins` se puede desactivar en Settings → Branches. Es decisión de Johann y debe quedar anotada en `docs/review_log.md`.

## Backlog en GitHub

Labels, milestones, issues y Project se crean desde `docs/planning/backlog.json` (fuente de verdad). Las fechas límite de los milestones están en ese archivo.
