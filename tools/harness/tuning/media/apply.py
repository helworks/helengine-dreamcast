"""Apply the Dreamcast media profile to a Flycast source tree."""
import sys
from pathlib import Path

HEADER = "helworks_media.h"
INCLUDE = '#include "helworks_media.h"'
GD = "hw/gdrom/gdromv3.cpp"
HLE = "reios/gdrom_hle.cpp"
MAPLE = "hw/maple/maple_if.cpp"
GDI = "imgread/gdi.cpp"


def read(expr):
    return ("return " + expr + ";", "return helworks_media::readDelay(" + expr + ");", 1)


PATCHES = {
    GD: [
        read("512"),
        read("sh4CyclesForXfer(10240, 1'800'000)"),
        read("sh4CyclesForXfer(std::min<u32>(10240, len - SB_GDLEND), 25'000'000)"),
        ("sh4_sched_request(gdrom_schid, SH4_MAIN_CLOCK / 50);",
         "sh4_sched_request(gdrom_schid, helworks_media::seekDelay(SH4_MAIN_CLOCK / 50));", 2),
    ],
    HLE: [read("1000000"), read("len * 2")],
    MAPLE: [
        ("u32 xferIn = 0;", "u32 xferIn = 0;\n\tu64 vmuCycles = 0;", 1),
        ("""xferIn += plen * sizeof(u32) + 3; // start, parity and stop bytes
				xferOut += outlen + 3;""",
         """const u32 requestBytes = plen * sizeof(u32) + 3;
				const u32 responseBytes = outlen + 3;
				u32 speed = 1;
				if (plen >= 3 && p_data[1] == MFID_1_Storage && pDevice->get_device_type() == MDT_SegaVMU)
				{
					if (command == MDCF_BlockRead)
						speed = helworks_media::profile().vmuRead;
					else if (command == MDCF_BlockWrite)
						speed = helworks_media::profile().vmuWrite;
				}
				if (speed == 1)
				{
					xferIn += requestBytes;
					xferOut += responseBytes;
				}
				else
				{
					const u32 ticks = sh4CyclesForXfer(requestBytes, 2'000'000 / 8)
						+ sh4CyclesForXfer(responseBytes, 740'000 / 8);
					vmuCycles += helworks_media::delay(ticks, speed);
				}""", 1),
        ("cycles = std::min<u32>(cycles, SH4_MAIN_CLOCK);",
         "cycles = std::min<u64>(cycles + vmuCycles, SH4_MAIN_CLOCK);", 1),
    ],
    GDI: [
        ("if ((fileInfo.size - OFFSET) % SSIZE != 0)",
         """const unsigned capacity = helworks_media::profile().capacity;
		if (capacity > 1 && !helworks_media::fits(capacity, FADS, OFFSET, fileInfo.size, SSIZE))
		{
			t.Destroy();
			throw FlycastException("Invalid GDI track or media capacity exceeded");
		}
		if ((fileInfo.size - OFFSET) % SSIZE != 0)""", 1),
        ("disc->FillGDSession();",
         """disc->FillGDSession();
	if (helworks_media::profile().capacity > 1)
		for (const auto& track : disc->tracks)
			if (track.EndFAD >= disc->EndFAD)
				disc->EndFAD = disc->LeadOut.StartFAD = track.EndFAD + 1;""", 1),
    ],
}


def transform(name, source):
    newline = "\r\n" if "\r\n" in source else "\n"
    source = source.replace("\r\n", "\n")
    patched = INCLUDE in source
    for old, new, expected in PATCHES[name]:
        if source.count(new if patched else old) != expected:
            raise ValueError(f"{name}: unexpected Flycast source near {old}")
        if not patched:
            source = source.replace(old, new)
    if not patched:
        source = source.replace("#include ", INCLUDE + "\n#include ", 1)
    return source.replace("\n", newline)


def apply(root):
    core = root / "core"
    changes = {core / name: transform(name, (core / name).read_bytes().decode()).encode()
               for name in PATCHES}
    changes[core / HEADER] = Path(__file__).with_name(HEADER).read_bytes()
    for path, data in changes.items():
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
