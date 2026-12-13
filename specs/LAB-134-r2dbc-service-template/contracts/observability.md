# Contrato: lo que un servicio publica sobre su base de datos

| Señal | Contrato |
| --- | --- |
| Salud | `/actuator/health` incluye el componente `r2dbc`; `readiness` = `readinessState` + `r2dbc`; `liveness` no depende de la base |
| Métricas del pool | `r2dbc_pool_acquired_connections`, `r2dbc_pool_idle_connections`, `r2dbc_pool_pending_connections` en `/actuator/prometheus`, con las etiquetas `application` y `name` |
| Métricas de consultas | temporizador de la observación `r2dbc.query` |
| Logs | JSON (logstash) con `requestId`, `traceId` y `spanId` en los logs emitidos dentro de una petición, en cualquier hilo |
| Spans | uno por consulta, hijo del span de la petición; con el texto SQL y sin los valores de los parámetros. **No se exportan**: hoy no hay interfaz donde verlos |
| Traza entrante | se respeta la cabecera `traceparent` (W3C) |

## Panel

`infra/observability/dashboards/jvm.json` (`uid` `shoplab-jvm`) gana un panel de series temporales, "Pool R2DBC", con las
tres métricas del pool filtradas por `application="$application"` y el origen de datos de la variable `datasource`. Un
servicio sin R2DBC lo ve sin datos.
