# Investigación: título de PR y release-please (LAB-152)

## Qué pasó con LAB-35 (2026-12-09)

- El PR #7 de `eval-service` se tituló `feat(history): [LAB-35] store the search mode of retrieval runs` (**correcto**) y tenía un
  solo commit, `LAB-35 feat(history): store the search mode of retrieval runs` (el formato de rama de la constitución).
- Los cinco repositorios de servicios usan `squash_merge_commit_title = COMMIT_OR_PR_TITLE` (y `squash_merge_commit_message =
  COMMIT_MESSAGES`). Con un solo commit GitHub usa **el mensaje del commit**, no el título del PR: en `main` quedó
  `1366dcd LAB-35 feat(history): … (#7)`, que release-please no puede interpretar. Su ejecución terminó en verde (`success`) sin
  abrir PR de release.
- Solo `shoplab-infra` tiene `PR_TITLE` + `BLANK` (lo fija su `scripts/apply-ruleset.sh`). `ingest`, `frontend` y `contracts` tienen el
  check de título pero también `COMMIT_OR_PR_TITLE`; `ingest` y `frontend` no tienen ruleset (el check no es obligatorio) y
  `contracts` sí: están expuestos igual (fuera de esta spec).
- **Un check de título solo no lo habría evitado**: el título del PR estaba bien. Hacen falta las dos cosas: el check (que el
  título sea válido) y `PR_TITLE` (que ese título sea lo que llega a `main`). Por eso se añadió FR-006.

## Estado de los cinco repositorios

| Repositorio | Check `pr-title` | Ruleset de `main` | Fusión | Patrón del PR de release |
|---|---|---|---|---|
| `gateway` | no | **no hay** | squash + merge + rebase | `[LAB-100]` ya |
| `chat-service` | no | `main-protect`: `pipeline / verify` | solo squash, `COMMIT_OR_PR_TITLE` | sin `[LAB-100]` |
| `retrieval-service` | no | `main-protect`: `pipeline / verify` | solo squash, `COMMIT_OR_PR_TITLE` | sin `[LAB-100]` |
| `catalog-service` | no | **no hay** | squash + merge + rebase | sin `[LAB-100]` |
| `eval-service` | no | **no hay** | solo squash, `COMMIT_OR_PR_TITLE` | sin `[LAB-100]` |

## Decisiones

1. **Workflow `pr-title.yml`** en los cinco, el mismo de `ingest`/`frontend` (acción `amannn/action-semantic-pull-request` fijada por SHA,
   tipos `feat fix perf refactor docs test build ci chore revert`, asunto `^\[LAB-\d+\] .+$`; el cambio rompedor `feat(api)!:` lo acepta).
   Dependabot tiene un paso aparte sin patrón de asunto (sus títulos `chore(deps): bump …` no llevan clave) → FR-005.
2. **Patrón del PR de release** `chore${scope}: [LAB-100] release ${version}` en `release-please-config.json` de los cuatro que no lo
   tenían. Sin esto, con el check obligatorio sus PR de release saldrían en rojo y no se podrían fusionar (FR-005). `gateway` ya lo
   tenía.
3. **Ajustes de fusión** (cambia GitHub, requiere confirmación): `squash_merge_commit_title = PR_TITLE`, `squash_merge_commit_message =
   BLANK`, solo squash. Es lo que ya hace `shoplab-infra` y lo que dice la guía de desarrollo 5.1 («el título del PR … es el único
   mensaje que lee release-please»). Con `BLANK` un `BREAKING CHANGE:` en el cuerpo ya no cuenta: se marca con `!` en el título.
4. **Ruleset `main-protect`** (cambia GitHub, requiere confirmación): el mismo que ya tienen `chat-service` y `retrieval-service`, con los
   **dos** checks obligatorios `pipeline / verify` y `pr-title`, una sola vez por repositorio (coordinado con LAB-155). Se crea en
   `gateway`, `catalog-service` y `eval-service` y se actualiza en los otros dos. Detalle en `contracts/main-ruleset.md`.
   Se aplica **después** de fusionar los PR de este cambio: un check obligatorio que aún no existe bloquearía todo.
5. **No se reescribe `main`** (edge case de la spec): el cambio perdido no se arregla tocando `1366dcd`.

## El cambio perdido de `eval-service` (US2, FR-004)

- `v0.1.1` (publicada hoy a las 14:16 UTC por el fix de LAB-144, que cae después de `1366dcd`) **ya contiene el código de LAB-35**
  (`git merge-base --is-ancestor 1366dcd v0.1.1` → sí; `v0.1.0` no lo contiene) y **dev ya ejecuta `eval-service:v0.1.1`**. SC-003 y
  FR-004 se cumplen de hecho, por casualidad: el aviso del bug (dev en `v0.1.0`) está desfasado.
- Lo que no se cumple es el escenario 1 de US2: el `CHANGELOG.md` y la nota de `v0.1.1` solo listan el fix de LAB-144, no LAB-35.
  Release-please solo mira los commits posteriores a la última versión (`v0.1.1`), así que ya no puede recogerlo, ni siquiera con un
  `BEGIN_COMMIT_OVERRIDE` en el PR #7. No se edita `CHANGELOG.md` a mano (guía 5.2).
- Opciones: **(a)** editar la nota de la Release `v0.1.1` en GitHub para mencionar LAB-35 (#7) y el commit; el `CHANGELOG.md` queda sin esa
  línea. **(b)** dejarlo documentado aquí y no tocar nada. **(c)** un commit nuevo `feat(history): [LAB-35] …` sin cambio de código solo
  para que aparezca en el próximo changelog: es artificial y sube la versión menor. Se recomienda (a); es un cambio en GitHub y se
  confirma antes.
- No se pudo comprobar en dev que una ejecución guarde el modo de búsqueda (guardar exige el token `X-Eval-Token` y escribe en la
  base); la prueba es la versión desplegada y que contiene el commit.
