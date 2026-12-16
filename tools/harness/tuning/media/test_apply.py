"""Check patch compatibility without modifying the Flycast tree."""
import sys
from pathlib import Path
import apply

if __name__ == "__main__":
    for name in apply.PATCHES:
        src = (Path(sys.argv[1]) / "core" / name).read_bytes().decode()
        out = apply.transform(name, src)
        assert out.count(apply.INCLUDE) == 1
        assert apply.transform(name, out) == out
        try:
            apply.transform(name, out.replace(apply.PATCHES[name][0][1], ""))
        except ValueError:
            pass
        else:
            raise AssertionError(f"partial patch accepted for {name}")
    print("media patch OK")
