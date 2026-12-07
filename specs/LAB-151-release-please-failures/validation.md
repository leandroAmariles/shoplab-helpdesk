# Validación: LAB-151

En local (2026-12-07). PR: `shoplab-frontend#10`, `shoplab-ingest#4`, `shoplab-eval#8` y `shoplab-ml-service#4`.

- `actionlint` sin avisos en los workflows modificados de los cuatro repositorios.
- Los JSON nuevos se leen como UTF-8 sin BOM; los anteriores de `frontend`, `ingest` y `eval` se rechazan, que es lo
  que hará el job `release-config`.
- No existe ninguna imagen `v1.0.0` de `ingest` ni de `frontend`; las últimas versionadas son `v0.26.0`.

**Sin verificar**: la ejecución de release-please, los PR de release, la versión propuesta y la publicación por tag.
La versión `1.0.0` se deduce del código de release-please; hay que confirmarla en el PR de release.

## Tras fusionar (2026-12-07)

- `Release Please` en verde en los cuatro y PR de release creados, con sus checks ejecutándose.
- Versiones propuestas: `frontend` 1.0.0, `ingest` 0.1.0, `eval` 0.1.0, `ml-service` 0.2.0.
- `ingest` y `eval` no cumplen FR-003 todavía.

## Primera release y versiones corregidas (2026-12-07)

- `shoplab-frontend#11` fusionado: tag `v1.0.0`, GitHub Release y ejecución de `release.yml` en verde
  (run 47918605015); imagen `v1.0.0` publicada y firmada. No se desplegó.
- Tras `shoplab-ingest#6` y `shoplab-eval#10`, `shoplab-ingest#5` y `shoplab-eval#9` proponen `1.0.0`, en verde.
- `uv.lock` conserva la versión anterior; CI y `Dockerfile` usan `uv sync --frozen` y la imagen de `ingest` se
  construyó en local desde la rama de release.
- Fusionados después `shoplab-ingest#5`, `shoplab-eval#9` y `shoplab-ml-service#5`: `ingest` y `eval` v1.0.0,
  `ml-service` v0.2.0; la imagen `v1.0.0` de `ingest` se publicó por el tag (run 47919926939).
