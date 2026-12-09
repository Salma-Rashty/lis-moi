"""Report the minimum macOS version (LC_BUILD_VERSION minos) of every Mach-O file under a path.

    python scripts/check_macos_target.py dist/Lis-moi.app --max 26.0
    python scripts/check_macos_target.py .venv/.../llama_cpp --exact 26.0 -q

Exit code 1 when a binary needs a newer macOS than --max, or differs from --exact.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

MACHO_MAGIC = {
    b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe",  # 64/32-bit little endian
    b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca",  # universal
}
SKIP_SUFFIXES = {".gguf", ".onnx", ".bin", ".py", ".pyc", ".json", ".txt", ".png", ".icns", ".qm"}


def version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def is_macho(p: Path) -> bool:
    if p.suffix in SKIP_SUFFIXES or p.is_symlink() or not p.is_file():
        return False
    try:
        with p.open("rb") as f:
            return f.read(4) in MACHO_MAGIC
    except OSError:
        return False


def minos(p: Path) -> str:
    """Highest minimum macOS version over the slices of a Mach-O file."""
    out = subprocess.run(["otool", "-l", str(p)], capture_output=True, text=True).stdout
    found: list[str] = []
    cmd = None
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("cmd "):
            cmd = s.split()[1]
        elif cmd == "LC_BUILD_VERSION" and s.startswith("minos "):
            found.append(s.split()[1])
        elif cmd == "LC_VERSION_MIN_MACOSX" and s.startswith("version "):
            found.append(s.split()[1])
    return max(found, key=version_key) if found else "?"


def scan(root: Path) -> dict[Path, str]:
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if is_macho(p))
    return {p: minos(p) for p in files}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", type=Path)
    ap.add_argument("--max", help="fail if any binary requires a newer macOS than this")
    ap.add_argument("--exact", help="fail if any binary's minos differs from this")
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args()

    found = scan(a.path)
    if not found:
        print(f"no Mach-O files under {a.path}", file=sys.stderr)
        return 1
    bad = []
    for p, v in found.items():
        if v == "?" or (a.max and version_key(v) > version_key(a.max)) or (a.exact and v != a.exact):
            bad.append((p, v))
    highest = max(found.values(), key=lambda v: version_key(v) if v != "?" else (999,))
    if not a.quiet:
        counts = Counter(found.values())
        summary = ", ".join(f"{v}: {counts[v]}" for v in sorted(counts, key=version_key))
        print(f"{len(found)} Mach-O files; minos {summary}; highest {highest}")
    for p, v in bad:
        print(f"  {v:>6}  {p}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
