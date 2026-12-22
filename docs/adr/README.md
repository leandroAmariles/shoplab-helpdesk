# Registro de decisiones de arquitectura (ADR)

Aquí se registran las decisiones de arquitectura significativas del proyecto (base de datos,
mensajería, extracción de módulos, estrategia de recuperación, plataforma). Cada decisión es un
archivo Markdown que explica su contexto, lo que se decidió y sus consecuencias.

## Índice

| Nº | Título | Estado |
| --- | --- | --- |
| 0001 | [Monolito modular primero](0001-monolito-modular-primero.md) | aceptado (parcialmente sustituido por 0031) |
| 0002 | [PostgreSQL con pgvector como única base de datos inicial](0002-postgres-pgvector.md) | aceptado |
| 0003 | [Ollama como servidor local de modelos](0003-ollama-modelos-locales.md) | aceptado |
| 0004 | [Spring Boot 4 con Spring AI 2.0 y Spring Modulith para el backend](0004-spring-boot-4-spring-ai-2.md) | aceptado |
| 0005 | [Terraform sobre Floci para practicar un EKS local](0005-terraform-floci-eks-local.md) | aceptado |
| 0006 | [GitOps pull con repositorio de infraestructura separado](0006-gitops-pull-repo-infra-separado.md) | aceptado (parcialmente sustituido por 0008) |
| 0007 | [Despliegue continuo a dev con una GitHub App con bypass](0007-despliegue-continuo-dev-app-con-bypass.md) | aceptado (parcialmente sustituido por 0008 y 0012) |
| 0008 | [Un solo ambiente dev en shoplab-infra](0008-un-solo-ambiente-dev.md) | aceptado |
| 0009 | [Observabilidad base con una sola fuente de dashboards entre dos repositorios](0009-observabilidad-base-fuente-unica-de-dashboards.md) | aceptado |
| 0010 | [Módulo abierto `shared` para errores y correlación comunes](0010-modulo-shared-errores.md) | aceptado |
| 0011 | [Web reactiva con persistencia JDBC](0011-web-reactiva-persistencia-jdbc.md) | aceptado (parcialmente sustituido por 0041) |
| 0012 | [Dev despliega solo versiones de release](0012-dev-despliega-solo-versiones-de-release.md) | aceptado |
| 0013 | [Angular Material como biblioteca de componentes del frontend](0013-biblioteca-ui-angular-material.md) | aceptado |
| 0014 | [Streaming por fetch y Markdown saneado en el chat](0014-markdown-seguro-en-el-chat.md) | aceptado |
| 0015 | [Límites de contexto y estrategia de repositorios](0015-limites-de-contexto-y-repositorios.md) | aceptado (parcialmente sustituido por 0031) |
| 0016 | [Troceado por encabezados en `ingest` y contrato síncrono con `retrieval`](0016-troceado-por-encabezados-e-ingesta-sincrona.md) | aceptado |
| 0017 | [Embeddings calculados solo en `retrieval`](0017-embeddings-solo-en-retrieval.md) | aceptado (parcialmente sustituido por 0033) |
| 0018 | [Recuperación del contexto en el caso de uso del chat](0018-recuperacion-de-contexto-en-chat.md) | aceptado |
| 0019 | [Citas a la fuente en el chat](0019-citas-a-la-fuente-en-el-chat.md) | aceptado |
| 0020 | [Memoria de la conversación en una tabla propia del módulo `chat`](0020-memoria-de-conversacion-en-tabla-propia.md) | aceptado |
| 0021 | [Subida y administración de documentos desde la aplicación](0021-subida-y-administracion-de-documentos.md) | aceptado |
| 0022 | [Trazas de LLM con Langfuse autoalojado por OTLP](0022-trazas-de-llm-con-langfuse-por-otlp.md) | aceptado |
| 0023 | [Gateway de modelos con LiteLLM](0023-gateway-de-modelos-litellm.md) | aceptado |
| 0024 | [Métricas de recuperación por HTTP](0024-metricas-de-recuperacion-por-http.md) | aceptado |
| 0025 | [Conversación de cortesía acotada](0025-conversacion-de-cortesia-acotada.md) | aceptado |
| 0027 | [Prompts versionados en Langfuse](0027-prompts-versionados-en-langfuse.md) | aceptado |
| 0028 | [Persistencia de las ejecuciones de evaluación](0028-persistencia-de-ejecuciones-de-evaluacion.md) | aceptado |
| 0029 | [Lectura del historial de evaluación](0029-lectura-del-historial-de-evaluacion.md) | aceptado |
| 0030 | [Feedback de respuestas y promoción a casos golden](0030-feedback-de-respuestas-y-promocion-a-golden.md) | aceptado |
| 0031 | [Extracción temprana de servicios](0031-extraccion-temprana-de-servicios.md) | aceptado |
| 0032 | [Gateway estrangulador delante del monolito](0032-gateway-estrangulador.md) | aceptado |
| 0033 | [Extracción de `retrieval-service`](0033-extraccion-de-retrieval-service.md) | aceptado |
| 0034 | [Extracción de `chat-service`](0034-extraccion-de-chat-service.md) | aceptado |
| 0035 | [Extracción de `eval-service`](0035-extraccion-de-eval-service.md) | aceptado |
| 0036 | [MLflow para experimentos y registro de modelos](0036-mlflow-experimentos-y-registro-de-modelos.md) | aceptado |
| 0038 | [Búsqueda híbrida con texto completo de PostgreSQL y fusión RRF](0038-busqueda-hibrida-tsvector-rrf.md) | aceptado |
| 0039 | [Servicio de inferencia del clasificador de intención](0039-servicio-de-inferencia-de-intencion.md) | aceptado |
| 0040 | [Servicio de reranking con cross-encoder](0040-servicio-de-reranking-cross-encoder.md) | aceptado |
| 0041 | [Persistencia reactiva con R2DBC](0041-persistencia-reactiva-con-r2dbc.md) | aceptado |
| 0042 | [Métricas de LiteLLM sin autenticación](0042-metricas-de-litellm-sin-autenticacion.md) | aceptado |


La tabla se actualiza a mano en la misma PR que añade o cambia un ADR. La plantilla
([`0000-plantilla.md`](0000-plantilla.md)) no es una decisión y no figura en el índice.

## Estados

- `propuesto`: en discusión, aún no vigente.
- `aceptado`: vigente.
- `sustituido por ADR-XXXX`: reemplazado por otro ADR; se conserva como historial.

Un ADR con estado `aceptado` debe tener las tres secciones (Contexto, Decisión, Consecuencias) con
contenido.

## Numeración

- Cuatro dígitos, secuencial, y nunca se reutiliza un número.
- El `0000` está reservado a la plantilla; los ADR reales empiezan en `0001`.
- Nombre de archivo: `NNNN-titulo-corto.md`, en minúsculas y con guiones, de modo que el orden
  alfabético coincida con el numérico.
- Si dos ramas crean el mismo número, se confirma al integrar: quien integra después renumera su
  ADR (archivo, título y referencias).

## Cómo añadir un ADR

1. Copiar [`0000-plantilla.md`](0000-plantilla.md) como `NNNN-titulo-corto.md` con el siguiente
   número libre.
2. Rellenar título, estado, fecha (`AAAA-MM-DD`) y las secciones Contexto, Decisión y
   Consecuencias; borrar el comentario de instrucciones.
3. Añadir la fila al índice de este archivo.
4. Escribirlo en español, igual que el resto de la documentación.

## Cómo cambiar una decisión

Un ADR aceptado no se edita ni se borra (salvo erratas). Para cambiarlo:

1. Crear un ADR nuevo con la línea `- Sustituye a: ADR-YYYY`.
2. En el ADR original, cambiar solo la línea de estado a `sustituido por ADR-XXXX`.
3. Actualizar el estado en el índice.
