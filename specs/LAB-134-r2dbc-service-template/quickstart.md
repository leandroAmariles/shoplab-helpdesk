# Quickstart: validar LAB-134

Requisitos: Docker, JDK 21, los tres repositorios como hermanos y un token `read:packages` en `GITHUB_TOKEN` y en el
`settings.xml` de Maven (servidor `github-shoplab-contracts`).

## 1. La plantilla (`shoplab-service-template`)

```bash
./mvnw -B -ntp verify                                   # pruebas, JaCoCo >= 80 %, Checkstyle y PMD
./mvnw -B -ntp dependency:tree -Dincludes='*r2dbc*::,*:*r2dbc*'   # versiones del BOM
```

## 2. Un servicio generado, en local

Copiar la plantilla a una carpeta temporal (o "Use this template") y, en ella:

```bash
SERVICE_PORT=8090 POSTGRES_PORT=5434 docker compose up -d --wait --build
curl -s localhost:8090/actuator/health/readiness                      # {"status":"UP"}
curl -s localhost:8090/actuator/prometheus | grep '^r2dbc_pool_'      # adquiridas, ociosas y pendientes
docker compose exec postgres psql -U shoplab -d shoplab -c 'select version, success from template.flyway_schema_history'
docker compose logs service | grep -ciE 'otlp|failed to export'       # 0: no exporta nada
docker compose stop postgres
curl -s -o /dev/null -w '%{http_code}\n' localhost:8090/actuator/health/readiness   # 503
docker compose down -v                                                # solo este proyecto temporal
```

## 3. Trazas y `requestId`

No hay interfaz de trazas. La evidencia es la prueba de observabilidad de la plantilla: captura los spans en memoria,
envía `traceparent` y `X-Request-Id`, y comprueba que el log emitido tras la consulta y el span `r2dbc.query` llevan la
misma traza.

## 4. `shoplab-infra`

```bash
kustomize build apps/_template/base | grep -nE 'R2DBC_URL|POSTGRES_'
for s in eval catalog chat retrieval; do kustomize build apps/$s-service/overlays/dev | grep -E 'R2DBC_URL|POSTGRES_URL'; done
make check
```

Argo CD despliega desde `main`, así que la comprobación de entorno se hace **después de fusionar**: en
`shoplab-helpdesk`, `make up` y luego `kubectl -n shoplab-dev get pods` con los cuatro servicios `Running` y listos.

## 5. Panel (`shoplab-helpdesk`)

```bash
bash infra/observability/check-dashboards.sh
kubectl kustomize infra/observability > /dev/null
```

Para verlo con datos (opcional, sin commitear): añadir `host.docker.internal:8090` como objetivo en
`infra/observability/prometheus/prometheus.yml`, levantar el perfil `observability` con el servicio del paso 2 arriba y
elegir `template-service` en `ShopLab · JVM`.
