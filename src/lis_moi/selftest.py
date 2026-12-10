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
        us = build_utterances(text, MODE_DIALOGUE, "siwis", {"Personne 1": "tom", "Personne 2": "jessica"})
        path = out / f"dialogue{ext}"
        if not Synthesizer(reg).render(us, 1.0, path):
            raise RuntimeError("render cancelled")
        return f"{path} {path.stat().st_size // 1024} KB"

    check("render WAV", lambda: render(".wav"))
    check("render M4A", lambda: render(".m4a"))

    # AI dialogue formatting: every available engine on a noisy sample
    from .correction import Corrector, create_engine, select_engine
    from .correction.engines import apple_status, bundled_status
    from .dialogue import parse_dialogue

    noisy = samples / "noisy" / "train_de_nuit.pdf"
    if noisy.exists():
        raw = extract(noisy).raw_text
        apple_ok, apple_why = apple_status()
        bundled_ok, bundled_why = bundled_status()

        def formatted(engine_key: str, backup_key: str | None):
            def run():
                factory = (lambda: create_engine(backup_key)) if backup_key else None
                r = Corrector(create_engine(engine_key), backup=factory).correct(raw)
                speakers = parse_dialogue(r.text).speakers
                if r.rejected:
                    raise RuntimeError("AI failed: " + "; ".join(c.reason for c in r.rejected))
                # Words untouched, the tag on its own (narration) line, and two voices for the parser.
                if "vieille dame" not in r.text or "demanda Thomas." not in r.text.split("\n") or len(speakers) < 2:
                    raise RuntimeError(f"unexpected script, speakers={speakers}:\n{r.text}")
                return f"speakers {speakers}, {r.seconds:.1f}s"
            return run

        if apple_ok:
            check("dialogue formatting apple", formatted("apple", None))
        else:
            print(f"SKIP apple: {apple_why}", flush=True)
        if bundled_ok:
            check("dialogue formatting bundled", formatted("bundled", None))
        else:
            print(f"SKIP bundled: {bundled_why}", flush=True)
        chat = samples / "noisy" / "pharmacie.jpg"
        if chat.exists():

            def names_kept():
                # A chat screenshot that names its speakers: OCR (enlarged), then no AI at all.
                class NoAI:
                    label = "none"

                    def assign(self, *a):
                        raise RuntimeError("the AI was called on a text that names its speakers")

                r = Corrector(NoAI()).correct(extract(chat).raw_text)
                if r.speakers != ["Pharmacien", "Cliente"] or "Pharmacien : Bonjour Madame" not in r.text:
                    raise RuntimeError(f"unexpected script:\n{r.text}")
                return f"speakers {r.speakers}, {r.seconds:.2f}s"

            check("dialogue formatting without AI (names in the text)", names_kept)
        key, _ = select_engine("auto")
        if key:
            backup = "apple" if key == "bundled" and apple_ok else None
            check(f"dialogue formatting auto ({key}{' + ' + backup if backup else ''})", formatted(key, backup))
    print(f"engine (auto): {select_engine('auto')}", flush=True)

    # Start-up check, as the app runs it (with the bundled model really loaded)
    from .correction.engines import LlamaEngine, macos_version
    from .correction.health import diagnose

    def startup_check():
        h = diagnose("auto", load_bundled=lambda: LlamaEngine().close())
        if any(p.code.startswith("bundled") for p in h.problems):
            raise RuntimeError("; ".join(f"{p.title} ({p.detail})" for p in h.problems))
        notes = ", ".join(p.code for p in h.problems) or "no problem"
        return f"macOS {'.'.join(map(str, macos_version()))}: {h.engine}, {notes}"

    check("start-up check (auto)", startup_check)
    print("SELFTEST", "PASSED" if failures == 0 else f"FAILED ({failures})", flush=True)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(run(Path(sys.argv[1]), Path(sys.argv[2])))
