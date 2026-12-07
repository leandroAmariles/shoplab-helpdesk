# Data Model: LAB-120

Nada se persiste. Todos los objetos viven en memoria.

## CustomerMessage

| Campo | Tipo | Reglas |
|---|---|---|
| `text` | cadena | obligatorio; no vacío ni solo espacios; 1–4000 caracteres |
| `language` | `es` \| `pt` | opcional; no altera la predicción |

Una petición lleva de 1 a 32 mensajes.

## IntentPrediction

| Campo | Tipo | Reglas |
|---|---|---|
| `intent` | `politica` \| `producto` \| `pedido` \| `escalado` \| `charla` | la clase de mayor probabilidad |
| `probabilities` | mapa clase → número | las cinco clases, cada una en `[0,1]`, suma 1 ± 1e-6 |

## LoadedModel

Objeto inmutable; solo hay uno activo.

| Campo | Descripción |
|---|---|
| `version` | número de la versión en el registro, como cadena |
| `loaded_at` | momento de la carga (UTC) |
| `mask` | `intent_dataset.masking.mask_text` de esa versión |
| `predict` | predictor `pyfunc` de esa versión |

## ModelState

```text
              carga correcta
 SIN_MODELO ───────────────────▶ LISTO ──┐ recarga correcta (sustituye)
   │    ▲                          ▲     │ recarga fallida (conserva)
   └────┘ fallo: reintento         └─────┘
```

- `SIN_MODELO`: vivo, no listo. `reason` ∈ `LOADING`, `REGISTRY_UNAVAILABLE`, `NO_CHAMPION`, `INCOMPATIBLE_MODEL`.
- `LISTO`: nunca vuelve a `SIN_MODELO` mientras viva el proceso.

## Verificación de una versión antes de activarla

1. La firma declara la entrada `text` y las salidas `intent` y `proba_<clase>` de las cinco clases.
2. `intent_dataset.masking.mask_text` se puede importar.
3. Clasificar el ejemplo de entrada devuelve una clase válida y probabilidades que suman 1.

## TypedError

`code` (`SLHD_ML_NNNNN`), `message` (inglés) y `detail` opcional (posiciones y campos, nunca el texto). Catálogo en
[contracts/http-api.md](./contracts/http-api.md).
