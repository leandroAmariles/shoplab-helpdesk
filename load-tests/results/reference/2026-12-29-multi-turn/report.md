# Prueba de carga del chat — 20261229-181028-multi-turn

- Perfil `multi-turn` contra `cluster` (http://shoplab.localtest.me:8080)
- Hardware: AMD Ryzen 9 9900X 12-Core Processor; 31.1 GB; GPU: NVIDIA GeForce RTX 5070, 12227 MiB; Docker 24 CPU / 15.2 GB
- Modelos: chat `llama3.2:3b`, embeddings `bge-m3`
- chat-service `ghcr.io/leandroamariles/chat-service:v0.6.0`, persistencia `jdbc`, k6 `grafana/k6:1.1.0`

## SLOs

| SLO | Objetivo | Medido | Resultado |
| --- | --- | --- | --- |
| `ttft_p95` | <= 4000 ms | 812 | cumple |
| `turn_latency_p95` | <= 20000 ms | 1670 | cumple |
| `error_rate` | <= 0.02 | 0.00000 | cumple |
| `cost_per_conversation` | <= 0.005 USD | 0.00057 | cumple |

## Métricas

- Turnos: 198 completados de 198 (39.14 por minuto); conversaciones: 66
- TTFT p50/p95/p99 (ms): 257 / 812 / 1617
- Turno p50/p95/p99 (ms): 612 / 1670 / 2201
- Errores a mitad del stream: 0; presupuesto agotado: 0; preguntas sin fuentes: 0

## Coste de referencia

- Válido: sí
- Total de la ventana: 0.037802 USD; por turno: 0.000191; por conversación: 0.000573
- El delta de Prometheus incluye cualquier otro tráfico `chat-*` simultáneo. Precios de referencia, no dinero real.
