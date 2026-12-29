# Prueba de carga del chat — 20261229-174924-smoke

- Perfil `smoke` contra `cluster` (http://shoplab.localtest.me:8080)
- Hardware: AMD Ryzen 9 9900X 12-Core Processor; 31.1 GB; GPU: NVIDIA GeForce RTX 5070, 12227 MiB; Docker 24 CPU / 15.2 GB
- Modelos: chat `llama3.2:1b, llama3.2:3b`, embeddings `bge-m3`
- chat-service `ghcr.io/leandroamariles/chat-service:v0.6.0`, persistencia `unknown`, k6 `grafana/k6:1.1.0`

## SLOs

| SLO | Objetivo | Medido | Resultado |
| --- | --- | --- | --- |
| `ttft_p95` | <= 4000 ms | 922 | cumple |
| `turn_latency_p95` | <= 20000 ms | 2564 | cumple |
| `error_rate` | <= 0.02 | 0.00000 | cumple |
| `cost_per_conversation` | <= 0.005 USD | 0.00064 | cumple |

## Métricas

- Turnos: 5 completados de 5 (26.87 por minuto); conversaciones: 0
- TTFT p50/p95/p99 (ms): 565 / 922 / 993
- Turno p50/p95/p99 (ms): 913 / 2564 / 2789
- Errores a mitad del stream: 0; presupuesto agotado: 0; preguntas sin fuentes: 0

## Coste de referencia

- Válido: sí
- Total de la ventana: 0.001065 USD; por turno: 0.000213; por conversación: 0.000639
- El delta de Prometheus incluye cualquier otro tráfico `chat-*` simultáneo. Precios de referencia, no dinero real.
