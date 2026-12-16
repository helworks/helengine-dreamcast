# Dreamcast Code proof

The recorder calls `events.Log` during each launch. The offline tools inspect
that recording without opening Flycast, capturing a display or contacting a
running MCP server.

## Requirements

Run on Windows with Python 3.11+, Pillow, Node.js and FFmpeg including ffprobe,
libx264rgb, libx264 and libx265. Keep the sibling `helworks.github.io` checkout
available for its projection and validation modules. Use the same FFmpeg build
and machine when reviewing because review reproduces both MP4 files byte for byte.

Use the private folder returned by Sweet Storage for temporary files. Set
`HELWORKS_SWEET_TEMP` to its verified absolute path and run the commands with
write access to that lease. The `build` command creates a fresh private bundle
under the preserved run and a separate new staging directory outside the site.
From the Dreamcast repository, with `$run` set to the absolute run path and
`$public` to the proposed staging path, run

```powershell
python -B tools/harness/proof/test_proof.py -v
python -B tools/harness/proof/dc_proof.py build $run $public
python -B tools/harness/proof/dc_proof.py review $run $public
```

`review` reads the staged files or a copy of those same five files on the site.
It writes only temporary transcodes in the lease. After successful review, keep
the public files at their durable destination before the lease expires. The
tools never publish. A failed build may leave an incomplete bundle. Preserve
the capture and use a fresh destination for another build.

## Evidence

Keep the original workspace layout. MCP requests record absolute WSL paths.
The external policy binds the reviewed input route, the two stripped ELF hashes
and `builds/helengine-dc/code-pair-20261216/pair.json`. Retain the full and
stripped ELF files in `builds/helengine-dc/code-iteration-20261216/qualification/{00,01}`.

The run directory contains `manifest.json`, `recording.json`, `code.jsonl`
and directories `A1`, `A2`, `B1`, `B2`. Each directory contains the live
`events.jsonl`, `observations.json`, the EmuCap `journal.jsonl` and sequential
`frames/0001.png` through the final guest image. The recorder logs a step per
completed vblank. An interrupted step can expose a breakpoint at the current
frame before completion. Its register and RAM observations stay at that frame.
The player clock is guest frame time, excluding host waits between launches.

The 43 checks cover four boots, the menu and scene code, PC and advancing
counter in every launch, inputs, results, four refusals and three replays.
The auditor also verifies the changed PresentCode bytes against RAM, reads
the gain and RESULT text, and checks the arithmetic against the final scene
tick. It compares each replay with the recording and checks all 18 Code
exchanges against the guest journals. Raw requests, paths, addresses and
memory bytes remain private.

The private `bundle` retains a lossless RGB master, both silent transcodes,
the full run timeline, full receipt, manifest and projected timeline. The
master must decode to the original RGB stream. Every video must have one
sample per guest frame, fixed geometry and one video stream. Public clips
are HEVC and H.264, each capped at 2,000,000 bytes. The site validator checks
the full projection and external policy before the tool exports two clips,
a manifest, a timeline and a summary receipt. A review recomputes all five.
