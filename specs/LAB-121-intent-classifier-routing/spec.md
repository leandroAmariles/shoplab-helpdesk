# Feature Specification: Enrutado del chat con el clasificador de intención

**Feature Branch**: `feature/LAB-121-intent-classifier-routing`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "LAB-121 (F8-06) Enrutado del chat con el clasificador de intención. Como cliente, quiero que
el chat entienda qué necesito antes de buscar, para recibir respuestas del tipo correcto más rápido. Contexto: LAB-36
introduce los filtros por intención con un primer clasificador; esta historia lo sustituye por el modelo entrenado sin
cambiar el contrato de los filtros. Criterios: chat-service llama a `ml-service` (LAB-120) antes del retrieval mediante un
puerto de salida y un adaptador HTTP con timeout corto; la intención con confianza ≥ umbral configurable aplica los
filtros de metadatos de LAB-36, por debajo del umbral se usa la vía actual (sin filtro o clasificación por LLM); si
`ml-service` no responde, el chat sigue funcionando por la vía actual (degradación controlada, sin error al cliente);
intención, confianza y versión del modelo se registran en la traza de Langfuse de cada turno; comparativa sobre el golden
(LAB-27): métricas de retrieval de LAB-28, latencia y coste con el clasificador frente a sin él y frente a la
clasificación por LLM; tests del adaptador con WireMock (respuesta válida, baja confianza, timeout). Depende de LAB-36,
LAB-59 y LAB-120." Sexta historia de la épica F8 · ML y MLOps (LAB-115).

## User Scenarios & Testing *(mandatory)*

El cliente final no ve ningún cambio en la pantalla ni en el contrato de eventos del chat: lo que cambia es *a qué parte de
la base se dirige la búsqueda* y, con ello, la calidad y la rapidez de la respuesta. Los consumidores intermedios son
`chat-service` (que decide el enrutado) y `ml-service` (que clasifica).

### User Story 1 - Dirigir la búsqueda con la intención que predice el modelo entrenado (Priority: P1)

Como cliente, quiero que el chat decida, antes de buscar, si mi mensaje trata de una política de la tienda, de un
producto o de un pedido, para que la búsqueda se limite a lo que corresponde y la respuesta llegue más rápido y sea del
tipo correcto.

**Why this priority**: Es el objetivo de la historia. Sin esta capacidad el modelo de LAB-117/LAB-119 y el servicio de
LAB-120 no tienen efecto en el producto.

**Independent Test**: Con `ml-service` en marcha y un `champion` cargado, enviar al chat un mensaje de política («¿cuál es
el plazo para devolver un producto?»), uno de producto («busco zapatillas para lluvia por menos de 200») y uno de pedido
(«¿dónde está mi pedido #12345?») y comprobar que cada búsqueda se dirige al subconjunto de la base que LAB-36 asigna a
esa intención, con los mismos filtros que habría aplicado con ella.

**Acceptance Scenarios**:

1. **Given** el clasificador por modelo seleccionado y `ml-service` listo, **When** el cliente envía un mensaje de
   política, **Then** `chat-service` consulta a `ml-service` antes de buscar y la búsqueda usa el filtro de conocimiento
   de política de LAB-36.
2. **Given** lo mismo, **When** el mensaje es de producto, **Then** la búsqueda usa el filtro de producto de LAB-36,
   incluidas las restricciones explícitas del mensaje (categoría, precio mínimo o máximo, en stock) que LAB-36 ya extrae.
3. **Given** lo mismo, **When** el mensaje es de pedido, **Then** la búsqueda usa el filtro de pedido de LAB-36 (temas
   configurados de envíos, devoluciones, pagos y garantías).
4. **Given** una intención con confianza suficiente que devuelve cero fragmentos con el filtro, **When** se busca,
   **Then** se aplica la relajación de filtros de LAB-36 exactamente como hoy: este cambio no altera ese comportamiento.
5. **Given** un mensaje en portugués o un mensaje mixto en español y portugués, **When** se clasifica, **Then** se enruta
   igual que uno en español con el mismo significado.
6. **Given** que el modelo predice `escalado` o `charla` con confianza suficiente, **When** el cliente envía el mensaje,
   **Then** la búsqueda sigue por la vía sin filtro (la actual), porque esas dos clases no tienen filtro de metadatos en
   LAB-36, y la traza registra la clase predicha.
7. **Given** un seguimiento corto («¿y en cuántas cuotas?») que sigue a una pregunta de otra intención, **When** se
   clasifica, **Then** el comportamiento de seguimiento de LAB-36 (heredar la intención anterior en un seguimiento corto
   y cortar el contexto previo al cambiar de intención) se conserva.
8. **Given** cualquier turno clasificado por el modelo, **When** se envía a `ml-service`, **Then** el texto del cliente
   viaja solo a `ml-service` y no aparece en registros, métricas ni trazas del adaptador.

---

### User Story 2 - Usar la clasificación solo cuando es fiable (Priority: P1)

Como cliente, quiero que el chat no me dirija a un subconjunto equivocado cuando el modelo duda, para que una mala
predicción no esconda la respuesta correcta.

**Why this priority**: Es un criterio explícito y protege la calidad: un filtro erróneo es peor que no filtrar.

**Independent Test**: Con un umbral conocido, clasificar mensajes de confianza justo por encima y justo por debajo y
comprobar que solo los primeros aplican filtros.

**Acceptance Scenarios**:

1. **Given** un umbral configurado, **When** la confianza de la intención predicha (la probabilidad de esa clase) es
   mayor o igual que el umbral, **Then** se aplican los filtros de LAB-36 de esa intención.
2. **Given** lo mismo, **When** la confianza es menor que el umbral, **Then** se busca como hoy sin filtro de intención,
   la respuesta se genera con normalidad y la traza registra la baja confianza.
3. **Given** una confianza exactamente igual al umbral, **When** se decide, **Then** se aplica el filtro (el criterio es
   «mayor o igual»).
4. **Given** un umbral modificado por configuración, **When** se reinicia `chat-service`, **Then** el nuevo umbral rige
   sin cambiar código; un valor fuera de `[0, 1]` impide arrancar con un mensaje claro.
5. **Given** una baja confianza, **When** se busca, **Then** el turno no se descarta ni devuelve error: el cliente recibe
   su respuesta.

---

### User Story 3 - Seguir funcionando cuando `ml-service` falla (Priority: P1)

Como cliente, quiero obtener mi respuesta aunque el servicio de clasificación esté caído, lento o no tenga modelo, para
que una dependencia de apoyo nunca deje el chat inutilizable.

**Why this priority**: Es un criterio explícito y una condición para poder activar el modelo en cualquier entorno.

**Independent Test**: Detener `ml-service`, repetir con uno que tarda más que el límite, con uno sin `champion` y con uno
que devuelve cuerpos inválidos, y comprobar que en todos los casos el cliente recibe su respuesta por la vía sin filtro.

**Acceptance Scenarios**:

1. **Given** `ml-service` inalcanzable, **When** el cliente envía un mensaje, **Then** el chat responde por la vía sin
   filtro, sin error ni aviso visible, y la traza registra el motivo (`error`).
2. **Given** `ml-service` que responde más allá del límite de tiempo, **When** se envía un mensaje, **Then** la espera
   se corta en el límite, la respuesta sigue por la vía sin filtro y la traza registra `timeout`.
3. **Given** `ml-service` sin modelo cargado (no listo), **When** se envía un mensaje, **Then** se trata como una caída:
   vía sin filtro y motivo registrado.
4. **Given** una respuesta que no cumple el contrato (estado de error, cuerpo ilegible, intención desconocida,
   probabilidades fuera de `[0, 1]` o que no suman 1, número de resultados distinto del de mensajes), **When** se recibe,
   **Then** se descarta entera y se actúa como en una caída, sin usar una intención dudosa.
5. **Given** `ml-service` caído de forma sostenida, **When** llegan varios turnos seguidos, **Then** cada uno añade como
   máximo el límite de tiempo configurado y ninguno falla; al volver `ml-service` el siguiente turno ya lo usa, sin
   reiniciar `chat-service`.
6. **Given** cualquiera de los casos anteriores, **When** se atiende el turno, **Then** el texto del cliente, los
   detalles internos y las direcciones de `ml-service` no llegan al cliente ni a los registros del adaptador más allá del
   motivo.

---

### User Story 4 - Ver en la traza qué entendió el clasificador (Priority: P2)

Como desarrollador, quiero que cada turno de la traza de Langfuse lleve la intención, la confianza y la versión del
modelo, para explicar por qué una respuesta se buscó donde se buscó y relacionarla con una versión concreta del modelo.

**Why this priority**: Es un criterio explícito y la base para diagnosticar y para el drift (LAB-124), pero el
enrutado ya aporta valor sin ella.

**Independent Test**: Enviar un turno confiado, uno de baja confianza y uno con `ml-service` caído, y comprobar en
Langfuse que cada traza lleva sus metadatos.

**Acceptance Scenarios**:

1. **Given** un turno clasificado por el modelo, **When** termina, **Then** su traza lleva la intención predicha, la
   confianza, el identificador del clasificador y la versión del modelo que respondió.
2. **Given** un turno de baja confianza, de clase sin filtro o con fallo, **When** termina, **Then** la traza lleva
   además el motivo por el que no se aplicó filtro (`low_confidence`, `timeout`, `error`, clase sin filtro), distinguible
   de «sin clasificador».
3. **Given** una caída o un timeout, **When** termina el turno, **Then** la traza lo indica y no inventa ni intención ni
   versión.
4. **Given** el trazado desactivado o con Langfuse caído, **When** se atiende un turno, **Then** el chat no cambia ni
   falla (la traza es aditiva, como en LAB-64).
5. **Given** cualquier traza, **When** se inspecciona, **Then** no contiene el texto del mensaje ni datos personales
   como parte de estos metadatos.
6. **Given** las trazas existentes de LAB-36 y LAB-64, **When** se consultan tras este cambio, **Then** conservan sus
   campos con el mismo nombre; solo se añade la versión del modelo.

---

### User Story 5 - Medir si el modelo mejora la búsqueda y a qué coste (Priority: P2)

Como desarrollador, quiero una comparativa sobre el dataset golden que enfrente la búsqueda con el clasificador por
modelo, sin clasificador, con las reglas actuales y con clasificación por un LLM, para decidir con evidencia si el modelo
se activa por defecto.

**Why this priority**: Es un criterio explícito y lo exige la constitución (Principio V: un cambio de retrieval sin
evaluación se rechaza). Depende de que el enrutado funcione.

**Independent Test**: Con el stack local y el golden indexados, ejecutar la comparativa y comprobar que informa, por
variante y sobre los mismos casos, las métricas de retrieval, la latencia y el coste.

**Acceptance Scenarios**:

1. **Given** el golden de LAB-27 y las métricas de LAB-28, **When** se ejecuta la comparativa, **Then** se miden las
   cuatro variantes sobre exactamente los mismos casos: **sin clasificador** (enrutado desactivado), **reglas** (el
   clasificador de LAB-36), **modelo** (esta historia) y **LLM** (clasificación por un modelo de lenguaje).
2. **Given** el resultado, **When** se lee, **Then** cada variante informa `hit_rate@k`, `recall@k` y `MRR`, global y por
   categoría, con su diferencia frente a «sin clasificador».
3. **Given** el resultado, **When** se lee, **Then** informa la latencia del paso de clasificación y de la recuperación
   completa (mediana y percentil 95) y el coste por variante (tokens y coste estimado del LLM; cero para las variantes
   locales, indicando el cómputo usado).
4. **Given** el resultado, **When** se lee, **Then** informa cuántos casos enruta cada variante con filtro y cuántos por
   la vía sin filtro (baja confianza, fallo o clase sin filtro) y, donde el caso lo permita, la intención acertada.
5. **Given** que una variante no está disponible (`ml-service` caído, sin acceso al LLM), **When** se ejecuta, **Then**
   la comparativa falla con un mensaje claro en lugar de emitir un informe engañoso.
6. **Given** la misma ejecución repetida con la misma versión del modelo, **When** se compara, **Then** el informe es
   reproducible (mismas métricas de calidad) y declara versión del modelo, umbral, dataset y fecha.
7. **Given** el informe, **When** se decide la activación por defecto, **Then** la decisión y su motivo quedan escritos
   en `validation.md` (se activa por defecto solo si no empeora `hit_rate@k`, `recall@k` ni `MRR` frente a las reglas).

---

### User Story 6 - Elegir el clasificador por configuración y volver atrás (Priority: P2)

Como operador, quiero elegir con configuración si el chat clasifica con las reglas o con el modelo, para activar el modelo
por entorno y volver a las reglas sin cambiar código ni perder el servicio.

**Why this priority**: Hace el cambio reversible y permite medir cada variante; el entorno de despliegue del servicio de
ML llega en LAB-123.

**Independent Test**: Arrancar `chat-service` con cada valor de configuración y comprobar qué clasificador atiende y qué
registra la traza; cambiar de uno a otro reiniciando.

**Acceptance Scenarios**:

1. **Given** la configuración seleccionando las reglas, **When** arranca `chat-service`, **Then** el comportamiento y
   las trazas son los de LAB-36, sin llamadas a `ml-service`.
2. **Given** la configuración seleccionando el modelo, **When** arranca, **Then** el chat llama a `ml-service` en cada
   turno clasificable y no necesita las reglas para decidir la intención.
3. **Given** el modelo seleccionado pero la dirección de `ml-service` ausente o inválida, **When** arranca, **Then**
   no arranca y muestra un mensaje claro que nombra la propiedad errónea; nunca arranca a medias en silencio.
4. **Given** un entorno sin `ml-service` (el clúster de DEV hasta LAB-123), **When** se despliega la versión nueva con la
   configuración por defecto, **Then** el chat sigue como hoy, sin errores ni latencia añadida.
5. **Given** `make up` en local, **When** se activa el perfil de ML, **Then** el chat alcanza `ml-service` por su
   dirección interna y se pueden repetir los escenarios de las historias anteriores; sin ese perfil nada cambia.

---

### Edge Cases

- **Clase `charla`**: el modelo puede predecir `charla` para un saludo; la respuesta de cortesía (LAB-114) sigue
  decidiéndose por su detector previo a la recuperación, no por el modelo. Un mensaje que el detector de LAB-114 resuelve
  no llega a clasificarse.
- **Clase `escalado`**: se enruta sin filtro y se registra; la oferta de un agente humano es de LAB-40.
- **Mensaje mixto** (cortesía más pregunta real): se clasifica el mensaje completo como hoy; el comportamiento de LAB-114
  no cambia.
- **Seguimiento corto con baja confianza del modelo**: se conserva el comportamiento de LAB-36 (heredar la intención de
  la pregunta anterior); no se pierde por cambiar el clasificador.
- **Clasificación de la pregunta anterior**: el turno necesita la intención del mensaje actual y la de la última pregunta
  real; ambas se obtienen en una sola llamada a `ml-service` (lote), no en dos.
- **Mensaje de más de 4000 caracteres, vacío o solo con signos**: el chat ya los limita o gestiona antes; si
  `ml-service` los rechaza, se trata como error y se busca sin filtro.
- **`ml-service` recargó el `champion` entre dos turnos**: cada turno registra la versión que respondió; el chat no
  guarda estado de versión.
- **Respuesta con una clase que el chat no conoce** (el modelo añade una sexta): se descarta como respuesta inválida.
- **Una sola llamada lenta**: consume como máximo el tiempo límite; el resto del turno (búsqueda, generación) no se
  retrasa más.
- **Mensaje con datos personales**: viaja solo a `ml-service`, que lo enmascara antes de clasificar; el chat no lo
  duplica en registros ni trazas.
- **Reintentos**: una clasificación fallida no se reintenta dentro del mismo turno, para no sumar latencia.
- **Baja confianza en un caso donde el filtro habría acertado**: es el precio de la regla del umbral; la comparativa
  mide el efecto.

## Requirements *(mandatory)*

### Functional Requirements

**Clasificación y enrutado**

- **FR-001**: `chat-service` MUST obtener la intención de cada turno clasificable de `ml-service` (LAB-120) antes del
  retrieval, mediante el puerto de salida de clasificación existente (`IntentClassifierPort`) y un adaptador HTTP nuevo;
  el caso de uso de LAB-36 MUST NOT cambiar de contrato ni conocer el modelo.
- **FR-002**: El adaptador MUST traducir las cinco clases del modelo a las tres intenciones de recuperación de LAB-36:
  `politica` → política, `producto` → producto, `pedido` → pedido. `escalado` y `charla` MUST NOT producir filtro y se
  enrutan por la vía sin filtro, registrando la clase predicha.
- **FR-003**: La confianza de una predicción MUST ser la probabilidad de la clase elegida. Con confianza mayor o igual que
  el umbral configurable, MUST aplicarse el filtro de metadatos de LAB-36 de esa intención; con confianza menor, MUST
  usarse la vía sin filtro.
- **FR-004**: Las restricciones de filtro explícitas del mensaje (tema de política, categoría, precio mínimo y máximo,
  en stock) MUST seguir extrayéndose de forma determinista como en LAB-36 para la intención elegida; el modelo no las
  produce y el contrato de filtros hacia `retrieval-service` MUST permanecer sin cambios.
- **FR-005**: La relajación de filtros, los umbrales de similitud y el resto del enrutado de LAB-36 MUST conservarse
  tal cual; esta historia solo sustituye de dónde sale la intención.
- **FR-006**: El comportamiento de seguimiento (heredar la intención anterior en un seguimiento corto, cortar el
  contexto previo al cambiar de intención) MUST conservarse con el clasificador por modelo.
- **FR-007**: Un turno MUST NOT hacer más de una llamada a `ml-service`; la intención del mensaje actual y la de la
  pregunta anterior MUST obtenerse en un único lote.
- **FR-008**: El mensaje enviado a `ml-service` MUST ser el mensaje del cliente tal como lo recibe el chat (no la
  consulta reescrita de LAB-37); el idioma MUST omitirse, porque el chat no lo declara.
- **FR-009**: `chat-service` MUST NOT llamar a `POST /admin/reload` ni enviar credenciales de administración a
  `ml-service`; solo usa la clasificación.

**Degradación controlada**

- **FR-010**: La llamada MUST tener un tiempo máximo corto y configurable (por defecto el de LAB-36, 200 ms, coherente con
  el p95 < 50 ms de `ml-service`). Al vencerlo, el turno MUST continuar por la vía sin filtro.
- **FR-011**: Ante inalcanzable, no listo (`503`), entrada rechazada (`413`/`422`), error interno o respuesta inválida
  (estado, cuerpo, clase desconocida, probabilidades inválidas, número de resultados distinto), el turno MUST continuar
  por la vía sin filtro y MUST NOT producir error al cliente.
- **FR-012**: Una respuesta inválida MUST descartarse entera; el adaptador MUST NOT usar resultados parciales ni
  inferir una intención de una respuesta dudosa.
- **FR-013**: Una clasificación fallida MUST NOT reintentarse dentro del mismo turno. Un fallo sostenido MUST añadir como
  máximo el tiempo límite por turno y MUST NOT impedir que el servicio se use en cuanto vuelva, sin reiniciar el chat.
- **FR-014**: Ningún fallo del adaptador MUST llegar al cliente ni exponer textos de mensajes, direcciones internas o
  detalles de `ml-service`.

**Configuración**

- **FR-015**: El clasificador MUST seleccionarse por configuración entre las reglas de LAB-36 y el modelo, y el
  umbral, el tiempo máximo y la dirección de `ml-service` MUST ser configurables por entorno. Una configuración inválida
  (umbral fuera de `[0, 1]`, tiempo no positivo, dirección ausente con el modelo seleccionado) MUST detectarse al
  arrancar con un mensaje claro.
- **FR-016**: Hasta que la comparativa lo decida (FR-024), la selección por defecto MUST seguir siendo la de LAB-36 (las
  reglas); el valor por defecto del umbral para el modelo MUST fijarse con la medición, no heredarse sin comprobar.
- **FR-017**: Volver a las reglas MUST requerir solo cambiar la configuración y reiniciar `chat-service`.

**Observabilidad y privacidad**

- **FR-018**: La traza de Langfuse de cada turno MUST registrar la intención predicha, la confianza, el identificador del
  clasificador y la versión del modelo (la devuelta por `ml-service`), y el motivo cuando no se aplicó filtro (baja
  confianza, tiempo agotado, error, clase sin filtro, enrutado desactivado). Los campos de LAB-36 y LAB-64 MUST conservar
  su nombre; la versión del modelo se añade sin romper consumidores.
- **FR-019**: Con un fallo del adaptador, la traza MUST registrar el motivo y MUST NOT inventar intención ni versión.
- **FR-020**: El chat MUST exponer métricas de la clasificación (llamadas por resultado, latencia, intenciones y
  fallbacks por motivo), sin etiquetas con texto de mensajes ni identificadores de cliente, siguiendo la constitución
  (Principio VI).
- **FR-021**: El texto del cliente MUST NOT aparecer en registros, métricas ni trazas del adaptador; los registros del
  adaptador MUST conservar el identificador de correlación y la traza distribuida recibidos y propagarlos a `ml-service`.

**Contrato y pruebas**

- **FR-022**: El adaptador MUST construirse a partir del contrato publicado de `ml-service` en `shoplab-contracts`
  (`ml/v1`), y una prueba de contrato MUST fallar si el contrato y el adaptador divergen.
- **FR-023**: Las pruebas del adaptador MUST usar WireMock y cubrir al menos: respuesta válida con intención confiada,
  baja confianza, timeout, servicio no listo, error de servidor, cuerpo ilegible, clase desconocida, probabilidades
  inválidas, número de resultados incorrecto y las tres intenciones más `escalado` y `charla`; además, pruebas del caso
  de uso de que el turno responde en cada degradación. La cobertura de los módulos modificados MUST ser ≥ 80 %.

**Medición**

- **FR-024**: MUST existir una comparativa reproducible sobre el golden (LAB-27) con las métricas de LAB-28 que enfrente
  *sin clasificador*, *reglas*, *modelo* y *LLM*, sobre los mismos casos, con `hit_rate@k`, `recall@k`, `MRR` (global y
  por categoría), latencia (mediana y p95) del paso de clasificación y de la recuperación, coste (tokens y coste estimado
  del LLM; cómputo local para las demás) y casos enrutados con filtro frente a sin filtro. La decisión sobre la
  activación por defecto MUST quedar escrita con el informe en `validation.md`.
- **FR-025**: La variante *LLM* MUST existir solo como variante de medición (no se selecciona en producción) y MUST
  reutilizar la pasarela de modelos y las trazas existentes para obtener tokens y coste.
- **FR-026**: La comparativa MUST fallar con un mensaje claro si falta alguna variante, en lugar de informar un
  resultado parcial; MUST seguir el formato tabular de LAB-37/LAB-38 (CSV y resumen) y declarar versión del modelo, umbral,
  dataset y fecha.

**Alcance**

- **FR-027**: Esta historia MUST NOT cambiar `ml-service`, el entrenamiento, el dataset de LAB-117, el contrato de
  eventos del chat ni la pantalla Angular, y MUST NOT usar el modelo para decidir la charla (LAB-114) ni la derivación a un
  agente (LAB-40).

### Key Entities *(include if feature involves data)*

- **Predicción de intención**: lo que devuelve `ml-service` para un mensaje: intención predicha entre cinco clases,
  probabilidad de cada una y versión del modelo.
- **Decisión de enrutado**: el resultado de aplicar umbral y traducción a una predicción: filtro de política, producto o
  pedido; o vía sin filtro con su motivo (baja confianza, tiempo agotado, error, clase sin filtro, desactivado).
- **Umbral de confianza**: valor configurable en `[0, 1]` por encima del cual (inclusive) se confía en la predicción.
- **Metadatos de la traza del turno**: intención, confianza, clasificador, versión del modelo y motivo de no aplicar
  filtro.
- **Variante de comparación**: una de las cuatro formas de clasificar medidas sobre los mismos casos: sin clasificador,
  reglas, modelo, LLM.
- **Informe comparativo**: resultado reproducible con métricas de retrieval, latencia, coste y casos enrutados por
  variante, global y por categoría.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Con el modelo seleccionado y `ml-service` listo, el 100 % de los mensajes del golden con intención
  predicha confiada se busca con el mismo filtro que LAB-36 aplica a esa intención.
- **SC-002**: Con `ml-service` detenido, lento, sin modelo o con respuestas inválidas, el 100 % de los turnos devuelve su
  respuesta al cliente sin error y la espera añadida por turno no supera el tiempo máximo configurado.
- **SC-003**: El 100 % de los turnos clasificados por el modelo lleva en su traza intención, confianza, clasificador y
  versión del modelo, y el 100 % de los turnos sin filtro lleva el motivo.
- **SC-004**: El paso de clasificación por modelo añade menos de 100 ms (p95) al turno en el entorno local con
  `ml-service` caliente, medido en la comparativa.
- **SC-005**: La comparativa informa, para las cuatro variantes sobre los mismos casos, calidad (`hit_rate@k`,
  `recall@k`, `MRR`), latencia y coste, y dos ejecuciones con la misma versión de modelo dan las mismas métricas de
  calidad.
- **SC-006**: El modelo se activa por defecto solo si la comparativa muestra que no empeora `hit_rate@k`, `recall@k` ni
  `MRR` frente a las reglas; en cualquier caso la decisión y su motivo constan por escrito.
- **SC-007**: En una inspección de registros, métricas y trazas tras enviar mensajes con datos personales de ejemplo, el
  texto de los mensajes aparece 0 veces en lo que produce el adaptador.
- **SC-008**: Un operador vuelve de «modelo» a «reglas» cambiando solo la configuración y reiniciando, con 0 turnos
  fallidos.
- **SC-009**: Las pruebas del adaptador y del caso de uso pasan en integración continua sin `ml-service`, MLflow ni red
  externa, con cobertura ≥ 80 % en los módulos modificados.

## Assumptions

- **Dependencias**: LAB-36 (puerto `IntentClassifierPort`, `IntentFilterMapper`, filtros, relajación y traza de intención)
  y LAB-59 (`chat-service` como repositorio propio) están en `main`. LAB-120 está fusionada: el servicio, su contrato
  `POST /v1/intent` (lote de 1 a 32 mensajes, cinco probabilidades y `modelVersion`) y el perfil `mlops` existen; el
  contrato publicado vive en `shoplab-contracts` (`ml/v1/ml-api.yaml`).
- **«La vía actual»**: la historia habla de «sin filtro o clasificación por LLM». Se interpreta como lo que LAB-36 ya hace
  ante baja confianza, error o timeout: búsqueda en la base de conocimiento sin filtro de intención. La clasificación por
  LLM **no** es una vía de producción: es la variante de medición de la comparativa (FR-025). Si se prefiere que, ante un
  fallo del modelo, el chat recurra a las reglas de LAB-36 en lugar de no filtrar, hay que decidirlo antes del plan, porque
  cambia el diseño y el informe.
- **Reglas y modelo no conviven por turno**: se elige uno por configuración. Las reglas se conservan como variante
  seleccionable, como línea base de la comparativa y como proveedor de las restricciones de filtro (FR-004).
- **Selección por defecto**: se mantienen las reglas hasta que la comparativa lo decida; así el clúster de DEV, donde
  `ml-service` no se despliega hasta LAB-123, no cambia. Hoy solo se ejecuta en local con el perfil `mlops`.
- **Umbral del modelo**: las probabilidades de un clasificador de cinco clases no tienen la misma escala que las
  puntuaciones de las reglas, por eso el valor por defecto del modelo se fija con la medición (FR-016) y no se hereda el
  0,60 de LAB-36 sin comprobar.
- **Tiempo máximo**: se mantiene el límite de 200 ms de LAB-36 como valor inicial; `ml-service` mide un p95 de 33–46 ms por
  mensaje en CPU (validación de LAB-120). Se ajusta con la medición.
- **Caso de uso sin cambios de contrato**: el cambio entra por el puerto; no se modifica la orquestación del turno más que
  para obtener, en una sola llamada, las dos intenciones que ya necesita (actual y anterior).
- **Idioma**: el chat no declara idioma; `ml-service` clasifica sin él y admite español y portugués.
- **Medición**: la comparativa vive junto a las demás (`shoplab-eval`, sobre la ruta de vista previa del chat existente), en
  el mismo formato que `rerank-compare`. «Coste» del LLM sale de los tokens y precios de la pasarela; los
  clasificadores locales cuestan cero en tokens y se informa su cómputo. Dónde se escribe cada pieza lo decide el plan.
- **Repositorios afectados**: `shoplab-chat-service` (adaptador, configuración, métricas, traza), `shoplab-eval`
  (comparativa y variante LLM), `shoplab-contracts` (solo si el contrato de la vista previa necesita el campo del
  clasificador o la versión del modelo) y este repositorio (especificación, compose y documentación).
- **Fuera de alcance**: cambios en `ml-service`, el entrenamiento y el dataset (LAB-117/LAB-119/LAB-120); despliegue del
  servicio de ML en Kubernetes y su imagen (LAB-123); muestreo y drift de predicciones (LAB-124); decidir la charla o la
  derivación a un agente con el modelo (LAB-114, LAB-40); obtener filtros desde el modelo; el reescrito de consultas
  (LAB-37) y la pantalla Angular.
