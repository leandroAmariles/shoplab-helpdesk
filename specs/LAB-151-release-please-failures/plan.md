# Plan: publicar versiones en frontend, ingest, eval y ml-service (LAB-151)

## Causas confirmadas

1. `frontend`, `ingest` y `eval`: los **dos** JSON de release-please empiezan por BOM.
2. Los cuatro usan `GITHUB_TOKEN`, que no puede crear pull requests; además sus tags no disparan workflows.
3. Los cuatro exigen `[LAB-n]` en el título del PR y el título de release por defecto no lo lleva.
4. `frontend` e `ingest` no tienen workflow que publique al crear el tag.

## Versión de la primera release (FR-003)

Con `1.0.0` en el manifiesto y sin tags, release-please 17.6.0 lo toma como ya publicado y propone la siguiente
(`manifest.js`, "backfill latest release tags from manifest"). Con `0.0.0` no lo rellena y la primera es `1.0.0`
(`initialReleaseVersion`).

**Corrección:** eso solo vale para `frontend` (tipo `node`). El tipo `python` empieza en `0.1.0` e ignora
`initial-version`, así que `ingest` y `eval` necesitan un commit en `main` con el pie `Release-As: 1.0.0`.

`ml-service` conserva `0.1.0`: su primera release será la siguiente a esa.

## Cambios

| Cambio | frontend | ingest | eval | ml-service |
|---|---|---|---|---|
| Quitar BOM | sí | sí | sí | no lo tiene |
| Manifiesto a `0.0.0` | sí | sí | sí | no |
| `RELEASE_PLEASE_TOKEN`, con mensaje claro si falta | sí | sí | sí | sí |
| Título de release con `[LAB-100]` | sí | sí | sí | sí |
| Job `release-config` contra el BOM | sí | sí | sí | sí |
| `release.yml`: publica la imagen del tag | sí | sí | sin imagen | publicación en LAB-123 |

`release.yml` solo publica; el despliegue queda fuera (supuesto de la spec).

## Requisito previo

El responsable carga `RELEASE_PLEASE_TOKEN` en los cuatro repositorios; si es un token de alcance limitado, debe
incluirlos. Sin el secreto, `Release Please` seguirá en rojo.
