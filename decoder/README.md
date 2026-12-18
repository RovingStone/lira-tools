# Decoder

Instruction decoder code generation from the LIRA IR.

## Getting the LIRA IR

The decoder consumes the LIRA IR, which is generated at build time from the
architecture description.

For example, from [Protea](utils/protea2lira/main.py) (RISC-V):
```bash
cmake -B build -DARCH_TARGET=RISC_V -DARCH_SOURCE=Protea
cmake --build build --target gen-ir
```

The LIRA IR is written to `build/lira_ir/RISC_V.yaml`.

## Run tool standalone

```bash
python3 decoder/main.py --ir-path <path/to/LIRA.yaml> --arch-target <target-name> --out-dir <path/to/output-dir>
```

## Generate sources

```bash
cmake --preset Default-Release
cmake --build build/Default-Release --target gen-decoder
```

## Build

```bash
cmake --preset Default-Release
cmake --build build/Default-Release --target decoder
```

### AArch64

The ASL converter supports scalar add/subtract, shifted logical instructions
and SVE vector add. To build the decoder directly from the Arm MRA input:

```bash
cmake -S . -B build/a64 -DARCH_TARGET=AArch64 -DARCH_SOURCE=ASL
cmake --build build/a64 --target decoder
```

To decode from a prebuilt or optimized LIRA architecture, configure a separate
build with `-DLIRA_IR_FILE=/absolute/path/to/optimized.yaml` in place of
`-DARCH_SOURCE=ASL`. Either build accepts `-DCPM_LIRA_SOURCE=/path/to/lira-api`.

The one-argument decoder uses the baseline AArch64 feature set. Enable SVE for
an individual decode with `prot::decoder::decode(word, {.sve = true})`.
