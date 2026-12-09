# Quickstart: validar LAB-146

## Pruebas automáticas (`shoplab-chat-service`)

```bash
mvn test -Dtest='PromptRefresherTests,PromptPublisherTests' -Dskip.srcclr=true --no-transfer-progress
```

Incluyen el caso de FR-005: Langfuse caído al arrancar y disponible después.

## En dev

Requisitos: clúster de dev arriba (`make up`) y `SHOPLAB_CHAT_PROMPTS_PUBLISH_MISSING=true` (ya activo en dev).

1. Parar Langfuse: `kubectl -n shoplab-dev scale deploy/langfuse-web --replicas=0` (con `--kubeconfig` del entorno dev).
2. Reiniciar chat-service: arranca con los textos por defecto y un aviso de que no pudo cargar los prompts.
3. Borrar en Langfuse (o usar un prompt que no exista, p. ej. uno de los `*-products`) y volver a levantar Langfuse:
   `kubectl -n shoplab-dev scale deploy/langfuse-web --replicas=1`.
4. Esperar como máximo dos intervalos (2 × 60 s) **sin reiniciar chat-service** y consultar la configuración del
   asistente: cada prompt muestra versión y un origen distinto de `DEFAULT`.
5. En Langfuse, ningún prompt que ya existía tiene una versión nueva (SC-002).

## Resultado esperado

| Criterio | Objetivo |
|---|---|
| Prompts faltantes publicados tras volver Langfuse | 100 % en ≤ 2 intervalos, sin reinicio |
| Versiones nuevas sobre prompts que ya existían | 0 |
| Avisos de fallo de publicación | ≤ 1 cada 5 minutos por prompt |
