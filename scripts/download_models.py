#!/usr/bin/env python3
"""Download the TTS model and voice files listed in src/lis_moi/voices.json into models/.

Files already present with the expected size are skipped, so this is safe to re-run.
Uses only the standard library.

    uv run python scripts/download_models.py
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "src" / "lis_moi" / "voices.json"
MODELS = ROOT / "models"


def piper_url(base: str, model: str, filename: str) -> str:
    # fr_FR-tom-medium -> fr/fr_FR/tom/medium/<filename>
    locale, name, quality = model.split("-", 2)
    lang = locale.split("_")[0]
    return f"{base}{lang}/{locale}/{name}/{quality}/{filename}"


def wanted_files(catalog: dict) -> list[tuple[str, str]]:
    files: list[tuple[str, str]] = []
    k = catalog["kokoro"]
    if any(v["engine"] == "kokoro" for v in catalog["voices"]):
        files.append((k["model"], k["base_url"] + k["model"]))
        files.append((k["voices"], k["base_url"] + k["voices"]))
    seen = set()
    for v in catalog["voices"]:
        if v["engine"] != "piper" or v["model"] in seen:
            continue
        seen.add(v["model"])
        for fn in (f"{v['model']}.onnx", f"{v['model']}.onnx.json"):
            files.append((fn, piper_url(catalog["piper_base_url"], v["model"], fn)))
    corrector = catalog.get("corrector")
    if corrector:  # GGUF model for the AI text correction
        files.append((corrector["file"], corrector["url"]))
    return files


def remote_size(url: str) -> int | None:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "lis-moi-downloader"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n else None
    except Exception:
        return None


def download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "lis-moi-downloader"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {dest.name}: {done * 100 // total:3d}% of {total / 1e6:.0f} MB", end="", flush=True)
    print()
    tmp.replace(dest)


def main() -> int:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    MODELS.mkdir(exist_ok=True)
    for name, url in wanted_files(catalog):
        dest = MODELS / name
        if dest.exists():
            size = remote_size(url)
            if size is None or size == dest.stat().st_size:
                print(f"  ok   {name}")
                continue
        print(f"  get  {name}")
        try:
            download(url, dest)
        except Exception as e:  # noqa: BLE001
            print(f"\nERROR downloading {url}: {e}", file=sys.stderr)
            return 1
    print(f"Models ready in {MODELS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
