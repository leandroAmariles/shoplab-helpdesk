# Research: LAB-142

## D-1. Qué cuenta como "una release en `dev`"

- **Decisión** (coordinador, 2026-12-29): la versión ya desplegada, tras conmutarla; 24 h acumuladas en al menos 2
  sesiones con un reinicio entre ellas; la duración se confirma al aprobar la Fase B.
- **Por qué**: `dev` se apaga y Prometheus guarda 6 h; una fecha de calendario no garantiza uso.
- **Descartadas**: una sola sesión de 1 h (no cubre reinicios); publicar otra release antes de retirar (no añade señal).

## D-2. Ventanas solapadas

- **Decisión**: activar el siguiente cuando el anterior cierre su primera sesión sin hallazgos; las ventanas se solapan.
- **Por qué**: un commit por servicio ya permite atribuir un fallo; en serie serían cuatro ventanas completas.

## D-3. De dónde sale la evidencia

- **Decisión**: API de Prometheus (`localhost:9090`, el túnel lo abre `make up`) y `kubectl get/logs/describe`.
  Archivos guardados en `specs/LAB-142-rollout-dev-retiro-jdbc/evidence/`. Sin script nuevo.
- **Por qué**: no hay Loki ni receptores; son pocas sesiones.
- **Descartadas**: subir la retención de Prometheus o instalar Loki (amplía el alcance y el nodo no tiene margen).

## D-4. JDBC que necesita Flyway

- **Decisión**: quitar `spring-boot-starter-jdbc`; conservar `spring-boot-starter-flyway`,
  `flyway-database-postgresql` y `postgresql`. `spring-jdbc` llega con Flyway y `DriverManagerDataSource` sigue
  sirviendo de `DataSource` privado, sin bean.
- **Comprobar al implementar**: `mvn dependency:tree` sin HikariCP; si algo no compila, declarar `spring-boot-jdbc`
  (no volver al starter).
- **Por servicio**: `eval`, `chat` y `retrieval` conservan `spring.datasource.url/username/password` (los lee
  Flyway); `catalog` migra con `spring.flyway.*` y pierde `spring.datasource.*`.

## D-5. La regla de arquitectura sin excepciones

- **Hallazgo**: `noJdbcOutsideFlyway()` solo permite JDBC en `..flyway..` y en `ModuleSchemaMigrator`.
  `DatabaseConfig` usa `DriverManagerDataSource` y hoy pasa porque está en la lista transitoria.
- **Decisión**: mover `DatabaseConfig` a `shared/config/flyway/`. La regla no se toca.
- **Descartada**: dejar `DatabaseConfig` como excepción (contradice FR-015).

## D-6. Tipo de commit de la retirada

- **Decisión**: `feat(persistence)!: [LAB-142] remove the JDBC adapters`.
- **Por qué**: con `refactor` release-please no publica y la Fase B no llegaría a `dev`.

## D-7. Cuándo quitar la variable

- **Decisión**: después de desplegar la versión sin JDBC. Esa versión ignora la variable; la anterior la necesita.
- **Vuelta atrás tras la Fase B**: revertir el commit de despliegue del bot; la imagen anterior arranca en `r2dbc` y,
  si hiciera falta `jdbc`, se vuelve a añadir la variable en el mismo cambio.

## D-8. Pruebas que no se pueden borrar sin más

- `retrieval-service`: `ChunkFilterSql` y `VectorLiteral` viven en el paquete `jdbc`, y sus pruebas y las de filtros
  e híbrida usan JDBC. Antes de borrar se compara cada caso con las pruebas R2DBC y se trasladan los que falten. La
  paridad JDBC/R2DBC desaparece; sus resultados esperados pasan a ser aserciones fijas si no están ya cubiertos.
- `eval-service` y `chat-service`: las pruebas de contrato de puerto comunes se quedan con la subclase R2DBC;
  `CrossModeTests` se borra.
- `catalog-service`: `CatalogApiJdbcModeIntegrationTest` y las pruebas `*Jdbc*Mode*` se borran tras comprobar su
  equivalente R2DBC.

## D-9. LAB-141

- **Decisión**: la puerta exige su informe completo y bloquea la Fase B entera.
- **Estado**: sin empezar a 2026-12-29; la Fase A no depende de él.

## D-10. Plantilla y documentación

- La plantilla ya nace con R2DBC y la regla sin excepciones; solo se alinea su dependencia de Flyway con D-4 y se
  actualiza el README. La sobrecarga de la regla para servicios en migración se conserva.
- No hay ADR nuevo ni se edita ADR-0041; en el índice se comprueba que 0011 y 0041 figuran bien.
