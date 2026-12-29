# Quickstart: validar `catalog-service` con R2DBC

Requisitos: Docker, JDK 21, `GITHUB_TOKEN` para GitHub Packages.

## Servicio (`shoplab-catalog-service`)

```bash
./mvnw -B -ntp verify
./mvnw -B -ntp dependency:tree -Dincludes=com.ongres.scram   # 3.3
git diff --stat origin/main -- src/test/resources/contracts src/main/resources/db   # vacío
git grep -nE "boundedElastic|\.block\(" -- src/main/java   # solo BlockingCalls
```

## Infra (`shoplab-infra`)

```bash
kubectl kustomize apps/catalog-service/overlays/dev   # aparece SHOPLAB_PERSISTENCE_MODE=jdbc
```

## Local (`shoplab-helpdesk`, tras la release)

```bash
make up       # comprobación del entorno: clúster, el catálogo sigue en jdbc
make up-all   # compose: el catálogo en r2dbc (CATALOG_PORT 8085)
curl "http://localhost:8085/api/catalog/products?page=0&size=2&query=watches&inStock=true"
curl "http://localhost:8085/api/catalog/categories"
curl -H "Content-Type: application/json" http://localhost:8085/mcp \
  -d '{"jsonrpc":"2.0","id":"1","method":"tools/call","params":{"name":"searchProducts","arguments":{"query":"watches"}}}'
curl http://localhost:8085/actuator/health/readiness
```

Esperado: las mismas respuestas que con `SHOPLAB_PERSISTENCE_MODE=jdbc`, el modo `r2dbc` en el log de arranque y métricas
`r2dbc_pool_*` en `/actuator/prometheus`. Los datos se copian una vez con `scripts/migrate-catalog.sh`.
