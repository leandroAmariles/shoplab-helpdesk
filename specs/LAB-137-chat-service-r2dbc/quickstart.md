# Quickstart: validar LAB-137

## Pruebas (`shoplab-chat-service`, con Docker)

```bash
./mvnw -B -ntp verify
```

Esperado: batería de puertos en los dos modos, prueba cruzada, cancelación (D-3), concurrencia (D-5), golden y contratos
sin cambios, BlockHound y ArchUnit en verde, cobertura >= 80 %.

```bash
git diff origin/main --stat -- src/test/resources/contracts src/test/resources/chat/golden-stream.txt \
  src/test/java/com/shoplab/chat/infrastructure/in/rest/ChatContractBase.java
```

Esperado: vacío.

## `dev` (`shoplab-infra`)

```bash
kubectl kustomize apps/chat-service/overlays/dev | grep SHOPLAB_PERSISTENCE_MODE
```

Esperado: `jdbc`, y ningún otro cambio respecto a `main`.

## Local (`shoplab-helpdesk`)

```bash
make up
```

Esperado: funciona, sin pasadas adicionales. Con el compose de LAB-110 y la imagen de la release, el log de
`chat-service` dice que el modo es `r2dbc`; dos preguntas con el mismo `conversationId` se entienden, `done` trae
`turnId` y `PUT /api/chat/feedback/{turnId}` responde 200.

## Volver atrás

`SHOPLAB_PERSISTENCE_MODE=jdbc` y reiniciar. No hay migraciones.
