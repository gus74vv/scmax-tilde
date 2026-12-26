# Build — scmax~

## Prerequisitos (mismos que `../sc`)

- macOS Apple Silicon, Xcode Command Line Tools.
- Max 9 con el paquete **max-sdk** instalado:
  `~/Documents/Max 9/Packages/max-sdk/source/max-sdk-base`.
- SuperCollider 3.14.1 en `/Applications/SuperCollider.app` (**solo build-time**:
  de ahí sale el payload que viaja dentro del `.mxo`).
- `../sc/vendor/supercollider/build` ya compilado (se *lee* desde
  `external/sc.mk` vía `SC_ROOT ?= ../../sc/vendor/supercollider`). El
  runtime no lo necesita: el bundle es self-contained.

## Binario suelto (compila hoy)

```sh
python3 tools/gen_scmax.py          # regenerar external/scmax.cpp
cd external && make build/scmax~    # -> external/build/scmax~
```

## Bundle + install

```sh
./external/build.sh                 # -> ~/Documents/Max 9/Library/scmax~.mxo
SCMAX_OUTDIR=/tmp/scmax ./external/build.sh   # otro destino
```

`build.sh`: libsndfile desde SC.app → `make build/scmax~` → arma el `.mxo`
→ `scripts/stage_bundle.sh` (payload: class library, `.scx`, sounds,
`SCMaxCompat`, `licenses`, libsndfile) → firma ad-hoc + verificación.

**Bloqueante conocido**: `stage_bundle.sh` copia `phase1/compat/SCMaxCompat`
y `licenses/` desde la raíz del repo (`ROOT = parent de external/`). Este
repo aún no tiene esas dos carpetas. Solución pendiente (paso 1 del
HANDOFF): copiarlas desde `../sc` (build-time) o parchear el script para
aceptar un `SCMAX_ROOT`.

## Gates

```sh
external/check_bundle.sh ~/Documents/Max\ 9/Library/scmax~.mxo arm64 11.0 --self-contained
python3 external/check_flat_symbols.py ~/Documents/Max\ 9/Library/scmax~.mxo/Contents/MacOS/scmax~
```

- `check_bundle.sh`: una sola slice (arm64), minos, firma ad-hoc que
  verifica, sin dependencias fuera de macOS/Max/bundle, payload completo.
- `check_flat_symbols.py`: símbolos planos que Max debe exportar.

Los tests headless del editor (`../sc/external/sc_code` — 1373 checks)
aún **no** están migrados a este repo: pendiente cuando se toque el core
`sc_*`.

## Troubleshooting

| Síntoma | Causa probable |
|---|---|
| `missing ../../sc/vendor/supercollider/build` | El vendor de `../sc` no está compilado |
| `no Max SDK at …` | Falta el paquete max-sdk o `MAX_SDK` mal puesto |
| `missing Frameworks/libsndfile.dylib` | Correr `make Frameworks/libsndfile.dylib` en `external/` |
| `stage_bundle.sh`: no existe `phase1/…` / `licenses` | Bloqueante conocido (arriba) |
| `redefinition of 'ps_free'` en `jpatcher_syms.c` | Se compiló en C++; debe ser C (ya está en el Makefile) |
