# Feature Specification: Experimentos y registro de modelos con MLflow

**Feature Branch**: `feature/LAB-119-mlflow-experiment-tracking`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "LAB-119 (F8-04) Experimentos y registro de modelos con MLflow. Como desarrollador, quiero
registrar cada entrenamiento y versionar los modelos, para comparar experimentos y saber qué modelo está en uso y con qué
datos se entrenó. Criterios: MLflow tracking server en docker compose con backend en Postgres (esquema `mlflow`) y
artefactos en MinIO/S3 local; `train.py` (LAB-118) registra parámetros, métricas, matriz de confusión, versión del código
(commit) y hash del dataset en cada ejecución; modelo registrado en el Model Registry con firma de entrada/salida y
ejemplo de entrada; promoción por alias (`challenger` → `champion`) solo si el F1 macro en test supera al champion actual,
con la regla en código y no a mano; comparación de las variantes de LAB-118 visible en la UI de MLflow; ADR que explica la
elección de MLflow y su relación con Langfuse (LAB-64), que sigue siendo la herramienta para trazas de LLM. Funciona en
local: sí, MLflow y MinIO en docker compose. Depende de LAB-10 y LAB-118." Cuarta historia de la épica F8 · ML y MLOps
(LAB-115).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Levantar en local el servidor de seguimiento de experimentos con datos que sobreviven a los reinicios (Priority: P1)

Como desarrollador, quiero que el entorno local con `docker compose` incluya un servidor de seguimiento de experimentos
con su interfaz web, cuyos metadatos viven en la base Postgres del proyecto (esquema propio `mlflow`) y cuyos artefactos
(modelos, gráficos, informes) viven en un almacenamiento de objetos compatible con S3 también local, para tener un lugar
único donde ver todos los entrenamientos sin instalar nada fuera del repositorio ni depender de servicios en la nube.

**Why this priority**: Es la base de la historia: sin un servidor que reciba y conserve los registros, ni el registro de
ejecuciones ni el registro de modelos ni la promoción tienen dónde ocurrir. Es independiente de `train.py` y ya entrega
valor (una interfaz donde mirar).

**Independent Test**: Con el stack local apagado, ejecutar el comando de arranque documentado, abrir la interfaz web en el
navegador, crear una ejecución de prueba con un parámetro, una métrica y un archivo adjunto, reiniciar los contenedores
(sin borrar volúmenes) y comprobar que la ejecución, su métrica y su archivo siguen visibles.

**Acceptance Scenarios**:

1. **Given** un equipo con Docker y el stack local apagado, **When** el desarrollador levanta el stack con el comando
   documentado, **Then** el servidor de seguimiento y el almacenamiento de objetos arrancan, quedan saludables y la
   interfaz web responde en el puerto local documentado, sin pasos manuales previos (crear buckets, esquemas o usuarios).
2. **Given** el servidor en marcha, **When** se registra una ejecución con parámetros, métricas y un archivo, **Then** los
   metadatos quedan en el esquema `mlflow` de Postgres —sin tocar las tablas de otros módulos— y el archivo queda en el
   almacenamiento de objetos local.
3. **Given** ejecuciones ya registradas, **When** se reinician los contenedores sin eliminar volúmenes, **Then** todas las
   ejecuciones, métricas, archivos y modelos registrados siguen disponibles; y **When** el desarrollador apaga y vuelve a
   levantar el stack con el procedimiento normal de bajada, **Then** tampoco se pierden.
4. **Given** un equipo que no necesita MLflow (trabaja solo en backend o frontend), **When** levanta el stack local por
   defecto, **Then** el servidor de seguimiento y su almacenamiento no consumen recursos ni retrasan el arranque, y se
   activan solo cuando se piden de forma explícita.
5. **Given** que el esquema `mlflow` no existe o está vacío (primer arranque), **When** arranca el servidor, **Then**
   crea o migra su propio esquema sin intervención y sin requerir permisos sobre los esquemas de negocio (`orders`,
   `catalog`, retrieval, chat, eval).

---

### User Story 2 - Registrar automáticamente cada entrenamiento con todo lo necesario para reproducirlo y compararlo (Priority: P1)

Como desarrollador, quiero que cada ejecución de `train.py` (LAB-118) quede registrada sin pasos manuales con sus
parámetros (semilla, hiperparámetros elegidos, variante), sus métricas (F1 macro en validación cruzada y en `val`,
precisión, recall, calibración, latencia), la matriz de confusión como artefacto, la versión exacta del código (commit de
git) y la huella (hash) del dataset de LAB-117, para poder responder meses después «¿con qué datos y con qué código se
entrenó este modelo y cómo rindió?».

**Why this priority**: Es el criterio central de la historia: la trazabilidad de los experimentos. Sin ella el registro de
modelos (HU 3) no puede decir «con qué datos se entrenó».

**Independent Test**: Con el servidor en marcha, ejecutar `train.py` una vez sobre el dataset de LAB-117 y abrir la
interfaz: debe existir una ejecución nueva que muestre parámetros, métricas, la matriz de confusión, el commit y el hash
del dataset; repetir el entrenamiento con otra semilla y comprobar que aparece una segunda ejecución distinguible.

**Acceptance Scenarios**:

1. **Given** el servidor de seguimiento disponible y el dataset de LAB-117, **When** se ejecuta `train.py`, **Then** queda
   registrada una ejecución con: semilla, variante, hiperparámetros evaluados y elegidos, F1 macro en validación cruzada
   y en `val`, precisión y recall por clase, métricas de calibración, latencia por mensaje, tamaño de las particiones y la
   matriz de confusión como archivo visualizable.
2. **Given** un repositorio con un commit actual, **When** se registra la ejecución, **Then** queda guardado el
   identificador completo del commit y si el árbol de trabajo tenía cambios sin confirmar (ejecución «sucia»), de modo que
   una ejecución no reproducible desde el commit se distinga a simple vista.
3. **Given** el dataset `ml/data/intents/intents.jsonl`, **When** se registra la ejecución, **Then** queda guardado su
   hash SHA-256 (el mismo que ya consigna el manifiesto de entrenamiento de LAB-118), y dos ejecuciones sobre el mismo
   contenido muestran el mismo hash mientras que un cambio de un solo registro del dataset cambia el hash.
4. **Given** el mismo dataset, el mismo commit y la misma semilla, **When** se ejecuta `train.py` dos veces, **Then**
   aparecen dos ejecuciones distintas con parámetros y métricas idénticos, salvo las latencias, que dependen de la
   máquina (el registro no altera el determinismo del entrenamiento de LAB-118).
5. **Given** que el entrenamiento falla a mitad (p. ej. fuga de `test` detectada o dataset inválido), **When** termina con
   error, **Then** la ejecución registrada queda marcada como fallida con el motivo y no se registra ningún modelo.
6. **Given** que el servidor de seguimiento no está disponible al lanzar `train.py`, **When** el desarrollador no ha
   pedido desactivar el registro, **Then** el comando falla de inmediato, antes de gastar tiempo entrenando, con un
   mensaje que indica qué falta y cómo levantarlo; y **When** pide explícitamente entrenar sin registro, **Then** entrena
   y deja el artefacto local de LAB-118 con un aviso de que esa ejecución no queda en el registro.

---

### User Story 3 - Registrar el modelo ganador como versión con su firma y un ejemplo de entrada (Priority: P1)

Como desarrollador, quiero que el modelo seleccionado por `train.py` se registre en el registro de modelos como una
nueva versión numerada, con una firma explícita de entrada y salida y un ejemplo de entrada, vinculada a la ejecución que
lo produjo, para que cualquier consumidor (el servicio de inferencia de LAB-120, pruebas, otros desarrolladores) sepa qué
espera y qué devuelve el modelo y pueda cargarlo sin leer el código de entrenamiento.

**Why this priority**: Es el segundo entregable explícito: «saber qué modelo está en uso». Sin versiones y firma, LAB-120
no puede cargar «el modelo» de forma estable.

**Independent Test**: Tras un entrenamiento, abrir el registro de modelos en la interfaz: debe existir el modelo
`intent-classifier` con una versión nueva ligada a su ejecución, con la firma (entrada: texto del mensaje; salida: clase
predicha y probabilidades de las cinco intenciones) y un ejemplo de entrada; cargar esa versión en un proceso limpio y
clasificar un mensaje en español y otro en portugués.

**Acceptance Scenarios**:

1. **Given** una ejecución de entrenamiento exitosa, **When** `train.py` termina, **Then** se crea una versión nueva del
   modelo `intent-classifier` en el registro, enlazada a la ejecución origen (que muestra parámetros, métricas, commit y
   hash del dataset), y el número de versión crece de forma monótona con cada entrenamiento exitoso.
2. **Given** la versión registrada, **When** se inspecciona su firma, **Then** declara como entrada un texto de mensaje de
   cliente y como salida la intención predicha y las probabilidades de las cinco clases (`politica`, `producto`, `pedido`,
   `escalado`, `charla`) en su orden canónico; y se adjunta un ejemplo de entrada representativo.
3. **Given** una versión registrada, **When** otro proceso la carga por su nombre y versión, **Then** clasifica mensajes
   de ejemplo y devuelve resultados idénticos a los del artefacto local generado por LAB-118 para esos mismos mensajes.
4. **Given** una entrada que no cumple la firma (texto vacío, tipo no textual, lote sin la columna esperada), **When** se
   invoca el modelo cargado desde el registro, **Then** la firma rechaza o señala la entrada de forma explícita en lugar
   de producir una predicción silenciosa incorrecta.
5. **Given** un entrenamiento cuyo modelo no es el seleccionado (variantes perdedoras), **When** termina `train.py`,
   **Then** solo el modelo seleccionado se registra como versión; las variantes perdedoras quedan como ejecuciones
   comparables (HU 5) pero no como versiones del registro.

---

### User Story 4 - Promover un modelo a «champion» solo si supera al actual, con la regla en código (Priority: P1)

Como desarrollador, quiero que cada versión recién registrada reciba el alias `challenger` y que el paso a `champion`
ocurra únicamente si su F1 macro en `test` supera al del `champion` vigente, aplicando una regla escrita y probada en
código y no una decisión manual en la interfaz, para que «el modelo en uso» sea siempre el mejor medido y nadie degrade
sin querer el servicio con un modelo peor.

**Why this priority**: Es el criterio que da sentido al registro: gobernar qué modelo está en uso. Hace verificable la
regla («solo si supera») y elimina la promoción a mano como fuente de errores.

**Independent Test**: Con un registro vacío, entrenar y evaluar un primer modelo (queda `champion`); entrenar uno peor
(se queda como `challenger`, el `champion` no cambia); entrenar uno mejor (pasa a `champion` y el anterior deja de serlo),
y comprobar cada resultado por el alias y por el motivo registrado.

**Acceptance Scenarios**:

1. **Given** un registro sin ningún `champion`, **When** se evalúa en `test` la primera versión, **Then** se establece
   como `champion` (no hay incumbente al que superar) y queda registrado que fue por ausencia de incumbente.
2. **Given** un `champion` con F1 macro en `test` = X y una versión `challenger` con F1 macro en `test` > X, **When** se
   ejecuta la promoción, **Then** el alias `champion` pasa a la versión nueva, la anterior pierde el alias y queda
   anotado el motivo con ambos valores de F1 macro y las versiones implicadas.
3. **Given** un `champion` con F1 macro en `test` = X y una versión `challenger` con F1 macro en `test` ≤ X (incluido el
   empate exacto), **When** se ejecuta la promoción, **Then** el `champion` no cambia, el `challenger` conserva su alias y
   queda anotado que no se promovió y la diferencia de F1 macro.
4. **Given** una versión sin la métrica de F1 macro en `test` (todavía no evaluada) o con un valor no válido, **When** se
   intenta promover, **Then** la promoción se rechaza con un mensaje claro y ningún alias cambia.
5. **Given** que `champion` y `challenger` se evaluaron sobre contenidos distintos del dataset (hash distinto) y por tanto
   sobre particiones `test` distintas, **When** se intenta la promoción automática, **Then** no se promueve, se informa de
   que las métricas no son comparables y se indica cómo resolverlo (reevaluar el `champion` actual sobre el dataset
   vigente).
6. **Given** el alias `champion`, **When** otro proceso pide «el modelo `champion`», **Then** obtiene siempre la versión
   vigente sin conocer su número, y en ningún momento existen dos versiones con el alias `champion` ni una ventana en la
   que no exista ninguna durante un cambio.
7. **Given** la regla de promoción, **When** se ejecutan las pruebas automáticas, **Then** cada rama de la regla (sin
   incumbente, mejora estricta, empate, peor, métrica ausente, no comparable) está cubierta sin necesitar el servidor ni
   la red.

---

### User Story 5 - Comparar en la interfaz las variantes de LAB-118 lado a lado (Priority: P2)

Como desarrollador, quiero ver en la interfaz de MLflow, dentro de un mismo experimento, todas las variantes que compara
`train.py` (baseline de clase mayoritaria, TF-IDF + regresión logística, TF-IDF + `LinearSVC` calibrado y embeddings de
retrieval + regresión logística) con las mismas columnas de métricas, para decidir con evidencia qué enfoque conviene sin
abrir el JSON de entrenamiento ni un notebook.

**Why this priority**: Es el beneficio visible del seguimiento («comparar experimentos») pero depende de que HU 2 ya
registre; añade valor sobre ella sin bloquear las demás.

**Independent Test**: Tras un entrenamiento completo, abrir el experimento en la interfaz, seleccionar las ejecuciones de
las cuatro variantes y usar la vista de comparación: deben verse sus parámetros y métricas (F1 macro de validación
cruzada y de `val`, calibración, latencia, requiere servicio externo) en columnas homogéneas, y poder ordenarlas por F1
macro.

**Acceptance Scenarios**:

1. **Given** un entrenamiento completo de LAB-118, **When** se abre el experimento del clasificador de intención, **Then**
   aparecen las cuatro variantes como ejecuciones identificables por nombre de variante, agrupadas bajo la ejecución del
   entrenamiento que las produjo.
2. **Given** las ejecuciones de las variantes, **When** se usa la vista de comparación o se ordena por F1 macro, **Then**
   todas exponen el mismo conjunto de métricas con los mismos nombres, de modo que son comparables columna a columna.
3. **Given** varios entrenamientos a lo largo del tiempo (distinta semilla, dataset o commit), **When** se filtra o agrupa
   por hash del dataset o por commit, **Then** el desarrollador distingue qué ejecuciones son comparables entre sí.
4. **Given** una variante que depende de un servicio externo en inferencia (embeddings de retrieval), **When** se ve su
   ejecución, **Then** queda explícito (como parámetro o etiqueta) que requiere ese servicio, igual que en el manifiesto
   de LAB-118.

---

### User Story 6 - Dejar documentada la decisión de usar MLflow y su relación con Langfuse (Priority: P3)

Como desarrollador (actual o futuro), quiero un ADR que explique por qué se eligió MLflow para experimentos y registro de
modelos, qué alternativas se descartaron y cómo se reparte el terreno con Langfuse (LAB-64), que sigue siendo la
herramienta para trazas de LLM, para no duplicar herramientas ni confundir qué se mira dónde.

**Why this priority**: Los criterios lo exigen y la constitución (Principio VII) obliga a registrar las decisiones de
herramientas; no bloquea el funcionamiento.

**Independent Test**: Revisar el ADR nuevo en `docs/adr/` y comprobar que sigue la plantilla, está enlazado desde el
índice de ADR y responde las tres preguntas: por qué MLflow, qué se descartó y qué se mira en MLflow frente a Langfuse.

**Acceptance Scenarios**:

1. **Given** la plantilla de ADR del repositorio, **When** se revisa el ADR de esta historia, **Then** contiene contexto,
   decisión, alternativas consideradas y consecuencias, y figura en el índice de ADR.
2. **Given** que el proyecto ya usa Langfuse para trazas de LLM, **When** se lee el ADR, **Then** delimita por escrito el
   alcance de cada herramienta: MLflow para entrenamiento, métricas de modelos clásicos y registro de versiones; Langfuse
   para trazas de llamadas a modelos de lenguaje y prompts, sin solaparse.
3. **Given** que el almacenamiento de objetos y la base compartida son recursos del stack local, **When** se lee el ADR,
   **Then** deja claro dónde viven los metadatos y los artefactos, y qué cambia (o no) para el entorno de despliegue en el
   clúster.

---

### Edge Cases

- **Servidor de seguimiento caído a mitad del entrenamiento**: si la conexión se pierde después de empezar, el
  entrenamiento no debe quedar con un registro parcial engañoso; la ejecución se marca como incompleta o fallida y el
  artefacto local de LAB-118 se conserva igualmente, con un aviso claro. Nunca debe registrarse un modelo cuyo registro de
  parámetros o métricas esté incompleto.
- **Dos entrenamientos concurrentes** (dos terminales o un CI en paralelo): cada uno produce su propia ejecución y su
  propia versión sin pisarse; la promoción evalúa contra el `champion` vigente en el momento y nunca deja dos `champion`.
- **Árbol de trabajo con cambios sin confirmar o sin repositorio git** (p. ej. código copiado): la ejecución registra que
  el commit es «sucio» o desconocido en lugar de fallar o de inventar un commit.
- **Dataset modificado desde la última ejecución** (LAB-117 cambió o su revisión humana alteró etiquetas): el hash
  distinto separa las ejecuciones no comparables; la promoción no compara F1 macro de `test` de contenidos distintos sin
  avisar (ver HU 4, escenario 5).
- **Datos sensibles en lo registrado**: los parámetros, etiquetas y artefactos no deben contener datos personales ni
  secretos; el dataset de LAB-117 ya está enmascarado, y el ejemplo de entrada de la firma y la matriz de confusión usan
  texto sintético o enmascarado, nunca mensajes reales. Las credenciales del almacenamiento y de la base vienen del
  entorno y nunca se registran como parámetros.
- **Puertos, volúmenes o credenciales locales en conflicto** con otros servicios del stack (la base ya tiene volumen, un
  puerto ocupado, un almacenamiento de objetos ya existente para Langfuse): el arranque debe fallar o avisar con un
  mensaje claro y no corromper datos ajenos; el esquema `mlflow` es lo único que MLflow puede crear o modificar en la base.
- **Volumen de Postgres existente creado antes de esta historia**: el esquema `mlflow` se crea sin necesidad de recrear la
  base ni borrar volúmenes del desarrollador.
- **Etiqueta/alias ya existente apuntando a una versión borrada** o versión eliminada manualmente desde la interfaz: la
  promoción detecta el estado incoherente y lo reporta; no asume que el alias es válido.
- **Ejecuciones de prueba y de CI**: las pruebas automáticas de `ml/` no deben requerir servidor ni red (LAB-118, SC-006);
  el registro se prueba contra un almacén local temporal o un doble, y esas ejecuciones no contaminan el experimento
  real del desarrollador.
- **Modelo muy grande para el almacenamiento local**: el artefacto léxico es pequeño; si en el futuro un modelo (LAB-126)
  excediera los límites razonables del almacenamiento local, queda fuera de esta historia.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El entorno local con `docker compose` MUST ofrecer un servidor de seguimiento de experimentos con interfaz
  web y un almacenamiento de objetos compatible con S3, ambos opcionales: no se levantan en el arranque por defecto y se
  activan de forma explícita y documentada.
- **FR-002**: Los metadatos del seguimiento y del registro de modelos MUST persistir en la base Postgres del stack, en un
  esquema propio `mlflow`, sin leer ni modificar los esquemas de otros módulos; el arranque MUST crear o migrar ese
  esquema sin intervención manual, también sobre un volumen de datos existente.
- **FR-003**: Los artefactos (modelos, matrices de confusión, informes) MUST persistir en el almacenamiento de objetos
  local, con el contenedor/bucket y sus credenciales locales preparados automáticamente al arrancar, sin pasos manuales.
- **FR-004**: Los datos registrados (ejecuciones, métricas, artefactos, modelos y alias) MUST sobrevivir a reinicios y a
  la bajada normal del stack; borrarlos MUST requerir una acción explícita y documentada de eliminación de volúmenes.
- **FR-005**: Cada ejecución de `train.py` MUST registrar, sin intervención manual, en un experimento nombrado y estable
  para el clasificador de intención: semilla, variante seleccionada, hiperparámetros evaluados y elegidos, métricas de
  validación cruzada y de `val` (F1 macro, precisión y recall por clase, calibración, latencia por mensaje), tamaños de
  partición, y la matriz de confusión sobre `val` como artefacto (la de `test` se añade al evaluar para promover).
- **FR-006**: Cada ejecución MUST registrar el identificador completo del commit de git del código con el que se entrenó
  y una marca de si el árbol de trabajo tenía cambios sin confirmar; si no hay información de git disponible MUST
  registrar un valor explícito de «desconocido» sin fallar.
- **FR-007**: Cada ejecución MUST registrar el hash SHA-256 del dataset de entrenamiento, calculado con los saltos de línea
  normalizados y consignado igual en el manifiesto de LAB-118, de manera que dos ejecuciones sobre el mismo contenido
  compartan hash en cualquier sistema operativo y un cambio de contenido lo modifique.
- **FR-008**: Cada variante comparada por `train.py` (baseline, TF-IDF + regresión logística, TF-IDF + `LinearSVC`
  calibrado, embeddings de retrieval + regresión logística) MUST quedar como ejecución propia, identificada por el nombre
  de la variante, agrupada bajo la ejecución del entrenamiento que la produjo y con el mismo conjunto de nombres de
  métricas, de modo que sean comparables en la interfaz.
- **FR-009**: El registro MUST NOT alterar los resultados del entrenamiento: con la misma semilla, dataset y código,
  `train.py` MUST producir el mismo modelo, las mismas métricas y el mismo artefacto local de LAB-118 con registro activo,
  desactivado o con el servidor caído.
- **FR-010**: Si el seguimiento está activado y el servidor no responde al inicio, `train.py` MUST fallar antes de
  entrenar con un mensaje que indique qué falta y cómo levantarlo; MUST existir una opción explícita para entrenar sin
  registro, que deja el artefacto local y avisa de que la ejecución no queda registrada.
- **FR-011**: Si el entrenamiento falla, la ejecución registrada MUST quedar marcada como fallida con su motivo y MUST NOT
  registrarse ninguna versión de modelo.
- **FR-012**: El modelo seleccionado MUST registrarse en el registro de modelos bajo un nombre estable
  (`intent-classifier`) como una nueva versión numerada y enlazada a la ejecución que la produjo, con una firma de
  entrada/salida explícita y un ejemplo de entrada. Las variantes no seleccionadas MUST NOT crear versiones. Si la
  seleccionada no es autocontenida (depende de una caché local o de un servicio externo para clasificar texto nuevo), MUST
  NOT crearse versión y el comando MUST decirlo.
- **FR-013**: La firma MUST declarar como entrada el texto del mensaje del cliente y como salida la intención predicha y
  las probabilidades de las cinco clases en el orden canónico (`politica`, `producto`, `pedido`, `escalado`, `charla`); el
  ejemplo de entrada MUST ser sintético o enmascarado, nunca un mensaje real de cliente.
- **FR-014**: Una versión cargada desde el registro MUST producir predicciones y probabilidades equivalentes a las del
  artefacto local de LAB-118 para los mismos mensajes, y MUST señalar de forma explícita las entradas que no cumplan la
  firma.
- **FR-015**: Cada versión nueva MUST recibir el alias `challenger` al registrarse (reemplazando al `challenger` previo, de
  modo que haya a lo sumo un `challenger`).
- **FR-016**: La promoción de `challenger` a `champion` MUST implementarse en código del propio proyecto (no como acción
  manual en la interfaz) y MUST promover únicamente cuando el F1 macro en `test` de la versión candidata es
  **estrictamente mayor** que el del `champion` vigente; con empate, valor menor o métrica ausente o inválida, MUST NOT
  cambiar ningún alias.
- **FR-017**: Si no existe `champion`, la regla MUST establecer como `champion` la primera versión evaluada con una métrica
  válida, anotando que fue por ausencia de incumbente.
- **FR-018**: La regla MUST comparar solo métricas obtenidas sobre el mismo contenido de dataset (mismo hash); si difiere,
  MUST NOT promover automáticamente, informar de que no son comparables y de cómo resolverlo.
- **FR-019**: Toda decisión de promoción (promovida, no promovida, rechazada, no comparable) MUST quedar registrada en la
  propia versión del modelo con el motivo, ambos valores de F1 macro y las versiones implicadas, para auditarla después sin
  depender de los registros de la consola.
- **FR-020**: El cambio de `champion` MUST ser atómico desde la perspectiva de un consumidor: en ningún momento hay dos
  versiones con el alias `champion` ni una ventana sin ninguna una vez que existió una; y dos promociones concurrentes MUST
  resolverse sin dejar el alias en estado inconsistente.
- **FR-021**: El F1 macro en `test` que alimenta la regla MUST provenir de la evaluación única sobre `test` de LAB-118 y
  quedar asociado a la versión evaluada; `train.py` MUST NOT usar `test` para ajustar ni seleccionar, de modo que la
  promoción es el único uso de `test` para decidir, y esa excepción queda documentada en el ADR.
- **FR-022**: Ningún parámetro, etiqueta, ejemplo de entrada ni artefacto registrado MUST contener datos personales,
  credenciales ni secretos; las credenciales del almacenamiento y de la base MUST venir del entorno con valores locales
  obvios (nunca valores reales) y no figurar en los registros.
- **FR-023**: Las pruebas automáticas de `ml/` MUST ejecutarse en CI sin servidor de seguimiento, sin almacenamiento de
  objetos y sin red, usando un almacén local temporal o dobles, y MUST cubrir la regla de promoción en todas sus ramas
  (FR-016 a FR-018, FR-020), el registro de commit y hash, la firma, el modo sin registro y el fallo con servidor caído,
  sin reducir la cobertura exigida de ≥ 80 % en `ml/`.
- **FR-024**: MUST añadirse un ADR en `docs/adr/` (siguiendo la plantilla e índice vigentes) que registre la elección de
  MLflow, las alternativas descartadas, la relación con Langfuse (LAB-64; este sigue siendo la herramienta para trazas de
  LLM y prompts, MLflow para entrenamiento y registro de modelos clásicos) y el reparto de metadatos y artefactos.
- **FR-025**: La documentación de `ml/` y de la infraestructura local MUST explicar cómo levantar el seguimiento, dónde
  abrir la interfaz, cómo entrenar con y sin registro, cómo se promueve un modelo y cómo reiniciar el registro desde cero.
- **FR-026**: Esta historia MUST NOT modificar el comportamiento de los servicios de negocio, de `backend/`,
  `frontend/`, `ingest/` ni `eval/`, ni los registros de `ml/data/intents/intents.jsonl`; solo añade infraestructura local
  opcional, el registro en `ml/`, la regla de promoción y la documentación.

### Key Entities *(include if feature involves data)*

- **Experimento**: agrupación nombrada y estable de todas las ejecuciones del clasificador de intención; permite filtrar,
  comparar y ordenar entrenamientos a lo largo del tiempo.
- **Ejecución de entrenamiento**: un `train.py` completo con sus parámetros, métricas, artefactos (matriz de
  confusión), commit de código, estado del árbol de trabajo, hash del dataset y estado final (exitosa, fallida,
  incompleta). Agrupa las ejecuciones de variante.
- **Ejecución de variante**: el entrenamiento y la validación de una de las cuatro configuraciones comparadas, con las
  mismas métricas nombradas de forma homogénea para poder compararlas.
- **Modelo registrado (`intent-classifier`)**: nombre estable bajo el que se versionan los clasificadores de intención;
  agrupa sus versiones y los alias vigentes.
- **Versión de modelo**: instancia numerada y enlazada a su ejecución de origen, con firma de entrada/salida, ejemplo de
  entrada, F1 macro en `test` asociado, estado de evaluación y el historial de decisiones de promoción.
- **Alias (`challenger`, `champion`)**: apuntadores nombrados a una versión; `champion` es el modelo en uso y `challenger`
  la última versión candidata. A lo sumo una versión por alias.
- **Huella del dataset**: hash SHA-256 del contenido de `intents.jsonl`, que identifica con qué datos se entrenó y si dos
  ejecuciones son comparables.
- **Decisión de promoción**: resultado de aplicar la regla (promovida, no promovida, rechazada, no comparable, primera
  versión), con motivo, valores de F1 macro e identificadores de las versiones implicadas.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un desarrollador con el repositorio clonado y Docker instalado levanta el seguimiento y abre la interfaz
  web en menos de 5 minutos siguiendo solo la documentación, sin crear manualmente ningún bucket, esquema ni usuario.
- **SC-002**: El 100 % de las ejecuciones exitosas de `train.py` con el seguimiento activado quedan registradas con los
  cinco elementos exigidos (parámetros, métricas, matriz de confusión, commit y hash del dataset), verificable abriendo
  cualquier ejecución en la interfaz.
- **SC-003**: Después de reiniciar el stack sin borrar volúmenes, el 100 % de las ejecuciones, modelos registrados y
  alias previos siguen disponibles y sin cambios.
- **SC-004**: Con las mismas entradas y semilla, el entrenamiento produce el mismo modelo y las mismas métricas con el
  registro activado, desactivado o con el servidor caído (diferencia máxima de probabilidades < 1e-9).
- **SC-005**: Ante una batería de al menos seis casos (sin incumbente, mejora estricta, empate, peor, métrica ausente,
  dataset distinto), la regla de promoción deja el alias `champion` en la versión esperada en el 100 % de los casos, y
  en el 0 % de los casos queda más de una versión con ese alias; nunca se necesita una acción manual en la interfaz para
  promover.
- **SC-006**: El 100 % de las versiones registradas se pueden cargar por nombre y alias en un proceso limpio y devuelven
  las mismas clases y probabilidades que el artefacto local de LAB-118 sobre un lote de verificación.
- **SC-007**: Las cuatro variantes de un entrenamiento se pueden comparar en la interfaz en una sola vista, con las
  mismas columnas de métrica, en menos de 1 minuto desde que el desarrollador abre el experimento.
- **SC-008**: El stack local por defecto (sin pedir MLflow) no aumenta su tiempo de arranque ni sus contenedores en
  ejecución respecto al de hoy.
- **SC-009**: La suite de pruebas de `ml/` pasa en integración continua sin servidor, sin almacenamiento de objetos y sin
  red, manteniendo la cobertura ≥ 80 %.
- **SC-010**: Un revisor responde, leyendo solo el ADR nuevo, a las preguntas «por qué MLflow», «qué se descartó» y «qué
  miro en MLflow y qué miro en Langfuse» en menos de 5 minutos.

## Assumptions

- **Dependencias ya satisfechas**: LAB-10 (stack local con `docker compose` y Postgres) y LAB-118 (`train.py`,
  `evaluate.py`, manifiesto con semilla y hash del dataset) están integradas en `main`; esta historia amplía ese código
  en vez de reescribirlo. Los nombres exactos de módulos y la integración con `train.py` los fija el plan.
- **Tecnología dada por la historia**: MLflow, Postgres (esquema `mlflow`) y almacenamiento de objetos S3 local (MinIO o
  equivalente) vienen impuestos por los criterios de aceptación; la spec no decide versiones, imágenes ni puertos. Si el
  stack ya incluye un almacenamiento de objetos para Langfuse (perfil `llmops`), el plan decide si se reutiliza o se
  añade uno propio, con tal de no acoplar el ciclo de vida de MLflow al de Langfuse.
- **Opcionalidad del seguimiento en el stack**: igual que Langfuse, el seguimiento se activa de forma explícita (perfil
  o equivalente) para no cargar la máquina de quien no lo usa; el arranque por defecto no cambia.
- **Registro por defecto activado, con opción de desactivarlo**: `train.py` intenta registrar siempre; sin servidor falla
  rápido y existe una opción explícita para entrenar sin registro. Esta elección favorece que «cada entrenamiento» quede
  registrado frente a la comodidad de entrenar sin darse cuenta de que no se registró.
- **Una ejecución por variante bajo una ejecución del entrenamiento**: se interpreta «comparación de las variantes» como
  una ejecución hija por variante; solo la variante seleccionada genera una versión en el registro.
- **Origen del F1 macro de `test` para la promoción**: sale de la evaluación única de LAB-118 y se asocia a la versión;
  el orden es entrenar → seleccionar → registrar versión (`challenger`) → evaluar en `test` → aplicar la regla. Esto hace
  de la promoción el único uso decisorio de `test` y se documenta en el ADR; el umbral absoluto F1 macro ≥ 0,85 sigue
  siendo la comprobación de `evaluate.py` en LAB-118 y esta historia no añade un mínimo propio a la promoción.
- **Comparabilidad exigida entre `champion` y `challenger`**: como el dataset de LAB-117 sigue en revisión humana y puede
  cambiar de contenido, la promoción solo compara métricas de `test` evaluadas sobre el mismo hash de dataset; si no
  coinciden no promueve y pide reevaluar al `champion`. Es una decisión conservadora a confirmar en `/speckit-clarify` si
  se prefiere reevaluar automáticamente al incumbente.
- **Empate no promueve**: «supera» se interpreta como estrictamente mayor, para no cambiar de modelo sin evidencia.
- **Un único modelo registrado**: solo existe `intent-classifier`; el nombre podría ampliarse si F8 añade otros modelos
  (LAB-126), fuera de alcance.
- **Alcance de entorno**: solo el entorno local con `docker compose`; el despliegue del seguimiento en el clúster de dev,
  la autenticación de la interfaz, el control de acceso y copias de seguridad quedan fuera, y el ADR indica qué cambiaría.
- **Los datos locales son de desarrollo**: no se definen políticas de retención ni de limpieza de ejecuciones antiguas;
  basta con documentar cómo reiniciar el registro.
- **Fuera de alcance**: servir el modelo por HTTP desde el registro (LAB-120), conectar el clasificador con el chat
  (LAB-121), versionado de datos con DVC (LAB-122), model card y auditoría de sesgos (LAB-125), modelos con PyTorch
  (LAB-126), y registrar trazas de LLM o prompts (siguen en Langfuse, LAB-64 y LAB-85).
