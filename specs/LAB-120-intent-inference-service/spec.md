# Feature Specification: Servicio de inferencia del clasificador de intención

**Feature Branch**: `feature/LAB-120-intent-inference-service`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "LAB-120 (F8-05) Servicio de inferencia del clasificador con FastAPI. Como desarrollador,
quiero exponer el clasificador de intención por una API REST, para que el backend Java lo consuma sin conocer el modelo.
Criterios: servicio FastAPI `ml-service` con `POST /v1/intent` que recibe uno o varios mensajes y devuelve intención,
probabilidad por clase y versión del modelo; carga el modelo con alias `champion` desde el registro de MLflow al
arrancar y `POST /admin/reload` lo recarga sin reiniciar; validación de entrada con Pydantic (longitud máxima, idioma
esperado) y errores tipados, contrato en OpenAPI; `/health/live` y `/health/ready` (ready solo con el modelo cargado) y
métricas Prometheus de latencia, predicciones por clase y confianza media; latencia p95 < 50 ms por mensaje en CPU,
medida con un test de carga sencillo; tests con `TestClient` y un modelo de prueba, sin depender de MLflow en los tests
unitarios. Funciona en local: sí, en docker compose junto a MLflow. Depende de LAB-20 y LAB-119." Quinta historia de la
épica F8 · ML y MLOps (LAB-115).

## User Scenarios & Testing *(mandatory)*

El «consumidor» de estas historias es otro programa o un desarrollador: en LAB-121 será `chat-service`. El cliente final
no ve ningún cambio con esta historia.

### User Story 1 - Clasificar uno o varios mensajes por HTTP sin conocer el modelo (Priority: P1)

Como desarrollador del backend, quiero enviar uno o varios mensajes de cliente a `POST /v1/intent` y recibir para cada
uno la intención, la probabilidad de cada clase y la versión del modelo que respondió, para usar el clasificador sin
saber con qué librería se entrenó, cómo se preprocesa el texto ni dónde está guardado.

**Why this priority**: Es el objetivo de la historia y lo que desbloquea LAB-121. Todo lo demás protege u opera esta
capacidad.

**Independent Test**: Con el servicio en marcha y un modelo cargado, enviar un mensaje en español y después un lote con
mensajes en español y portugués, y comprobar que cada resultado trae una de las cinco intenciones, cinco probabilidades
que suman 1 y la versión del modelo, en el mismo orden de la petición.

**Acceptance Scenarios**:

1. **Given** el servicio con un modelo cargado, **When** se envía un único mensaje (`"¿dónde está mi pedido?"`),
   **Then** responde con un único resultado que contiene la intención, la probabilidad de las cinco clases (`politica`,
   `producto`, `pedido`, `escalado`, `charla`) y la versión del modelo.
2. **Given** el modelo cargado, **When** se envía un lote de mensajes en español y portugués dentro del límite, **Then**
   hay exactamente un resultado por mensaje, en el mismo orden, y todos fueron calculados con la misma versión.
3. **Given** la versión del modelo cargada, **When** se clasifica un mensaje sin datos personales por el servicio y por
   esa misma versión cargada directamente desde el registro, **Then** la intención coincide y las probabilidades difieren
   en menos de 1e-9.
4. **Given** un mensaje con identificadores en crudo (correo, teléfono, CPF o identificador de pedido de 32 caracteres),
   **When** se clasifica, **Then** el resultado es el mismo que el del mensaje enmascarado con las marcas de LAB-117
   (`[EMAIL]`, `[PHONE]`, `[CPF]`, `[ID]`…), y el dato en crudo no aparece en la respuesta, los registros ni las métricas.
5. **Given** el mismo mensaje y la misma versión, **When** se clasifica varias veces, solo o dentro de un lote, **Then**
   la intención y las probabilidades son idénticas.

---

### User Story 2 - Servir el modelo `champion` y declararse listo solo cuando lo tiene (Priority: P1)

Como operador del entorno local, quiero que el servicio cargue al arrancar la versión con alias `champion` del registro
de modelos (LAB-119) y que su estado de salud distinga «proceso vivo» de «listo para clasificar», para saber qué modelo
está en uso y no enviarle tráfico antes de tiempo.

**Why this priority**: Sin carga desde el registro no hay modelo que servir, y la regla de promoción de LAB-119 no
tendría efecto real.

**Independent Test**: Arrancar el servicio con un registro que tiene `champion` y comprobar que pasa a listo e informa de
esa versión; arrancarlo con un registro sin `champion` y comprobar que sigue vivo, no está listo y rechaza clasificar.

**Acceptance Scenarios**:

1. **Given** un registro con `intent-classifier@champion` en la versión N, **When** arranca el servicio, **Then**
   `/health/live` responde correcto, `/health/ready` pasa a correcto al terminar la carga y las respuestas informan N.
2. **Given** el registro inaccesible o sin ningún `champion`, **When** arranca el servicio, **Then** no se cae:
   `/health/live` es correcto, `/health/ready` no lo es e indica el motivo sin exponer credenciales ni direcciones con
   credenciales, y `POST /v1/intent` responde con un error tipado de «modelo no disponible».
3. **Given** un servicio que arrancó sin poder cargar el modelo, **When** el registro vuelve o se promueve un primer
   `champion`, **Then** el servicio lo carga solo en un reintento posterior (o antes con la recarga) y pasa a listo, sin
   reinicio.
4. **Given** un modelo ya cargado, **When** el registro deja de estar disponible, **Then** el servicio sigue clasificando
   con la versión en memoria y sigue listo.
5. **Given** una versión `champion` que no se puede cargar o que no cumple la firma de LAB-119 (entrada de texto; salida
   de intención y cinco probabilidades), **When** se intenta cargar, **Then** se rechaza, el servicio no queda listo y el
   motivo se registra.

---

### User Story 3 - Rechazar entradas inválidas con errores tipados y un contrato publicado (Priority: P1)

Como desarrollador consumidor, quiero que el servicio valide longitud, tamaño de lote e idioma, que cada rechazo tenga un
código estable y que todo esté descrito en un contrato OpenAPI, para construir el adaptador de LAB-121 sin leer el código
del servicio.

**Why this priority**: Es un criterio explícito y el contrato es lo que permite a Java consumir el servicio sin conocer
el modelo.

**Independent Test**: Enviar los casos inválidos de esta historia y comprobar estado, código y campo señalado; comparar
el contrato publicado con las respuestas reales.

**Acceptance Scenarios**:

1. **Given** el servicio listo, **When** se envía una petición sin mensajes, con lista vacía, o con un mensaje vacío o de
   solo espacios, **Then** se rechaza con un error tipado que señala la posición y el campo.
2. **Given** el límite de 4000 caracteres por mensaje, **When** se envía uno de 4000, **Then** se clasifica; **When** se
   envía uno de 4001, **Then** se rechaza con su código.
3. **Given** el límite de 32 mensajes por petición, **When** se envían 32, **Then** se clasifican; **When** se envían 33,
   **Then** se rechaza la petición.
4. **Given** el idioma opcional declarado por mensaje, **When** es `es`, `pt` o se omite, **Then** se clasifica; **When**
   es otro valor (p. ej. `en`), **Then** se rechaza indicando los idiomas admitidos.
5. **Given** un lote con un solo mensaje inválido, **When** se envía, **Then** se rechaza el lote completo, sin
   resultados parciales, indicando qué posiciones fallan.
6. **Given** un cuerpo mal formado, con campos desconocidos o tipos erróneos, **When** se envía, **Then** responde con el
   mismo formato de error tipado y nunca con un error interno ni con el texto recibido.
7. **Given** el contrato OpenAPI publicado, **When** corren las pruebas, **Then** fallan si el servicio expone rutas,
   campos o errores distintos de los del contrato.

---

### User Story 4 - Cambiar de modelo sin reiniciar (Priority: P2)

Como operador, quiero pedir `POST /admin/reload` después de promover un nuevo `champion`, para que el servicio pase a la
versión nueva sin reiniciarlo ni cortar el tráfico.

**Why this priority**: Es un criterio explícito y la base del procedimiento de despliegue y vuelta atrás de LAB-123,
pero el servicio ya aporta valor sin él.

**Independent Test**: Con la versión N cargada, mover el alias a N+1, pedir la recarga y comprobar que las respuestas
pasan a N+1; forzar un fallo de carga y comprobar que sigue N.

**Acceptance Scenarios**:

1. **Given** la versión N cargada y `champion` en N+1, **When** un solicitante autorizado pide la recarga, **Then** la
   respuesta informa la versión anterior y la nueva, y las clasificaciones siguientes usan N+1.
2. **Given** que `champion` sigue en N, **When** se pide la recarga, **Then** responde correcto indicando que no hubo
   cambio de versión.
3. **Given** que la versión nueva no se puede cargar o el registro no responde, **When** se pide la recarga, **Then**
   responde con un error tipado, la versión N sigue sirviendo y el servicio sigue listo.
4. **Given** peticiones de clasificación en curso, **When** se recarga, **Then** ninguna falla por la recarga y cada
   respuesta se calcula entera con una sola versión.
5. **Given** una petición de recarga sin la credencial de administración, con una errónea, o un servicio sin credencial
   configurada, **When** llega, **Then** se rechaza y el modelo no cambia.
6. **Given** `champion` devuelto a una versión anterior, **When** se pide la recarga, **Then** el servicio vuelve a ella.

---

### User Story 5 - Observar latencia, clases predichas y confianza (Priority: P2)

Como operador, quiero métricas en formato Prometheus de latencia, predicciones por clase y confianza media, para ver si
el servicio es rápido y si el reparto de intenciones o la seguridad del modelo cambian.

**Why this priority**: Criterio explícito y exigencia de la constitución (Principio VI); LAB-124 construye el drift
encima.

**Independent Test**: Clasificar un lote conocido, leer las métricas y comprobar que los contadores por clase, la
confianza acumulada y la latencia coinciden con las respuestas.

**Acceptance Scenarios**:

1. **Given** el servicio listo, **When** se clasifican N mensajes, **Then** las predicciones por clase suman N más y se
   puede calcular la confianza media (probabilidad de la clase elegida) por clase y versión.
2. **Given** peticiones correctas y rechazadas, **When** se leen las métricas, **Then** hay latencia observable con
   percentiles y un recuento de errores por código; las rechazadas no cuentan como predicciones.
3. **Given** una carga o recarga, **When** se leen las métricas, **Then** se ve la versión en uso y el resultado de la
   carga.
4. **Given** cualquier métrica o registro, **When** se inspecciona, **Then** no contiene texto de mensajes ni datos
   personales; los registros son estructurados y conservan el identificador de correlación recibido.

---

### User Story 6 - Levantarlo en local junto a MLflow y comprobar la latencia (Priority: P2)

Como desarrollador, quiero levantar el servicio con `docker compose` junto a MLflow y medir su latencia con un test de
carga sencillo, para reproducir el flujo entrenar → promover → recargar → clasificar en mi equipo.

**Why this priority**: Es la condición «funciona en local» y el criterio de latencia; depende de las historias
anteriores.

**Independent Test**: Partiendo del stack apagado, seguir solo la documentación hasta clasificar un mensaje y ejecutar el
test de carga.

**Acceptance Scenarios**:

1. **Given** el stack apagado, **When** se activa el perfil de ML, **Then** arrancan MLflow, sus dependencias y
   `ml-service`; el arranque por defecto (sin pedirlo) no cambia.
2. **Given** un `champion` promovido, **When** se siguen los pasos documentados, **Then** se obtiene una clasificación
   desde la máquina del desarrollador.
3. **Given** el servicio listo y caliente en CPU, **When** se ejecuta el test de carga (al menos 1000 peticiones de un
   mensaje, 10 concurrentes), **Then** el p95 es menor de 50 ms, no hay errores y el informe indica p50, p95, p99 y el
   equipo usado.

---

### Edge Cases

- **Mensaje solo con signos o emojis**: no está vacío; se clasifica y devuelve probabilidades válidas (con poca
  confianza), sin error interno.
- **Idioma real distinto de `es`/`pt` sin declarar** (p. ej. un texto en inglés): se clasifica; no hay detección
  automática de idioma.
- **Mensaje que tras el enmascarado queda solo en marcas** (p. ej. solo un correo): se clasifica sobre las marcas.
- **Nombres propios**: el enmascarado por patrones no los reconoce; por eso el texto nunca se registra ni se persiste.
- **Recargas simultáneas**: se resuelven de una en una y el servicio termina con una única versión coherente.
- **`champion` movido sin pedir recarga**: el servicio sigue con la versión cargada hasta la recarga o el reinicio.
- **Alias borrado o versión eliminada** con un modelo ya cargado: la recarga falla con error tipado y sigue el actual.
- **Registro que no responde**: la carga tiene un tiempo máximo; no deja la recarga ni el arranque colgados ni bloquea
  las clasificaciones en curso.
- **Modelo entrenado con versiones de librerías distintas** de las del servicio: si no carga o falla la clasificación de
  verificación, se rechaza como incompatible.
- **Cuerpo desmesurado**: se rechaza antes de procesarlo.
- **Petición mientras se carga el primer modelo**: error tipado de «modelo no disponible», reintentable.

## Requirements *(mandatory)*

### Functional Requirements

**Clasificación**

- **FR-001**: El servicio `ml-service` MUST exponer `POST /v1/intent`, que recibe una lista de 1 a 32 mensajes (un solo
  mensaje es una lista de uno), cada uno con su texto y, opcionalmente, su idioma.
- **FR-002**: La respuesta MUST contener un resultado por mensaje, en el mismo orden, con la intención y la probabilidad
  de las cinco clases (`politica`, `producto`, `pedido`, `escalado`, `charla`), y la versión del modelo usada. Las
  probabilidades MUST estar en `[0, 1]`, sumar 1 (±1e-6) y ser coherentes con la intención devuelta.
- **FR-003**: Todos los resultados de una respuesta MUST proceder de una única versión del modelo.
- **FR-004**: Antes de clasificar, el servicio MUST aplicar a cada texto el mismo enmascarado de datos personales usado
  en el dataset de LAB-117, para que el modelo reciba en uso lo mismo que vio al entrenarse.
- **FR-005**: Para el mismo texto enmascarado y la misma versión, el resultado MUST ser determinista y equivalente al de
  la versión cargada directamente del registro.
- **FR-006**: El servicio MUST NOT aplicar umbrales de confianza, enrutado ni traducción a las intenciones de LAB-36:
  devuelve las probabilidades y la decisión es del consumidor (LAB-121).
- **FR-007**: El servicio MUST NOT persistir los mensajes ni las predicciones, ni llamar a un LLM u otro servicio de
  modelos para clasificar.

**Validación, errores y contrato**

- **FR-008**: MUST rechazar mensajes vacíos o de solo espacios, textos de más de 4000 caracteres, lotes vacíos o de más
  de 32, idiomas declarados distintos de `es` y `pt`, tipos erróneos, campos desconocidos y cuerpos desmesurados. Los
  límites de longitud y lote MUST ser configurables, con esos valores por defecto.
- **FR-009**: Un lote con algún mensaje inválido MUST rechazarse completo, indicando posición y campo de cada fallo.
- **FR-010**: Todo error MUST usar un único formato tipado con código estable (convención `SLHD_*` del proyecto), mensaje
  legible y, si aplica, campos afectados; MUST distinguir entrada inválida, no autorizado, modelo no disponible, fallo de
  recarga y error interno, sin devolver el texto recibido, trazas internas ni secretos. Cada código MUST corresponder a
  un estado HTTP definido en un único punto.
- **FR-011**: La interfaz (rutas, esquemas, límites y errores) MUST estar descrita en un contrato OpenAPI versionado,
  verificado automáticamente contra el servicio y disponible para el consumidor Java según la convención de contratos del
  proyecto.

**Ciclo de vida del modelo**

- **FR-012**: Al arrancar, MUST cargar `intent-classifier@champion` del registro de MLflow y verificarlo (firma de
  LAB-119 y una clasificación de prueba) antes de declararse listo.
- **FR-013**: Si la carga inicial falla, el proceso MUST seguir vivo, no listo, rechazar clasificaciones con «modelo no
  disponible» y reintentar con esperas crecientes y acotadas hasta lograrlo.
- **FR-014**: Tras la primera carga, la versión MUST cambiar solo por recarga explícita o reinicio, y la caída del
  registro MUST NOT afectar a la clasificación ni al estado de listo.
- **FR-015**: `POST /admin/reload` MUST cargar el `champion` vigente sin reiniciar y sustituir el modelo solo si la carga
  y la verificación tienen éxito, informando versión anterior, versión actual y si cambió.
- **FR-016**: La recarga MUST NOT interrumpir ni mezclar versiones en las peticiones en curso, MUST serializar recargas
  simultáneas y MUST conservar el modelo anterior ante cualquier fallo.
- **FR-017**: `POST /admin/reload` MUST exigir una credencial de administración tomada del entorno; sin credencial
  configurada, la operación MUST estar deshabilitada.

**Salud y observabilidad**

- **FR-018**: `/health/live` MUST indicar que el proceso funciona, con independencia del modelo y del registro;
  `/health/ready` MUST ser correcto solo con un modelo cargado y verificado.
- **FR-019**: MUST exponer métricas Prometheus de latencia de clasificación, predicciones por clase, confianza (que
  permita calcular su media), errores por código, versión en uso y resultado de cargas y recargas.
- **FR-020**: Los registros MUST ser estructurados, propagar el identificador de correlación y la traza recibidos y
  registrar versión, tamaño del lote y duración; ni registros, ni métricas, ni trazas MUST contener texto de mensajes,
  datos personales o secretos.

**Rendimiento, entorno y pruebas**

- **FR-021**: La latencia p95 de una petición de un mensaje MUST ser menor de 50 ms en CPU, medida con un test de carga
  sencillo, repetible y documentado.
- **FR-022**: El servicio MUST ejecutarse con `docker compose` junto a MLflow, de forma opcional (el arranque por defecto
  no cambia), publicado solo en la máquina local, sin GPU y con las credenciales tomadas del entorno.
- **FR-023**: Las pruebas unitarias MUST ejercitar el servicio con su cliente de pruebas (`TestClient`) y un modelo de
  prueba, sin MLflow, almacenamiento, base de datos ni red, cubriendo clasificación, validación, salud, recarga con éxito
  y con fallo, autorización y métricas, con cobertura ≥ 80 %.
- **FR-024**: La documentación MUST explicar cómo levantar el servicio, obtener un `champion`, clasificar, recargar,
  volver a una versión anterior y medir la latencia.
- **FR-025**: Esta historia MUST NOT cambiar el comportamiento del chat, del resto de servicios, del dataset, del
  entrenamiento ni de la regla de promoción.

### Key Entities *(include if feature involves data)*

- **Mensaje a clasificar**: texto del cliente y, opcionalmente, su idioma (`es` o `pt`). Solo existe mientras dura la
  petición.
- **Resultado de intención**: intención elegida y probabilidad de cada una de las cinco clases para un mensaje.
- **Modelo en servicio**: la versión de `intent-classifier` cargada en memoria, identificada por su número y su momento
  de carga. Solo hay una activa.
- **Estado de disponibilidad**: vivo, y listo o no listo, con el motivo cuando no lo está.
- **Error tipado**: código estable, mensaje y campos o posiciones afectadas.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Con 1000 peticiones de un mensaje y 10 concurrentes en CPU, el 95 % responde en menos de 50 ms y ninguna
  falla.
- **SC-002**: Sobre un lote de verificación sin datos personales en español y portugués, el 100 % de las respuestas
  coincide en intención y probabilidades (diferencia < 1e-9) con la versión del registro.
- **SC-003**: El 100 % de los casos inválidos de la especificación se rechaza con su código; ninguno produce un error
  interno ni una predicción.
- **SC-004**: Tras promover un modelo, el operador lo pone en servicio en menos de 1 minuto, sin reiniciar y con 0
  peticiones fallidas durante el cambio.
- **SC-005**: Ante un registro caído o una versión defectuosa, el modelo ya cargado sigue atendiendo el 100 % de las
  peticiones válidas.
- **SC-006**: En 0 casos el servicio se declara listo sin poder clasificar.
- **SC-007**: En una inspección de registros, métricas y respuestas de error tras enviar mensajes con datos personales de
  ejemplo, aparecen 0 de esos datos.
- **SC-008**: Un desarrollador obtiene su primera clasificación en menos de 10 minutos siguiendo solo la documentación,
  con las imágenes ya descargadas.
- **SC-009**: El adaptador de LAB-121 puede escribirse usando solo el contrato publicado.
- **SC-010**: Las pruebas unitarias pasan en integración continua sin ningún servicio externo, con cobertura ≥ 80 %.

## Assumptions

- **Dependencias**: LAB-119 está en `main` (modelo `intent-classifier` con firma, alias `champion` y perfil `mlops`). La
  historia cita además LAB-20; se interpreta como la referencia del primer servicio Python/FastAPI del proyecto
  (`ingest`), cuyas convenciones se siguen, no como una dependencia funcional.
- **Tecnología dada por la historia**: FastAPI, Pydantic, MLflow, Prometheus y `TestClient` vienen de los criterios de
  aceptación. El plan decide versiones, puertos, imagen y librerías.
- **Ubicación del código**: la decide el plan (repositorio propio como `shoplab-ingest`, o este repositorio junto a
  `ml/`). La constitución dice hoy que `ml/` no se importa desde código de producción; si el plan lo coloca aquí
  reutilizando ese paquete, debe enmendar la constitución o justificar la excepción con un ADR.
- **«Idioma esperado»**: es un campo opcional que el consumidor declara y que solo admite `es` o `pt`. No se detecta el
  idioma a partir del texto, para no rechazar mensajes cortos o mixtos legítimos ni añadir latencia.
- **Límites**: 4000 caracteres coincide con el máximo que ya admite el chat, así LAB-121 no recibe rechazos por mensajes
  que el chat acepta; el lote de 32 es un valor prudente y configurable.
- **Enmascarado en inferencia**: la historia no lo pide, pero el modelo se entrenó con texto enmascarado y usa marcas
  como `[ID]` como señal. Se aplica el mismo enmascarado para evitar diferencias entre entrenamiento y uso. No cubre
  nombres propios.
- **Seguridad**: es un servicio interno. `POST /v1/intent` no exige autenticación de usuario en local; la recarga sí
  exige credencial porque cambia el modelo que atiende. La exposición en el clúster se decide en LAB-123.
- **Latencia**: «p95 < 50 ms por mensaje» se mide en el servicio ya caliente con peticiones de un solo mensaje, sin
  contar el arranque ni la carga del modelo. El test de carga se ejecuta a mano y documenta su resultado; no bloquea la
  integración continua, cuyos equipos no dan medidas estables.
- **Solo el modelo autocontenido**: LAB-119 no registra versiones que necesiten embeddings u otro servicio, así que
  `ml-service` no tiene dependencias de modelos en inferencia.
- **Fuera de alcance**: integrar el chat y la traza de Langfuse (LAB-121), imagen en GHCR y despliegue en Kubernetes
  (LAB-123), muestreo de predicciones y drift (LAB-124), paneles y alertas, model card (LAB-125), modelos de deep
  learning (LAB-126) y el riesgo de retraso (LAB-127).
