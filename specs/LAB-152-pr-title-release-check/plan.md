# Plan de implementación: Un título de PR mal formado no puede dejar un cambio sin versión (LAB-152)

**Spec**: [spec.md](spec.md) · **Investigación**: [research.md](research.md) · **Contrato**: [contracts/main-ruleset.md](contracts/main-ruleset.md) · **Guía**: [quickstart.md](quickstart.md)

## Resumen

Dos piezas, porque el título del PR de LAB-35 era correcto y aun así `main` recibió otro mensaje: (1) un check `pr-title` en los cinco
servicios y (2) que la fusión deje en `main` el título del PR (`PR_TITLE`). Más los PR de release con `[LAB-100]` para no
bloquearse, y los dos checks obligatorios en el ruleset de `main`.

## Contexto técnico

- Código (5 repos, mismo cambio): `.github/workflows/pr-title.yml` nuevo y `release-please-config.json` (patrón del título del PR de
  release). Sin código de aplicación ni endpoints: no hay `requests.http`.
- Ajustes de GitHub (fusión y ruleset): comandos en `contracts/main-ruleset.md`; solo con confirmación y tras fusionar los PR.
- Pruebas: la regla del título se simula sobre los casos de la spec (`validation.md`) y se comprueba de verdad con PR de prueba
  mal titulados una vez que el check es obligatorio.

## Comprobación de la constitución

- **IV. Test-first**: el «test» de un check de CI es un PR mal titulado que debe salir en rojo; se prepara en `quickstart.md` y se ejecuta
  cuando el check ya corre. Antes se simula la regla sobre los títulos de la spec.
- **VII. Simplicidad**: se copia el workflow que ya usan `ingest` y `frontend`; sin acciones ni scripts nuevos.

## Cambios

1. `pr-title.yml` en `gateway`, `chat-service`, `retrieval-service`, `catalog-service` y `eval-service`.
2. `release-please-config.json`: `chore${scope}: [LAB-100] release ${version}` en los cuatro que no lo tenían.
3. (Con confirmación, tras fusionar) ajustes de fusión y ruleset en los cinco.
4. (Con confirmación) nota de la Release `v0.1.1` de `eval-service`, o dejar la decisión documentada.

## Riesgos

- Un ruleset aplicado antes de que `pr-title` haya corrido bloquearía todos los PR: se aplica después.
- `BLANK` ignora un `BREAKING CHANGE:` del cuerpo: se marca con `!` en el título.
- `ingest`, `frontend` y `contracts` siguen con `COMMIT_OR_PR_TITLE`, y `ingest` y `frontend` sin ruleset (fuera de alcance); `shoplab-service-template` no
  incluye el check, así que los servicios nuevos nacerían sin él.
