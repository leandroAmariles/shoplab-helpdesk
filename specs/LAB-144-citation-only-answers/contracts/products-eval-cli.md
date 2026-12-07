# Contrato: `shoplab_eval products`

```
python -m shoplab_eval products [--base-url URL] [--host-header H] [--cases RUTA] [--repeat N] [--turn-timeout S]
```

- `--cases`: por defecto `product-answers.jsonl` del repositorio. `--repeat`: 1 a 50, por defecto 10.
- Pregunta cada caso `N` veces sin `conversationId`; no usa juez ni guarda nada.

| Defecto | Cuándo |
|---|---|
| `no_sources` | el turno no entregó fuentes |
| `no_content` | la respuesta tiene menos de 4 palabras fuera de las citas |
| `internal_mechanics` | menciona "contexto" o "fragmento" |
| `no_citation` | ninguna marca `[n]` |
| `no_price` | alguna fuente tiene precio y la respuesta no da ninguno de ellos |
| `no_availability` | no dice disponible, en stock, unidades ni agotado |

Salida: una línea por defecto encontrado (caso, intento, defectos, respuesta recortada) y un resumen con el total por
defecto. Código `0` sin defectos; `1` con algún defecto o medición no válida; `2` uso incorrecto.
