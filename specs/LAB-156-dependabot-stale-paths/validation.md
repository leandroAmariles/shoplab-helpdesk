# Validación: LAB-156

En local (2026-12-07). PR relacionados: `shoplab-frontend#12` y `shoplab-ingest#7`.

- Los tres `dependabot.yml` pasan `check-jsonschema --builtin-schema vendor.dependabot`.
- `helpdesk` declara solo `github-actions` en `/` y `docker-compose` en `/infra`.

**Sin verificar**: las ejecuciones de Dependabot, que solo corren con la configuración en `main`.

## Primera ejecución tras fusionar (2026-12-07)

Fallaron dos, por autenticación:

- `docker_compose` `/infra`: `docker.langfuse.com` (ya fallaba igual el 2026-11-26). Las imágenes `4.77.0` de
  `langfuse` y `langfuse-worker` tienen el mismo digest en Docker Hub, que pasa a ser el origen.
- `npm` en `frontend`: `@leandroamariles/shoplab-contracts`. Queda excluido; según el código de `dependabot-core`
  (`allowed_update?`), un paquete ignorado por completo no llega a consultarse.
