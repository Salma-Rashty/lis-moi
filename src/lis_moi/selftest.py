"""Headless end-to-end check, runnable inside the built app:

    Lis-moi.app/Contents/MacOS/Lis-moi --selftest <samples_dir> <out_dir>

Extracts every sample, synthesizes a sentence with every voice, renders the
dialogue sample to WAV and M4A. Exit code 0 means everything worked.
"""

from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path


def run(samples: Path, out: Path) -> int:
    from .cleaning import clean_text
    from .extract import extract
    from .pipeline import MODE_DIALOGUE, Synthesizer, build_utterances
    from .tts import VoiceRegistry

    out.mkdir(parents=True, exist_ok=True)
    failures = 0

    def check(name: str, fn) -> None:
        nonlocal failures
        t = time.time()
        try:
            detail = fn()
            print(f"OK   {name} ({time.time() - t:.1f}s) {detail or ''}", flush=True)
        except Exception:  # noqa: BLE001
            failures += 1
            print(f"FAIL {name}", flush=True)
            traceback.print_exc()

    reg = VoiceRegistry()
    check("voices found", lambda: f"{reg.ids()} missing={[v.id for v in reg.missing]}" if reg.voices and not reg.missing else 1 / 0)

    for f in sorted(samples.iterdir()):
        if f.suffix.lower() in {".txt", ".pdf", ".png", ".md", ".docx", ".rtf", ".jpg"}:
            check(f"extract {f.name}", lambda f=f: f"{len(extract(f).text.split())} words, ocr_pages={extract(f).ocr_pages}")

    for vid in reg.ids():
        def speak(vid=vid):
            a = reg.synthesize(vid, "Bonjour, ceci est un essai de la voix française.", 1.0)
            if len(a) <= reg.sample_rate:
                raise RuntimeError("audio too short")
            return f"{len(a) / reg.sample_rate:.1f}s"

        check(f"voice {vid}", speak)

    def render(ext: str):
        text = clean_text((samples / "dialogue.txt").read_text(encoding="utf-8"))
        us = build_utterances(text, MODE_DIALOGUE, "siwis", {"Personnage 1": "tom", "Personnage 2": "jessica"})
        path = out / f"dialogue{ext}"
        if not Synthesizer(reg).render(us, 1.0, path):
            raise RuntimeError("render cancelled")
        return f"{path} {path.stat().st_size // 1024} KB"

    check("render WAV", lambda: render(".wav"))
    check("render M4A", lambda: render(".m4a"))
    print("SELFTEST", "PASSED" if failures == 0 else f"FAILED ({failures})", flush=True)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(run(Path(sys.argv[1]), Path(sys.argv[2])))
