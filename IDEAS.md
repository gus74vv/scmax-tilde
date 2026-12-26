# scmax — ideas preliminares: fusionar `sc3~` y `sc_code`

> Estado: **spike en curso** (compila; sin probar en Max). Fecha: 25-dic-2026.
> Estado actual y próximos pasos: [`HANDOFF.md`](HANDOFF.md).
> Repo de origen: `../sc` (gus74vv/sc3-tilde) — `external/sc3_tilde.cpp`,
> `external/sc_code/sc_code.cpp`, `external/Sc3Engine.cpp`.

## La idea

Un solo objeto: un box que es **editor y engine a la vez**, estilo `textedit`
de Max. Colocás el objeto, escribís código SC adentro, y el audio sale de ese
mismo box. Se abandona la regla dura del repo `sc`:

> `sc_code` NEVER touches the engine.

El `eval` deja de pasar por outlet: el editor llama directo a los métodos del
engine. El `World` sigue siendo uno por proceso (singleton `Sc3Engine`) y el
worker sigue siendo el único dueño de la VM sclang.

## Hechos verificados (no re-investigar)

- `sc_code` es un `jbox` **inline** (2882 líneas): no tiene ventana separada ni
  `dblclick`. `sc3~` es un objeto MSP plano (1641 líneas): sin `dblclick`, sin jbox.
- El SDK instalado **no declara forma de crear objetos en un patcher ni de abrir
  patchers nuevos desde C++** (`patcher_addobject` / `patcher_new` no existen;
  `jpatcher_api.h` solo itera). → Un companion `sc_code` creado al doble-click
  está **bloqueado por la plataforma**, no por la regla.
- `jbox` y `dsp64` son capas ortogonales: `jit.gen` / `jit.p` son GUI + audio
  en una misma clase. → La única vía real es el **merge**: una clase que es
  editor y host del engine.
- Los seis contadores del server son accesibles desde el worker sin tocar
  `vendor/`: `mNumUnits` / `mNumGraphs` / `mNumGroups`, `mGraphDefLib->NumItems()`
  (numSynthDefs), `GetAvgCPU()` / `GetPeakCPU()` en el driver.

## Identidad de instancia: el title bar

Al fusionar, el box ya no se distingue de un `sc_code` pelado. La franja de
título (S5c) pasa a ser la superficie de identidad:

```
sc3~ buses 0–1 · ready   12.3|45.6% u:120 s:10 g:8 d:45   sclang
```

- **Izquierda**: `sc3~ buses 0–1` — el rango de buses se conoce en `new`
  (args `start nch`), así que se pinta de inmediato, antes de `open`. Es lo que
  distingue `[sc3~ 0 2]` de `[sc3~ 2 2]`.
- **Centro**: estado del engine (`ready` / `booting` / `off` / `failed`) +
  contadores del server — el mode-line de SCeL, sin `getnamed` ni cables:
  el mismo objeto lee `Sc3EngineStatus` y repinta.
- **Derecha**: `sclang` (lo que ya pinta la franja S5c).

## Server status (mode-line)

Agregar `numUnits` / `numGraphs` / `numGroups` / `numSynthDefs` / `avgCPU` /
`peakCPU` a `Sc3EngineStatus`, poblados desde el worker. Repaint de la franja
cada ~1s desde el hilo main (nunca desde el audio). Con el merge, el debate
cable vs. `getnamed` vs. nombre hardcodeado queda **obsoleto**.

## Qué se conserva / qué desaparece

- **Se conserva**: `Sc3Engine` intacto (worker, `World`, adopción); el código
  de buffer/paint/teclado/completer de `sc_code`; el `dsp64` y los mensajes de
  `sc3~`. Los tests del editor (1367 checks) se mudan con el código.
- **Desaparece**: el outlet `eval`, el objeto `sc_code` standalone (queda
  como referencia hasta que `scmax~` funcione), la regla de desacoplamiento.

## Decisiones tomadas

- **Objeto**: `scmax~` (bundle `scmax~.mxo`). El nombre del proyecto sigue siendo `scmax`.
- **Desarrollo aislado**: el código vive en este repo `scmax/`, standalone.
  `../sc` no se toca: `sc3~` y `sc_code` quedan como referencia y como lo
  que funciona mientras tanto. Si el merge sale, esos objetos dejan de ser
  necesarios.
- **Primer spike**: solo **eval + audio**. Box editable, `⌘⏎` evalúa directo
  y el audio sale de ese mismo box. Sin mode-line fancy todavía; el title bar
  y los contadores del server van en una fase posterior.
- **Resize**: libre en X e Y, con mínimo **320×120** y default **550×320**
  (redondeado de los 545×322 medidos en el editor de referencia de la
  captura 2026-12-26; el default de `sc_code` era 420×140).
- **Multi-instancia**: `World` compartido (singleton `Sc3Engine`); buses por
  instancia (`start nch`) y stats globales.
- **Interfaz**: se conservan los mensajes de `sc3~` (`open`, `panic`, `info`,
  `close`, `@ins`, etc.). Solo el `eval` deja de salir por outlet y llama
  directo a `Sc3Engine`.

## Preguntas abiertas

- **Release**: ¿un solo bundle `scmax~` o mantener `sc_code` standalone para
  quien quiera editor sin engine? ¿El `sc_code` actual queda deprecated?
- **Sync con `../sc`**: el código se copia a este repo como snapshot
  (aislado). ¿Cómo se actualiza cuando `Sc3Engine` / `sc_code` cambien en el
  repo de origen? ¿Re-copia manual registrando el commit de origen, o se
  congela la versión del spike?
- **Nombre**: decidido: `scmax~`. Alternativas descartadas: `sc3editor`,
  `sc3-studio`.
