# Observabilidad base: métricas, dashboards y alerta

> El monolito se retiró en LAB-130. Prometheus recoge ahora `gateway`, `retrieval-service`, `chat-service`,
> `eval-service` e `ingest`; donde esta guía hable del backend o de `helpdesk-backend`, léase el servicio que toque.


Cómo ver el comportamiento del backend y del clúster desde el principio (LAB-102). La decisión de dónde viven los
dashboards y por qué está en el [ADR-0009](adr/0009-observabilidad-base-fuente-unica-de-dashboards.md). Los paneles
de salud y de coste de LLM (LAB-65) están en `ShopLab · Health` y `ShopLab · LLM & Cost`; el lag de consumidores Kafka queda
aplazado a F4, cuando haya brokers.

## Qué hay

| Pieza | Dónde | Qué hace |
| --- | --- | --- |
| Punto de métricas | `GET /actuator/prometheus` del backend | Publica métricas de JVM y HTTP en formato Prometheus, todas con `application="helpdesk-backend"` y la latencia como histograma |
| Prometheus + Grafana locales | Perfil `observability` de `infra/docker-compose.yml` | Recogen el backend que corre en tu máquina y muestran los dashboards |
| Dashboards | `infra/observability/dashboards/*.json` | `ShopLab · JVM`, `ShopLab · HTTP`, `ShopLab · Pods`, `ShopLab · Health`, `ShopLab · LLM & Cost` y `ShopLab · Chat SLOs`; una sola copia para compose y clúster |
| Métricas del gateway de modelos | `GET /metrics/` de `litellm` (LAB-65) | Tokens, coste de referencia, peticiones, latencia, errores y fallbacks por modelo y consumidor; sin autenticación ([ADR-0042](adr/0042-metricas-de-litellm-sin-autenticacion.md)) |
| Clúster | `shoplab-infra` | `ServiceMonitor` del backend, regla `BackendDown`, Alertmanager y los mismos dashboards vía Argo CD |

`/actuator/prometheus` no sale por el ingress (solo `/api` y `/`): se recoge por la red interna de compose o del clúster.
Del resto de endpoints de Actuator solo está expuesto `health`.

Las métricas de la base de conocimiento (`retrieval.upload`, `retrieval.documents`) las publica desde LAB-129
`retrieval-service`, con el mismo nombre: en el clúster las recoge su `ServiceMonitor` y en local el trabajo
`retrieval-service` de Prometheus.

## En local (docker compose)

```bash
docker compose -f infra/docker-compose.yml --profile observability up -d --wait   # Prometheus y Grafana
cd backend && SERVER_PORT=8081 ./mvnw spring-boot:run                              # el backend, en el puerto 8081
```

| Servicio | URL | Acceso |
| --- | --- | --- |
| Prometheus | `http://localhost:9090` (`PROMETHEUS_PORT`) | sin autenticación |
| Grafana | `http://localhost:3000` (`GRAFANA_PORT`) | usuario `admin`, contraseña `GRAFANA_ADMIN_PASSWORD` (por defecto `change-me-local-only`, solo válida en local) |

- En Prometheus, *Status → Targets* debe mostrar `helpdesk-backend` en `up`. Los dashboards están en la carpeta *ShopLab*
  de Grafana, con el origen de datos ya creado.
- Prometheus recoge `host.docker.internal:8081` (backend) y `host.docker.internal:8080` (gateway, LAB-107): los puertos
  son fijos (Prometheus no expande variables de entorno). Si usas otros, edita los objetivos de
  `infra/observability/prometheus/prometheus.yml`.
- Prometheus también recoge `litellm:4000/metrics/` (job `litellm`) por la red de compose. El puerto de LiteLLM se publica
  solo en `127.0.0.1`: desde otra máquina de la red no se llega.
- `gateway` y `catalog-service` publican histogramas desde LAB-65: el p95 de `ShopLab · Health` necesita las versiones que
  los incluyen (ver `GATEWAY_IMAGE` y `CATALOG_IMAGE`).
- El dashboard `ShopLab · Pods` muestra «sin datos» en compose: no hay pods.
- Sin `--profile observability` no arranca nada de esto.
- Para borrar solo los datos de observabilidad: `docker compose -f infra/docker-compose.yml rm -sfv prometheus grafana` y
  `docker volume rm shoplab_prometheus_data shoplab_grafana_data`. **No uses `down -v`**: borraría también `pgdata` y
  `ollama_models`.

## En el clúster local

Lo despliega `shoplab-infra` (ver su `docs/observability.md`): el backend aparece como objetivo `backend` en Prometheus, la
alerta `BackendDown` en Alertmanager y los seis dashboards en Grafana, sin pasos manuales tras `make up`. Grafana es opcional y
no se instala por defecto: `make up OPTIONAL_COMPONENTS=grafana`. Dos matices del
entorno local (k3s de Floci):

- El objetivo tarda unos 2-3 minutos en aparecer tras crearse el `ServiceMonitor`, y en ese rato `BackendDown` puede pasar por
  `pending` (con el backend ausente `absent()` es verdadero) hasta que se recoge; si el backend tardara más de 2 minutos en
  arrancar, la alerta saltaría, que es lo esperado.
- Los dashboards del clúster salen en la carpeta *General* de Grafana (la carpeta «ShopLab» solo existe en compose).

## Qué muestra cada dashboard

| Dashboard (`uid`) | Paneles |
| --- | --- |
| `ShopLab · JVM` (`shoplab-jvm`) | Heap usada y máxima, hilos vivos y daemon, pausas de GC (tiempo por segundo y máximo), CPU del proceso y del sistema, tiempo en marcha, pool R2DBC (conexiones adquiridas, ociosas y pendientes; un servicio con JDBC sale sin datos) |
| `ShopLab · HTTP` (`shoplab-http`) | Tasa de peticiones por ruta, latencia p95 por ruta, tasa y porcentaje de errores 5xx, peticiones por estado |
| `ShopLab · Health` (`shoplab-health`) | Disponibilidad (`up`) de los siete servicios, latencia p95 por servicio Java y por ruta del gateway, de la ingesta y del chat (respuesta y primer token), errores 5xx por segundo y en porcentaje, y errores de ingesta. Sin las peticiones a `/actuator`; un servicio sin tráfico no aparece |
| `ShopLab · LLM & Cost` (`shoplab-llm-cost`) | Tokens (entrada, salida y total) y coste de referencia en las últimas 24 h, por día y acumulados desde el arranque, por modelo y consumidor; peticiones, p95, errores y fallbacks del gateway de modelos. Zona horaria UTC |
| `ShopLab · Chat SLOs` (`shoplab-chat-slos`) | Los cuatro SLOs del chat (primer token, latencia por turno, errores y coste por conversación) con su umbral, alertas disparadas, turnos por tipo y 5xx del gateway en la ruta `chat`. Definiciones en [`capacidad-chat.md`](capacidad-chat.md) |
| `ShopLab · Pods` (`shoplab-pods`) | Estado y disponibilidad de los pods del backend, reinicios, CPU y memoria del contenedor (solo en el clúster). En el k3s local de Floci CPU y memoria salen **sin datos**: el kubelet rechaza el scrape con `401` y no hay métricas de cAdvisor; en un clúster normal sí aparecen |

### Límites de `ShopLab · LLM & Cost`

- **6 h en el clúster**: en `dev` Prometheus guarda 6 h y sin volumen, así que los paneles «24 h» y «por día» muestran como
  mucho las últimas 6 h y se pierden al reiniciar Prometheus. En compose se guardan 15 días; el valor diario solo se
  comprueba allí.
- **La primera petición no cuenta**: `increase()` no cuenta el valor con el que nace un contador, así que la primera
  petición de cada modelo y consumidor tras arrancar el gateway aparece en los acumulados y no en los paneles «24 h».
  `increase()` extrapola: el valor no tiene que coincidir con la suma exacta de tokens.
- **Respaldo**: el consumo atendido por el modelo de respaldo sale con `requested_model="chat-fallback"`.

Las rutas se agrupan por su plantilla (`/tickets/{id}`), no por el valor concreto, para no multiplicar las series. Las
rutas que no existen se agrupan en `/**`.

## Alertas de los SLOs del chat

`shoplab-infra` define `PrometheusRule/chat-slos` (LAB-97) con una alerta por SLO: `ChatFirstTokenLatencySLOBreach`,
`ChatTurnLatencySLOBreach`, `ChatErrorRateSLOBreach` y `ChatCostPerConversationSLOBreach`. Se ven en Prometheus,
Alertmanager y, con `OPTIONAL_COMPONENTS=grafana`, en *Alerting → Alert rules*. **Alertmanager no tiene receptores
externos**: nadie recibe un aviso. En compose no hay reglas. La prueba de carga que las ejercita está en
[`load-tests/`](../load-tests/README.md).

## Cómo añadir o cambiar un dashboard

1. Edita o añade el JSON en `infra/observability/dashboards/`. Debe tener `uid` y `title` únicos y estables, la variable
   `datasource` (tipo datasource, consulta `prometheus`) y ningún `uid` de datasource fijo en los paneles.
2. Si es nuevo, súmalo al `configMapGenerator` de `infra/observability/kustomization.yaml` (un `ConfigMap` por dashboard).
3. Valida en local: `bash infra/observability/check-dashboards.sh` y `kubectl kustomize infra/observability`.
4. Abre una PR: el job `observability` de CI repite esas comprobaciones y valida el perfil de compose.

Los dashboards no se editan desde la interfaz de Grafana: están aprovisionados desde git (`allowUiUpdates: false`) y un
cambio hecho allí se rechaza o se pierde al reiniciar. En el clúster, al fusionar en `main`, Argo CD lo aplica solo.

## Cómo probar la alerta

En el clúster local, con Alertmanager accesible (`kubectl -n monitoring port-forward svc/kube-prometheus-stack-alertmanager 9093:9093`):

```bash
kubectl -n shoplab-dev scale deployment/backend --replicas=0     # el HPA o Argo CD (selfHeal) lo restauran después
# a los ~3 minutos
curl -s localhost:9093/api/v2/alerts | jq '.[] | {alertname: .labels.alertname, severity: .labels.severity}'
kubectl -n shoplab-dev scale deployment/backend --replicas=1     # la alerta se resuelve sola al volver a responder
```

`BackendDown` salta si el backend no responde (`up == 0`) o si desaparece del todo (0 réplicas) durante más de 2 minutos;
un despliegue progresivo no la dispara. No hay receptores externos: la alerta se ve en la interfaz y en la API de Alertmanager.
