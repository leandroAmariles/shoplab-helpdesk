# Implementation Plan: LAB-121 Enrutado del chat con el clasificador de intención

**Branch**: `feature/LAB-121-intent-classifier-routing` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-121-intent-classifier-routing/spec.md`

## Summary

`shoplab-chat-service` aprende a obtener la intención de cada turno de `ml-service` (LAB-120) sin tocar el contrato de los
filtros de LAB-36. Se añade un adaptador HTTP, `HttpIntentClassifierClient`, tras el puerto `IntentClassifierPort` ya
existente. El adaptador envía en **una sola llamada** el mensaje actual y la última pregunta real, traduce las cinco clases
a las tres intenciones de recuperación (`escalado` y `charla` no producen filtro), valida la respuesta entera y reutiliza el
extractor determinista de LAB-36 para las restricciones de filtro (tema, categoría, precio, stock), que el modelo no
produce. El umbral, el tiempo máximo y la dirección de `ml-service` son configurables; cualquier fallo o baja confianza
termina en la búsqueda sin filtro de LAB-36, nunca en un error del turno. El clasificador se **elige por configuración** y
**por defecto siguen siendo las reglas** hasta que la comparativa decida.

La traza de Langfuse y las métricas ganan la versión del modelo, la clase predicha y el motivo de no filtrar (aditivo). La
medición vive en `shoplab-eval`: un comando `intent-compare` enfrenta cuatro variantes (**sin clasificador**, **reglas**,
**modelo**, **LLM**) sobre el golden usando la vista previa de recuperación del chat, ampliada para enrutar por intención
con la variante pedida. La variante LLM existe solo en esa vista previa. Sin cambios en `ml-service`, en
`shoplab-contracts` ni en la pantalla.

## Technical Context

**Language/Version**: Java 21 (`shoplab-chat-service`), Python 3.12 (`shoplab-eval`)  
**Primary Dependencies**: Spring Boot 4.x / WebFlux `WebClient` / Micrometer / Spring AI 2.0 (variante LLM) en el chat; biblioteca estándar y `pytest` en eval  
**Storage**: N/A (sin estado ni persistencia nueva)  
**Testing**: JUnit 5 + Mockito + `StepVerifier` + WireMock (adaptador), BlockHound (sin bloqueos en el event loop), pruebas del caso de uso con dobles del puerto, prueba de contrato contra `ml/v1/ml-api.yaml`; `pytest` con un cliente de vista previa falso (eval)  
**Target Platform**: contenedores Linux; docker compose local con el perfil `mlops` (DEV de clúster sin `ml-service` hasta LAB-123)  
**Project Type**: multi-repositorio: `shoplab-chat-service` + `shoplab-eval` + `shoplab-helpdesk` (spec, compose, docs)  
**Performance Goals**: paso de clasificación por modelo < 100 ms p95 añadidos al turno (SC-004); cero llamadas bloqueantes  
**Constraints**: ≥ 80 % de cobertura y 0 hallazgos de Checkstyle/PMD en los repositorios tocados; el texto del cliente no aparece en registros, métricas ni trazas; el flujo con las reglas seleccionadas queda idéntico; ≤ 1 llamada a `ml-service` por turno; límite de línea 121  
**Scale/Scope**: una llamada HTTP por turno clasificable (lote de 1 o 2 mensajes, dentro del máximo de 32 de `ml-service`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Modular Monolith First**: N/A desde la constitución 1.0.3 (LAB-130): el sistema ya son servicios; no se crea ninguno.
  **PASS**
- **II. Hexagonal Architecture and Domain Purity**: el caso de uso sigue hablando solo con `IntentClassifierPort`; el adaptador
  HTTP vive en `infrastructure/out/intent`, el extractor de pistas es un componente de infraestructura compartido por los dos
  adaptadores, la configuración en `config/`. Constantes en `model/constants`, enums en `model/enums`. **PASS**
- **III. English Identifiers, Typed Errors**: identificadores en inglés; los fallos del adaptador son excepciones tipadas que el
  caso de uso convierte en `IntentFallbackReason`; nunca un `ResponseEntity`. **PASS**
- **IV. Test-First with Coverage Gate**: cada tarea lleva sus pruebas; WireMock cubre los escenarios del FR-023; el modelo y el LLM
  son dobles en CI; cobertura ≥ 80 %. **PASS**
- **V. Evaluation-Driven RAG**: US5 mide `hit_rate@k`/`recall@k`/`MRR`, latencia y coste sobre el golden; el modelo no se activa por
  defecto sin ese resultado (FR-016, SC-006). **PASS**
- **VI. Observability and Safe AI Handling**: métricas Micrometer con etiquetas acotadas, metadatos aditivos en Langfuse, registros
  sin texto del cliente, `X-Request-Id`/`traceparent` propagados. **PASS**
- **VII. Simplicity and Documented Decisions**: sin circuito, sin caché, sin reintentos, sin servicio nuevo; las decisiones están en
  `research.md`. No hace falta un ADR: el servicio ya lo cubre ADR-0039 y la política de degradación es la de LAB-36. **PASS**
- **Technology & Architecture Constraints**: `ml-service` ya consta (1.1.0); sin enmienda. **PASS**

*Post-Design Re-check*: la fase 1 no añade persistencia, ni acoplamiento de esquema fuera del contrato publicado, ni llamadas
bloqueantes; la única excepción de alcance (variante LLM) queda confinada a la vista previa. **PASS**

## Project Structure

### Documentation (this feature)

```text
specs/LAB-121-intent-classifier-routing/
├── spec.md
├── plan.md                              # Este archivo
├── research.md                          # Decisiones R1..R12
├── data-model.md                        # Entidades, propiedades y reglas de traducción
├── quickstart.md                        # Guía de validación local
├── contracts/
│   ├── ml-service-client.md             # Lo que el chat consume de ml-service, traducción y validación
│   ├── preview-and-compare.md           # Extensión de la vista previa y comando intent-compare
│   └── configuration-observability.md   # Propiedades, métricas, traza
├── checklists/requirements.md
├── tasks.md                             # Fase 2 (/speckit-tasks)
├── requests.http                        # Tras implementar (endpoint de vista previa ampliado)
└── validation.md                        # Evidencia medida y decisión de activación
```

### Source Code (repositorios afectados)

```text
shoplab-chat-service/
├── src/main/java/com/shoplab/chat/
│   ├── application/port/out/{IntentClassifierPort*,ChatMetricsPort*,TurnTrace*}.java
│   ├── application/usecase/{StreamChatUseCase*,IntentFilterMapper*,IntentPreviewRouter}.java
│   ├── domain/model/{IntentClassification*,IntentClassificationRequest*}.java
│   ├── domain/model/constants/IntentRoutingConstants*.java
│   ├── domain/model/enums/{IntentFallbackReason*,ClassifierProvider,ModelIntentClass}.java
│   ├── config/{IntentRoutingProperties*,IntentClassifierConfig,ChatConfig*}.java
│   ├── infrastructure/out/intent/
│   │   ├── IntentHintExtractor.java             # extraído de RuleBasedIntentClassifier
│   │   ├── RuleBasedIntentClassifier.java*      # usa el extractor
│   │   ├── HttpIntentClassifierClient.java      # NUEVO: ml-service
│   │   ├── MlIntentResponseValidator.java       # NUEVO: respuesta válida o error tipado
│   │   └── LlmIntentClassifier.java             # NUEVO: solo vista previa (medición)
│   ├── infrastructure/out/{metrics/MicrometerChatMetrics*,tracing/LangfuseChatTrace*}.java
│   └── infrastructure/in/rest/{RetrievalPreviewController*,dto/RetrievalPreview*}.java
├── src/main/resources/application.yml*          # shoplab.chat.intent-routing.classifier / model-*
└── src/test/java/...                            # una clase de prueba por clase nueva o cambiada

shoplab-eval/
├── src/shoplab_eval/{intent_compare,intent_report}.py   # NUEVOS
├── src/shoplab_eval/{retrieval_compare,__main__,constants}.py*
└── tests/{test_intent_compare,test_intent_report,test_intent_cli}.py

shoplab-helpdesk/
├── infra/{docker-compose.yml*,.env.example*}    # variables del chat hacia ml-service
├── Makefile*                                    # objetivo intent-compare
├── docs/{mapa-servicios,README}.md*, README.md*
└── specs/LAB-121-intent-classifier-routing/
```

`*` = archivo existente que se modifica. `shoplab-contracts` y `shoplab-ml-service` no cambian (el adaptador consume el contrato
`ml/v1` ya publicado y la vista previa no forma parte de ningún contrato publicado).

**Structure Decision**: la decisión de enrutar vive en el chat, que es dueño del turno; el adaptador solo traduce. La medición
vive en `shoplab-eval` sobre la vista previa existente, como `rerank-compare`, de modo que `retrieval-service` y `ml-service`
no se tocan (FR-027).

## Complexity Tracking

| Elemento | Por qué | Alternativa más simple descartada porque |
|---|---|---|
| Método de lote `classifyAll` en el puerto y campo `previousIntent` en `IntentClassification` | FR-007 exige una sola llamada por turno y hoy el chat clasifica dos veces (mensaje y pregunta anterior) | Dos llamadas por turno duplican la latencia y la carga de `ml-service`; un caché no evita la primera |
| Variante `LlmIntentClassifier` solo en la vista previa | La comparativa exige la variante LLM y hoy no existe | Mockearla no mediría latencia ni coste reales; ponerla en producción contradice FR-025 |
| `IntentHintExtractor` extraído de las reglas | El modelo no produce filtros y FR-004 exige conservar los de LAB-36 | Duplicar el extractor divergiría con el tiempo; pedir pistas al modelo cambia `ml-service` (fuera de alcance) |
