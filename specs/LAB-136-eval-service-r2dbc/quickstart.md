# Quickstart: LAB-136

Comprobación manual de la implementación. Los repositorios son hermanos (`C:\Users\Leandro\IdeaProjects\<repo>`).

## 1. Pruebas del servicio (Docker encendido)

```bash
cd shoplab-eval-service
GITHUB_TOKEN=... ./mvnw -B -ntp -s .mvn/ci-settings.xml verify
git diff --stat origin/main -- src/test/resources/contracts src/test/java/com/shoplab/eval/infrastructure/in/rest/EvalContractBase.java
git diff --stat origin/main -- src/main/java/com/shoplab/eval/domain src/main/java/com/shoplab/eval/application src/main/java/com/shoplab/eval/infrastructure/in
./mvnw -B -ntp dependency:tree -Dincludes='com.ongres.scram:*,org.postgresql:*,io.r2dbc:*'
```

Esperado: `verify` en verde (pruebas, BlockHound, ArchUnit, Checkstyle, PMD y JaCoCo >= 80 %); los dos `git diff --stat` vacíos;
`scram` solo en 3.3.

## 2. Los dos modos del servicio

```bash
SHOPLAB_PERSISTENCE_MODE=jdbc  java -jar target/shoplab-eval-service-*.jar   # adaptadores JDBC y DataSource
                               java -jar target/shoplab-eval-service-*.jar   # r2dbc: sin DataSource
SHOPLAB_PERSISTENCE_MODE=otro  java -jar target/shoplab-eval-service-*.jar   # no arranca y nombra la propiedad
curl -s localhost:8080/actuator/health/readiness
curl -s localhost:8080/actuator/prometheus | grep r2dbc_pool
```

## 3. `shoplab-infra`

```bash
cd shoplab-infra
kustomize build apps/eval-service/overlays/dev | grep -E "SHOPLAB_PERSISTENCE_MODE|R2DBC_URL|POSTGRES_URL"
```

Esperado: `SHOPLAB_PERSISTENCE_MODE=jdbc`, `R2DBC_URL` y `POSTGRES_URL` sin cambios.

## 4. Entorno local

```bash
cd shoplab-helpdesk
make up
docker compose -f infra/docker-compose.yml logs eval-service | grep -i "persistence"
```

Esperado: todos los servicios sanos y `eval-service` en modo `r2dbc`. Abrir `/admin-eval`: lista y detalle de ejecuciones.
