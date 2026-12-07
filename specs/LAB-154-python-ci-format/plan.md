# Plan: CI en verde en shoplab-ingest y shoplab-eval (LAB-154)

## Causa (FR-001)

El CI del monorepo solo ejecutaba `ruff check`, nunca `ruff format --check`. El workflow reutilizable de Python, usado
desde la separación (LAB-109), ejecuta los dos. Es deuda heredada: antes de separar, los mismos 11 archivos de `ingest`
ya fallaban el formato (en `eval`, 18 entonces y 2 hoy). No es el ancho de línea, que sigue en 121.

## Enfoque

1. `ruff format` con la versión fijada en `uv.lock`, sin tocar la configuración ni excluir archivos.
2. Comprobar que el árbol sintáctico de cada archivo no cambia (FR-003).
3. Ejecutar los pasos del CI que no corrían desde la separación y arreglar lo que falle, en un commit aparte.

## Fallo oculto en `ingest`

`tests/test_corpus.py` buscaba `data/kb` en la raíz del antiguo monorepo. El corpus vive en `shoplab-helpdesk`. Se
apunta al repositorio hermano y la prueba se salta si no está, como ya hace `eval` con `needs_helpdesk_data`.

**Consecuencia**: en el CI de `ingest` las pruebas contra el corpus real (LAB-20, SC-001 a SC-004) no se ejecutan; sí en
local con `shoplab-helpdesk` al lado. Ejecutarlas en el CI exige descargar ese corpus allí y queda fuera de este bug.
