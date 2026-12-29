# Prueba de carga del chat — 20261229-180005-ramp

- Perfil `ramp` contra `cluster` (http://shoplab.localtest.me:8080)
- Hardware: AMD Ryzen 9 9900X 12-Core Processor; 31.1 GB; GPU: NVIDIA GeForce RTX 5070, 12227 MiB; Docker 24 CPU / 15.2 GB
- Modelos: chat `llama3.2:3b`, embeddings `bge-m3`
- chat-service `ghcr.io/leandroamariles/chat-service:v0.6.0`, persistencia `unknown`, k6 `grafana/k6:1.1.0`

## SLOs

| SLO | Objetivo | Medido | Resultado |
| --- | --- | --- | --- |
| `ttft_p95` | <= 4000 ms | 1588 | cumple |
| `turn_latency_p95` | <= 20000 ms | 2256 | cumple |
| `error_rate` | <= 0.02 | 0.00000 | cumple |
| `cost_per_conversation` | <= 0.005 USD | 0.00055 | cumple |

## Métricas

- Turnos: 505 completados de 505 (62.83 por minuto); conversaciones: 0
- TTFT p50/p95/p99 (ms): 354 / 1588 / 2062
- Turno p50/p95/p99 (ms): 989 / 2256 / 2652
- Errores a mitad del stream: 0; presupuesto agotado: 0; preguntas sin fuentes: 0

## Rampa por escalón

| VUs | Turnos | Errores | TTFT p50/p95 (ms) | Turno p50/p95 (ms) |
| --- | --- | --- | --- | --- |
| 1 | 46/46 | 0.000 | 182 / 461 | 519 / 1603 |
| 2 | 86/86 | 0.000 | 190 / 558 | 712 / 1526 |
| 4 | 166/166 | 0.000 | 304 / 1072 | 868 / 1636 |
| 6 | 207/207 | 0.000 | 822 / 1929 | 1431 / 2456 |

## Coste de referencia

- Válido: sí
- Total de la ventana: 0.092221 USD; por turno: 0.000183; por conversación: 0.000548
- El delta de Prometheus incluye cualquier otro tráfico `chat-*` simultáneo. Precios de referencia, no dinero real.
