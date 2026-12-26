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

## Binario suelto

```sh
python3 tools/gen_scmax.py          # regenerar external/scmax.cpp
cd external && make build/scmax~    # -> external/build/scmax~
```

## Bundle + install

```sh
./external/build.sh                 # -> ~/Documents/Max 9/Packages/scmax/
SCMAX_PKGDIR=/tmp/scmax ./external/build.sh   # otro destino
```

`build.sh`: libsndfile desde SC.app → `make build/scmax~` → arma el `.mxo`
→ `scripts/stage_bundle.sh` (payload: class library, `.scx`, sounds,
`SCMaxCompat`, `licenses`, libsndfile) → firma ad-hoc + verificación →
copia el package a `Packages/scmax/` (externals + help + licenses +
package-info.json). `phase1/compat/SCMaxCompat` y `licenses/` viven en
este repo (verbatim desde `../sc`); el build solo *lee* de `../sc` el
vendor SC compilado.

## Gates

```sh
make -C external test               # gate headless (sin Max)
external/check_bundle.sh ~/Documents/Max\ 9/Packages/scmax/externals/scmax~.mxo arm64 11.0 --self-contained
python3 external/check_flat_symbols.py ~/Documents/Max\ 9/Packages/scmax/externals/scmax~.mxo/Contents/MacOS/scmax~
```

- `make test`: `engine_test` (48 kHz y 44.1 kHz), `multi_test`,
  `threadbus_logic_test`, `selfcontained_test` y los 16 tests de editor
  (`editor_test`) — portados verbatim desde `../sc @ e67ee56`.
- `check_bundle.sh`: una sola slice (arm64), minos, firma ad-hoc que
  verifica, sin dependencias fuera de macOS/Max/bundle, payload completo.
- `check_flat_symbols.py`: símbolos planos que Max debe exportar.

## Troubleshooting

| Síntoma | Causa probable |
|---|---|
| `missing ../../sc/vendor/supercollider/build` | El vendor de `../sc` no está compilado |
| `no Max SDK at …` | Falta el paquete max-sdk o `MAX_SDK` mal puesto |
| `missing Frameworks/libsndfile.dylib` | Correr `make Frameworks/libsndfile.dylib` en `external/` |
| `redefinition of 'ps_free'` en `jpatcher_syms.c` | Se compiló en C++; debe ser C (ya está en el Makefile) |
| El help no refleja un cambio en `../sc` | Regenerar con `python3 tools/make_help.py` y rebuild |
