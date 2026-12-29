# Feature Specification: Activar R2DBC en `dev` y retirar JDBC

**Feature Branch**: `feature/LAB-142-rollout-dev-retiro-jdbc`

**Created**: 2026-12-29

**Status**: Draft

**Input**: LAB-142 (F9-10). "Como equipo, quiero activar R2DBC en dev servicio a servicio con vuelta atrás y después
retirar el código JDBC, para cerrar la migración sin dejar dos caminos de acceso a datos para siempre."

## Situación de partida

Comprobado el 2026-12-29 sobre `origin/main` de cada repositorio:

- Los cuatro servicios están publicados con los dos modos y desplegados en `dev`: `eval-service` v0.2.0,
  `catalog-service` v0.3.0, `chat-service` v0.7.0 y `retrieval-service` v0.7.0.
- `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` en los cuatro y ya declara `R2DBC_URL`
  ([ADR-0041](../../docs/adr/0041-persistencia-reactiva-con-r2dbc.md)).
- El arranque completo en local con Compose se verificó en `r2dbc` y en `jdbc` (LAB-136 a LAB-140).
- `shoplab-service-template` ya nace con R2DBC y con la regla de arquitectura sin excepciones.
- `dev` es un clúster local: se apaga con `make down`, Prometheus guarda 6 h sin volumen y no hay Loki.
- LAB-141 (comparativa JDBC frente a R2DBC) todavía no tiene resultados.

## Dos fases

| | Fase A: activar | Fase B: retirar |
| --- | --- | --- |
| Qué cambia | Solo configuración de `dev` (`shoplab-infra`) y evidencia | Código, dependencias y documentación |
| Vuelta atrás | Un commit que vuelve a `jdbc` | **Se pierde la vuelta atrás por propiedad**: solo queda redesplegar la versión anterior |
| Puerta de entrada | Aprobación del usuario para alterar `dev` | Puerta G-B (FR-012): decisión explícita del usuario **y** LAB-141 |

La Fase A se puede entregar y cerrar sola. La Fase B es destructiva y no empieza por el hecho de que la A termine.

## Acciones que exigen preguntar al usuario

| Id | Acción | Cuándo |
| --- | --- | --- |
| ASK-1 | Alterar `dev`: fusionar en `shoplab-infra` cualquier commit que cambie el modo o quite la variable | Antes de cada fusión |
| ASK-2 | Probar la vuelta atrás en `dev` | Antes del commit que vuelve a `jdbc` |
| ASK-3 | Consumir tiempo real de observación: `make up`/`make down`, tráfico y sesiones | Antes de cada sesión |
| ASK-4 | Empezar la Fase B: borrar código, confirmando la duración de la ventana y que se pierde la vuelta atrás | Una vez, con la evidencia de la Fase A y el informe de LAB-141 delante |
| ASK-5 | Fusionar el PR de release que retira JDBC (se despliega solo en `dev`) | Antes de cada servicio |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Activar R2DBC en `dev` servicio a servicio (Priority: P1)

Como equipo, quiero conmutar cada servicio a `r2dbc` con un solo commit, en el orden `eval-service` →
`catalog-service` → `chat-service` → `retrieval-service`, para saber qué servicio causa cualquier problema.

**Why this priority**: es el paso que pone la persistencia reactiva en uso; sin él no hay nada que observar ni retirar.

**Independent Test**: tras fusionar el commit de un servicio, su registro de arranque dice `Persistence mode: r2dbc`,
está listo y sus operaciones de datos responden; los demás servicios siguen en su modo anterior.

**Acceptance Scenarios**:

1. **Given** los cuatro servicios en `jdbc` y una línea base tomada, **When** se fusiona el commit de `eval-service`,
   **Then** solo `eval-service` se reinicia, arranca en `r2dbc` y responde sus operaciones.
2. **Given** un servicio recién activado que no ha cerrado su primera sesión de observación sin hallazgos, **When**
   toca el siguiente, **Then** no se activa.
3. **Given** el commit de activación de un servicio, **When** se revisa, **Then** cambia el modo de un solo servicio y
   no contiene migraciones de esquema ni cambios de imagen.

---

### User Story 2 - Probar una vez la vuelta atrás (Priority: P1)

Como equipo, quiero volver a `jdbc` una vez con un commit y comprobar que todo sigue igual, para confiar en la red de
seguridad antes de necesitarla.

**Why this priority**: una vuelta atrás que nunca se ha ejecutado no es una garantía.

**Independent Test**: en `eval-service`, activar, escribir un dato, revertir, leerlo y volver a activar.

**Acceptance Scenarios**:

1. **Given** `eval-service` en `r2dbc` con una ejecución recién guardada, **When** se fusiona el commit que vuelve a
   `jdbc`, **Then** arranca en `jdbc`, devuelve esa ejecución y no aplica ninguna migración.
2. **Given** la vuelta atrás comprobada, **When** se vuelve a activar `r2dbc`, **Then** la observación de
   `eval-service` empieza a contar desde esa activación.
3. **Given** un error nuevo o una alerta en cualquier servicio en `r2dbc`, **When** se detecta, **Then** se vuelve ese
   servicio a `jdbc` con un commit, se registra el hallazgo y su ventana vuelve a cero tras la corrección.

---

### User Story 3 - Observar cada servicio y archivar la evidencia (Priority: P1)

Como responsable, quiero que "una release en `dev` sin errores ni alertas nuevas" se compruebe con consultas y
registros de solo lectura guardados en el repositorio, para decidir el retiro sobre hechos.

**Why this priority**: es el criterio que autoriza el borrado; sin evidencia la Fase B no puede empezar.

**Independent Test**: con los archivos de evidencia de un servicio, otra persona puede decir si cumple cada criterio
sin acceder al clúster.

**Acceptance Scenarios**:

1. **Given** un servicio en `r2dbc`, **When** se cierra una sesión, **Then** quedan archivadas las consultas de
   métricas, las alertas, los registros del servicio, las operaciones ejercitadas y las horas acumuladas.
2. **Given** menos horas o sesiones que las exigidas, o una operación de datos sin ejercitar, **When** se evalúa la
   puerta, **Then** el servicio no la supera.
3. **Given** un patrón de error que ya estaba en la línea base `jdbc`, **When** aparece en `r2dbc`, **Then** no cuenta
   como error nuevo y se anota.

---

### User Story 4 - Retirar JDBC en una segunda release por servicio (Priority: P2)

Como desarrollador, quiero borrar el camino JDBC de cada servicio en una release propia, para mantener un solo acceso a
datos.

**Why this priority**: cierra la migración, pero solo tiene sentido con las historias 1 a 3 cumplidas.

**Independent Test**: en la versión publicada no queda ninguna clase JDBC fuera de Flyway, la suite pasa y el servicio
desplegado responde igual que antes.

**Acceptance Scenarios**:

1. **Given** la puerta G-B superada, **When** se publica la segunda release de un servicio, **Then** no existen sus
   adaptadores JDBC, `BlockingCalls`, `shoplab.persistence.mode` ni dependencias JDBC que no necesite Flyway.
2. **Given** esa release, **When** corre su build, **Then** la regla de arquitectura se ejecuta sin excepciones.
3. **Given** esa release desplegada con `SHOPLAB_PERSISTENCE_MODE` todavía presente, **When** arranca, **Then** ignora
   la variable y arranca en R2DBC; la variable se quita después con un commit de `shoplab-infra`.
4. **Given** la puerta G-B sin superar, **When** se pide borrar código JDBC, **Then** no se borra.
5. **Given** un fallo tras la segunda release, **When** hay que volver atrás, **Then** se redespliega la versión
   anterior revirtiendo el commit de despliegue, sin migraciones de esquema.

---

### User Story 5 - Documentación y servicios nuevos (Priority: P3)

Como persona que llega al proyecto, quiero que la documentación describa un solo camino de datos y que los servicios
nuevos nazcan con él.

**Why this priority**: evita que se reintroduzca JDBC; no cambia el comportamiento.

**Independent Test**: buscar `persistence.mode` y `BlockingCalls` en la documentación vigente y en la plantilla solo
devuelve historia (ADR y specs).

**Acceptance Scenarios**:

1. **Given** la Fase B terminada, **When** se lee el mapa de servicios, el índice de ADR, las guías de `docs/fases/` y
   la plantilla, **Then** ninguno presenta `jdbc` como opción vigente.
2. **Given** un servicio nuevo creado desde la plantilla (`order-service`, `ticket-service`), **When** se construye,
   **Then** usa R2DBC, tiene JDBC solo para Flyway y la regla de arquitectura activa.

### Edge Cases

- El clúster se apaga a mitad de una sesión: cuentan solo las horas cubiertas por una captura archivada.
- Pasan más de 6 h sin capturar: el tramo sin métricas archivadas no cuenta.
- El registro del pod se pierde en un reinicio: se captura antes de reiniciar o apagar.
- Un despliegue ajeno a esta historia publica una versión nueva durante la ventana: si toca persistencia, la ventana de
  ese servicio vuelve a cero; si no, sigue contando y se anota la versión.
- El guardado de ejecuciones de `eval-service` responde 403 porque falta el token: la operación queda sin ejercitar y el
  servicio no supera la puerta.
- LAB-141 mide un escenario peor que +10 %: la Fase B queda bloqueada entera hasta que LAB-141 cambie.
- Un servicio supera la puerta y otro no: ningún servicio se retira hasta que el usuario decida (FR-012).

## Requirements *(mandatory)*

### Functional Requirements

**Fase A: activación**

- **FR-001**: El orden de activación DEBE ser `eval-service`, `catalog-service`, `chat-service`,
  `retrieval-service`.
- **FR-002**: Cada activación DEBE ser un solo commit en `shoplab-infra` que cambia el modo
  (`shoplab.persistence.mode`, variable `SHOPLAB_PERSISTENCE_MODE`) de un solo servicio, sin migraciones de esquema ni
  cambios de imagen.
- **FR-003**: Antes de la primera activación DEBE archivarse una línea base en `jdbc` de los cuatro servicios (alertas,
  patrones de error y advertencia, reinicios, ratio de errores HTTP y latencia).
- **FR-004**: El siguiente servicio solo DEBE activarse cuando el anterior haya cerrado su primera sesión de
  observación sin hallazgos. Las ventanas PUEDEN solaparse.
- **FR-005**: La vuelta atrás DEBE probarse una vez, en `eval-service`, y quedar documentada con los comandos, los
  commits y el resultado.
- **FR-006**: Un error o alerta nuevos DEBEN provocar la vuelta a `jdbc` del servicio afectado y el reinicio de su
  ventana.

**Criterio de observación**

- **FR-007**: "Al menos una release en `dev` con `r2dbc`" significa la versión ya publicada con los dos modos, después
  de conmutarla. No se exige publicar otra release antes de la que retira JDBC.
- **FR-008**: La ventana DEBE cumplir: `OBS_WINDOW_HOURS` = **24** horas acumuladas en `r2dbc` (**a confirmar por el
  usuario al aprobar la Fase B**), en al menos `OBS_MIN_SESSIONS` = **2** sesiones separadas por un reinicio del
  entorno.
- **FR-009**: El tráfico de la ventana DEBE ejercitar cada operación de base de datos de cada servicio
  ([lista](contracts/observation-evidence.md)).
- **FR-010**: "Sin errores ni alertas nuevos" significa, frente a la línea base: ninguna alerta disparada salvo las ya
  presentes, ningún patrón de `ERROR` nuevo, cero reinicios no planificados del pod, disponibilidad de la base siempre
  correcta, ninguna petición pendiente de conexión sostenida y ningún aumento de respuestas 5xx.
- **FR-011**: La evidencia DEBE archivarse al final de cada sesión, y al menos cada 6 h dentro de ella, obtenida solo
  con operaciones de lectura (sin borrar, reiniciar ni editar recursos del clúster) y sin secretos ni datos personales.

**Puerta y Fase B: retiro**

- **FR-012**: La puerta G-B DEBE exigir a la vez: (a) los cuatro servicios superan FR-008 a FR-010 con evidencia
  archivada; (b) el informe de LAB-141 está publicado y ningún escenario es peor que +10 % frente a JDBC; (c) el
  usuario aprueba expresamente el retiro, confirma `OBS_WINDOW_HOURS` y acepta que se pierde la vuelta atrás por
  propiedad.
- **FR-013**: Cada servicio DEBE retirar JDBC en su propia release, posterior a su ventana, en el mismo orden de FR-001.
- **FR-014**: Esa release DEBE borrar los adaptadores JDBC, `BlockingCalls`, la propiedad
  `shoplab.persistence.mode` y las dependencias JDBC que no necesite Flyway.
- **FR-015**: La regla de arquitectura de LAB-135 DEBE quedar activa sin excepciones en los cuatro servicios.
- **FR-016**: Retirar JDBC NO DEBE reducir la cobertura de comportamiento: lo que solo probaban las pruebas JDBC se
  traslada antes a pruebas R2DBC, y la cobertura sigue ≥ 80 %.
- **FR-017**: Contratos HTTP, esquemas de base de datos y migraciones de Flyway NO DEBEN cambiar.
- **FR-018**: La variable `SHOPLAB_PERSISTENCE_MODE` DEBE quitarse de `shoplab-infra` (y de Compose) después de que la
  release sin JDBC del servicio esté desplegada y comprobada, nunca antes.

**Documentación y local**

- **FR-019**: DEBEN quedar al día `docs/mapa-servicios.md`, el índice de ADR (sin editar ADR aceptados), la plantilla
  de LAB-103 y las guías de `docs/fases/`.
- **FR-020**: Los servicios nuevos DEBEN nacer con R2DBC desde la plantilla.
- **FR-021**: El entorno local de LAB-110 DEBE seguir levantando; la comprobación de esta historia es `make up`.

### Key Entities

- **Modo de persistencia**: `jdbc` o `r2dbc`, uno por servicio; desaparece en la Fase B.
- **Línea base**: estado observado en `jdbc` contra el que se juzga "nuevo".
- **Sesión de observación**: intervalo con el clúster arriba, con inicio, fin, horas cubiertas y capturas.
- **Evidencia**: archivos por servicio y sesión, y su veredicto.
- **Puerta G-B**: conjunto de condiciones y la aprobación que autorizan el retiro.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Los cuatro servicios quedan en `r2dbc` en `dev`, cada uno con exactamente un commit de activación (más el
  par revertir/reactivar de la prueba de `eval-service`).
- **SC-002**: La vuelta atrás se ejecuta una vez en menos de 15 minutos desde la fusión, sin perder el dato escrito.
- **SC-003**: Cada servicio acumula `OBS_WINDOW_HOURS` en al menos dos sesiones, con el 100 % de sus operaciones de
  datos ejercitadas y cero errores o alertas nuevos.
- **SC-004**: Ningún archivo JDBC se borra antes de que la aprobación de la puerta G-B quede registrada.
- **SC-005**: Al cerrar la Fase B hay un solo camino de acceso a datos en los cuatro servicios y ninguna mención
  vigente a `shoplab.persistence.mode` fuera de la historia (ADR, specs, changelogs).

## Assumptions

- El coordinador eligió el 2026-12-29 la definición de observación de FR-007 a FR-009; las 24 h quedan por confirmar.
- La condición de LAB-141 bloquea la Fase B entera, también `eval-service` y `catalog-service`.
- LAB-136, LAB-137, LAB-139 y LAB-140 están fusionadas y publicadas; LAB-138 también (mismo `retrieval-service`).
- Los dos modos ya se verificaron en local; no se repite esa verificación.
- No hace falta un ADR nuevo: el retiro ejecuta ADR-0041, que no se edita.
- `order-service` y `ticket-service` no existen todavía; esta historia no los crea.
- No hay receptores de alertas: las alertas se consultan, nadie recibe avisos.
- No se añaden endpoints HTTP, así que no se genera `requests.http`.
