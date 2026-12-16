# Dreamcast RAM expansion for the Code harness

Run `python3 -B apply.py PATH_FLYCAST` once on a private copy of the
EmuCap Flycast tree before compiling it. The patch requires the native
adapter in `core/emucap.cpp`. It extends the undefined SH-4 Area 5
handlers, leaving the normal 16 MiB region, its mirrors, VRAM and AICA
unchanged.

Set `HELWORKS_DC_RAM=256` in the host environment to allocate 15 extra
16 MiB banks. Omission or `16` leaves the normal memory configuration
alone. Other values fail at hard reset. Expansion requires Dreamcast
mode with a 16 MiB native base. A hard reset resets the selector and
clears the banks. A soft reset retains them. Termination releases the
allocation. Use cold boots with expansion. Save and load requests are
rejected because the existing state format does not include the banks.

## SH-4 data access

Use volatile accesses through the uncached P2 addresses below. The
existing Area 5 mirrors resolve to the same physical expansion.

| Address | Access | Meaning |
| --- | --- | --- |
| `0xb6000000..0xb6ffffff` | 8/16/32 bit | Selected little-endian data bank |
| `0xb7000000` | 32-bit read | Signature `0x48323536` |
| `0xb7000004` | 32-bit read/write | Bank 1 through 15, zero or out of range deselects |
| `0xb7000008` | 32-bit read | Total capacity in MiB, 256 |

With bank zero selected, the window reads zero and ignores writes.
The stock game allocator and EmuCap's `ram` memory type still address
the original 16 MiB. Guest code must select a bank explicitly. The
test covers SH-4 data transfers. DMA, execution from the extra banks
and physical Dreamcast hardware are outside its scope.

## Verification

Use a verified private Sweet Storage lease as `HELWORKS_SWEET_TEMP`,
`TEMP`, `TMP` and `TMPDIR`. Use the WSL path for Linux commands and
the Windows path for the KOS build.

1. In WSL, run `python3 -B test_ram.py PATH_FLYCAST` on the patched tree.
   The test compiles the actual Area 5 templates with a stub logger.
   It fills every extra word before reading all 15 banks in reverse,
   then checks narrow transfers, boundaries, reset, and the guest probe.
2. Once the Dreamcast Code pair and the matching KOS kit exist, run
   `python -B tools/harness/tuning/ram/build.py` from helengine-dc on
   Windows. It adds the probe to a private copy of variant A's generated
   Code scene and relinks it in the pinned Docker worker. It creates
   `builds/helengine-dc/tuning-20261216/ram-guest` once.
3. Run the resulting `helengine_dc.runtime.elf` in the controlled harness.
   Enter Code Iteration. Tick one writes eight markers per bank. Tick
   two verifies 120 markers in reverse bank order and checks the native
   marker. Read 64 bytes of ordinary `ram` at `manifest.json`'s
   `ramOffset`. Decode 16 little-endian unsigned 32-bit values using
   `fieldsLE32` and compare every field to `expected` or `unexpanded`.
   The first eight bytes are `DCR256M!`. Status 0 means awaiting the
   scene, 1 means written, 2 verified, 3 absent, and 4 mismatch.

The host emits `HELWORKS_DC_RAM` JSON records on allocation and when
a used bank window is deselected. The read and write masks record which
banks were accessed since the preceding deselection. Mask 65534 covers
all banks. Use the guest report to verify values and the host records
to check which banks the transfers reached.
