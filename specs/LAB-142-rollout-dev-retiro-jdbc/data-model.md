# Data Model: LAB-142

No cambia ningún esquema de base de datos. Las entidades son de operación.

## Modo de persistencia (por servicio)

`jdbc` → `r2dbc` (activación) → `jdbc` (vuelta atrás, una prueba o un fallo) → `r2dbc` → *sin propiedad* (Fase B).

## Estado de un servicio

| Estado | Entra cuando | Sale cuando |
| --- | --- | --- |
| `LINEA_BASE` | captura en `jdbc` archivada | se fusiona su activación |
| `OBSERVANDO` | arranca en `r2dbc` (en `eval`, tras la reactivación) | cumple la ventana, o hay un hallazgo |
| `REVERTIDO` | hallazgo y commit a `jdbc` | corrección publicada y nueva activación (ventana a cero) |
| `SUPERADO` | ventana, operaciones y criterios cumplidos | se aprueba G-B |
| `RETIRADO` | versión sin JDBC desplegada y comprobada | final |

## Sesión de observación

| Campo | Regla |
| --- | --- |
| `numero` | consecutivo por fase |
| `inicio`, `fin` | UTC; entre dos sesiones hay un `make down` y `make up` |
| `horas_cubiertas` | solo tramos con captura archivada (una al menos cada 6 h) |
| `version` | imagen desplegada de cada servicio |
| `operaciones` | las ejercitadas, de la lista del contrato |
| `hallazgos` | vacío, o descripción y acción tomada |

## Veredicto

`servicio`, `horas_acumuladas` (≥ `OBS_WINDOW_HOURS`), `sesiones` (≥ 2), `operaciones_pendientes` (vacío),
`errores_nuevos` (0), `alertas_nuevas` (0), `resultado` (`SUPERADO` | `NO_SUPERADO`).

## Puerta G-B

`veredictos` (4 × `SUPERADO`), `informe_LAB-141` (enlace, peor escenario ≤ +10 %), `aprobacion` (quién, fecha,
`OBS_WINDOW_HOURS` confirmado, aceptación de la pérdida de la vuelta atrás). Se registra en `evidence/gate-b.md`.
