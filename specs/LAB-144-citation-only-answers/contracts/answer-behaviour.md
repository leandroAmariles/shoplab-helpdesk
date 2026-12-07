# Contrato: contenido de una respuesta de producto

`POST /api/chat` no cambia de forma: mismos eventos `sources`, `token`, `done`, `error`.

Con contexto formado solo por productos del catálogo, el texto de los eventos `token`:

1. contiene frases, no solo marcas de cita ni signos;
2. no menciona "contexto" ni "fragmento";
3. cita al menos una fuente (`[n]`);
4. da un precio de referencia presente en las fuentes entregadas, si alguna lo tiene;
5. dice si está disponible o agotado.
