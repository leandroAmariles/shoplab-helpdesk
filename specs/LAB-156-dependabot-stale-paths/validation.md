# Validación: LAB-156

En local (2026-12-07). PR relacionados: `shoplab-frontend#12` y `shoplab-ingest#7`.

- Los tres `dependabot.yml` pasan `check-jsonschema --builtin-schema vendor.dependabot`.
- `helpdesk` declara solo `github-actions` en `/` y `docker-compose` en `/infra`.

**Sin verificar**: las ejecuciones de Dependabot, que solo corren con la configuración en `main`.
