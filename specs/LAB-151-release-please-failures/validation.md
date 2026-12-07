# Validación: LAB-151

En local (2026-12-07). PR: `shoplab-frontend#10`, `shoplab-ingest#4`, `shoplab-eval#8` y `shoplab-ml-service#4`.

- `actionlint` sin avisos en los workflows modificados de los cuatro repositorios.
- Los JSON nuevos se leen como UTF-8 sin BOM; los anteriores de `frontend`, `ingest` y `eval` se rechazan, que es lo
  que hará el job `release-config`.
- No existe ninguna imagen `v1.0.0` de `ingest` ni de `frontend`; las últimas versionadas son `v0.26.0`.

**Sin verificar**: la ejecución de release-please, los PR de release, la versión propuesta y la publicación por tag.
La versión `1.0.0` se deduce del código de release-please; hay que confirmarla en el PR de release.
