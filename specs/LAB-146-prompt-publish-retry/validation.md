# Validación: LAB-146

Estado: implementado y verificado con pruebas; falta repetir el escenario de `quickstart.md` en dev con la versión
publicada.

## Causa y arreglo

Ver [research.md](./research.md). Cada pasada del refresco (la del arranque y las periódicas) lee los prompts, publica
los que Langfuse dio por inexistentes (`MISSING`, nunca `FAILED`) y carga los creados. Solo corre una pasada a la vez, y
el aviso del publicador (ahora «se reintenta en el siguiente refresco») sale una vez cada 5 minutos por prompt.

## Pruebas (`shoplab-chat-service`)

`mvn verify`: 1146 pruebas, 0 fallos; cobertura, Checkstyle y PMD en verde. 10 pruebas nuevas, escritas antes del cambio:

| Prueba | Criterio |
|---|---|
| Langfuse caído al arrancar y disponible después: se publica en el siguiente refresco y se carga sin reiniciar | FR-001, FR-005, SC-001 |
| Langfuse que sigue caído: 0 creaciones | FR-003 |
| Creación rechazada (500): el servicio sigue y solo se reintenta el pendiente | FR-004 |
| Dos pasadas solapadas crean una sola versión | caso límite de réplicas/solapes |
| Todos los prompts existen: 0 creaciones en varias pasadas | FR-002, SC-002 |
| Prompt que existe sin etiqueta de producción: no se publica encima | US2 escenario 2 |
| `publish-missing` desactivado: 0 creaciones al arrancar y después | US2 escenario 3 |
| El aviso ya no habla de «próximo arranque» | FR-006 |
| Un fallo repetido avisa una vez por intervalo y prompt | caso límite de registro |

Las 3 de «nunca se pisa» y la de «desactivado» ya pasaban antes del cambio: son de caracterización.

## Pendiente en dev (tras desplegar)

Seguir [quickstart.md](./quickstart.md): parar `langfuse-web`, reiniciar chat-service, volver a levantar Langfuse y
comprobar, sin reiniciar chat-service, que los prompts faltantes aparecen publicados en ≤ 2 intervalos y que ningún
prompt existente recibe una versión nueva.

## Riesgo aceptado

Con varias réplicas, entre la comprobación de `latest` y la creación hay una ventana de milisegundos. Perder esa
carrera crea una versión duplicada con el mismo texto: no cambia las respuestas ni pisa ediciones. Langfuse no ofrece
creación condicional.
