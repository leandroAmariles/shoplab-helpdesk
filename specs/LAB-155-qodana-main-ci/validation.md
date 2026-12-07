# Validación: LAB-155

## En local (2026-12-07, Windows)

| Comprobación | chat-service | retrieval-service |
|---|---|---|
| `clean verify` antes del cambio | 1107 pruebas, 1 fallo de entorno (ver abajo) | 508 pruebas en verde |
| `clean verify` después | 1108 pruebas en verde | 508 pruebas en verde |
| Cobertura de instrucciones (como la mide el CI) | 95,5 % | 94,9 % |
| `checkstyle:check` | 0 violaciones | 0 violaciones |
| Qodana antes del cambio | 2 HIGH, los mismos del CI | no reproduce el hallazgo del CI |
| Qodana después | 0 problemas | sin conclusión |

- **Fallo de entorno en chat**: `ChatStreamContractTests` falla en Windows con `core.autocrlf=true` porque
  `golden-stream.txt` se descarga con CRLF. Con LF pasa. No cambia nada versionado y en el CI no ocurre.
- **Vista previa de recuperación**: dos pruebas fijaron la respuesta HTTP antes del cambio (`fallbackReason` nulo y
  `TIMEOUT`) y siguen pasando después.
- **Qodana de retrieval**: con el contenedor sin acceso a `shoplab-contracts` informa 3 `JavadocReference`; con el
  repositorio Maven local montado informa 22 HIGH, entre ellos `record` tratados como clases (nivel de Java mal
  detectado). En ninguno de los dos casos aparece el hallazgo real, ni antes ni después. No es evidencia a favor ni en
  contra del arreglo.

## Pendiente

- El check de un PR usa `pr-mode: true`, así que su verde **no demuestra** la corrección. La prueba de SC-001 y SC-002
  es la ejecución de `main` tras fusionar (T013).
- PR abiertos el 2026-12-07: `shoplab-chat-service#16` y `shoplab-retrieval-service#24`.
- Fusión, ruleset y `shoplab-ci` (cambio preparado en local): sin hacer.
