# Dreamcast native iteration

This development build targets the two-scene Demo Disc staged by the Dreamcast CLI. The resulting SH-4 runtime ELF embeds the staged ROM disk. The regular release build still uses the original unity translation unit. Splitting it changes the binary layout and may change optimization, so compare runs within the same kit only.

## Local use

Use Windows, Python 3.11 and the local Docker image pinned in toolchain-lock.txt. Keep the A and B staging trees and the managed conversion profile in the sibling builds/helengine-dc/code-pair-20261216 directory. Reserve a private Sweet Storage folder with request_folder, check its lease with get_lease, and set HELWORKS_SWEET_TEMP, TEMP, TMP and TMPDIR to that absolute path.

From the repository root, create a kit once. Use a new run name for each invocation. An existing kit can be selected with --kit.

~~~powershell
py -3.11 -B tools/harness/iteration/test_dc_native.py
py -3.11 -B tools/harness/iteration/dc_native.py --prepare
py -3.11 -B tools/harness/iteration/dc_native.py --run native-check A B A
py -3.11 -B tools/harness/iteration/dc_native.py --managed --rom-only --run code-check A B C:\path\to\edited\Harness A
~~~

The edited directory must contain HarnessSceneComponent.cs and HarnessState.cs. The managed converter accepts method edits and CodeGain changes with a stable interface. For A and B the worker compares all four regenerated files against independent full CLI conversions. Without --managed, the command reads staged C++ directly. It rejects other source directories in that mode.

## Reuse and evidence

The cold build uses the project's Authored make rules for the engine, platform, generated extras, catalog and ROM disk. It removes the two Harness units and the component deserializer from the generated unity. Dependency files must show that fixed objects do not consume any of the four mutable inputs. The kit includes an object archive and SHA-256 manifest. Changes to fixed inputs, including generated sources, assets, toolchain lock, worker rules or unity composition require a fresh kit.

A session starts an isolated offline KOS container with a tmpfs under its private slot. Each edit compiles the gameplay unit at -O0, relinks the complete ELF and strips debug information. The engine retains -O2. The API uses a context manager.

~~~python
with dc_native.Compiler(kit, rom_only=True) as compiler:
    folder = compiler.build(index, emitted)
    runtime = folder / dc_native.RUNTIME
~~~

Supply a Path containing the four emitted cpp/hpp files. Consume the runtime before the next call, which reuses the same slot. Keep the fixed inputs unchanged during the session. The CLI copies per-edit evidence into builds/helengine-dc/code-iteration-20261216 under the chosen run name. Runtime hashes and SH-4 load segments are checked on each edit. Omitting --rom-only also retains the map and the unstripped ELF and compares their ELF load image before and after stripping.

The receipt separates session setup from edit-to-ELF latency. The latter includes code generation when requested, native compilation, link, strip, transfer and validation. It excludes the evidence archive, emulator startup and execution. Container phase readings use /proc/uptime with 10 ms resolution. Only discard the private lease after the worker exits and all desired results have been retained.

## Optional precompiled header

Use --quick or dc_native.QuickCompiler to precompile the fixed prefix of the component deserializer during session startup. The worker checks the prefix dependency list for mutable headers and verifies GCC actually loads the precompiled header. This reuses the same kit and still compiles the three gameplay units on every edit.

~~~powershell
py -3.11 -B tools/harness/iteration/dc_native.py --managed --quick --rom-only --run rapid A B A
py -3.11 -B tools/harness/iteration/compare.py paired-check
~~~

The comparison converts each edit once, then alternates which of two resident containers compiles first. Only one compiles at a time. Both must produce identical runtime bytes for each edit. It also tests a method change from Tick++ to Tick += 2u in a private copy of A.

The local paired-01 run on 2026-12-16 measured median native times of 1.770 s with ordinary compilation and 1.317 s with the precompiled header across six edits. Including the common conversion time gave 1.926 s and 1.498 s respectively. These values exclude startup. Separate sessions with full debug products and maps had more variable edit times, with medians of 2.260 s in gameplay-01 and 2.687 s in quick-01. The complete and stripped ELFs matched byte for byte across these two runs for A, B, the method edit and the repeat of A.

## Reusing template instantiations

Use --rapid or dc_native.RapidCompiler to include more fixed gameplay headers in the precompiled prefix and build eight explicit runtime template instantiations at startup. This mode disables implicit template instantiation in the per-edit unit. A new template use can fail to link, in which case restart with --quick. The runtime layout differs from both of the earlier modes. Use symbols, execution checks and reference binaries from this same mode.

~~~powershell
py -3.11 -B tools/harness/iteration/dc_native.py --managed --rapid --rom-only --run rapid-check A B C:\path\to\double A B C:\path\to\double B A
~~~

The rapid-02 run used the Tick += 2u method edit for double. The eight edits had a median C# to runtime time of 0.914 s and ranged from 0.825 to 1.294 s after a 12.196 s session setup. Every edit regenerated C++ and compiled, linked and stripped a fresh executable. All runtime files matched their corresponding rapid-01 full-product builds byte for byte. These are build timings only.
