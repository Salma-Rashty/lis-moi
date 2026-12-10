#!/usr/bin/env python3
"""Evaluate the AI dialogue formatting on samples/noisy/ against hand-made scripts.

Every output is read by the app's dialogue parser (what the voices will actually do) and
compared with samples/noisy/expected/*.txt, turn by turn:

  * turns    - expected turns (speech or narration) found with the same boundaries:
               same kind and ≥ 90 % similar text
  * person   - matched speech turns given to the right person, under the best one-to-one
               mapping of names ("Personne 1" may stand for "Léa": still the right person)
  * name     - matched speech turns whose label is exactly the expected name
  * words    - character error rate of the text without labels and accents: words added,
               dropped or changed (lower is better)
  * time, AI failed - seconds per sample; chunks the engine failed (fixed rules used)

    uv run python scripts/eval_correction.py                       # before, apple, bundled model
    uv run python scripts/eval_correction.py --engines rules bundled models/candidates/*.gguf -v
    uv run python scripts/eval_correction.py --markdown docs/correction-eval.md
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from lis_moi.correction import Corrector  # noqa: E402
from lis_moi.correction.engines import AppleEngine, LlamaEngine, apple_status, bundled_path  # noqa: E402
from lis_moi.correction.render import strip_labels  # noqa: E402
from lis_moi.dialogue import parse_dialogue, speakable  # noqa: E402
from lis_moi.extract import extract  # noqa: E402

NOISY = ROOT / "samples" / "noisy"
SAMPLES = [
    ("un_paragraphe.txt", "one paragraph, names to infer"),
    ("deux_voix.txt", "one paragraph, no names"),
    ("sans_tirets.txt", "lines, no marks"),
    ("boulangerie.jpg", "photo OCR"),
    ("pharmacie.jpg", "chat screenshot, names + icons"),
    ("train_de_nuit.pdf", "PDF, names in tags"),
    ("theatre.txt", "theatre labels"),
    ("style.txt", "prose + dashes"),
    # held out: written after the rules were tuned on the samples above, to check overfitting
    ("marche.txt", "held-out: one paragraph, names"),
    ("entretien.txt", "held-out: scan with labels"),
    ("quai.txt", "held-out: dashes + tags"),
]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def turns(text: str) -> list[tuple[str | None, str]]:
    """(speaker, or None for narration; spoken text): one item per line and speaker."""
    r = parse_dialogue(text)
    out: list[tuple[str | None, str]] = []
    last_line = None
    for seg in r.segments:
        line_no = text.count("\n", 0, seg.start)
        piece = speakable(text[seg.start : seg.end])
        if out and line_no == last_line and out[-1][0] == seg.speaker:
            out[-1] = (seg.speaker, out[-1][1] + " " + piece)
        else:
            out.append((seg.speaker, piece))
        last_line = line_no
    return out


@dataclass
class Score:
    turns: int
    expected_turns: int
    extra_turns: int
    person: int
    speech_turns: int
    name: int
    named_turns: int
    words_cer: float


def score(output: str, expected: str) -> Score:
    exp, out = turns(expected), turns(output)
    used: set[int] = set()
    pairs: list[tuple[str, str]] = []  # (expected, output) speaker of matched speech turns
    matched, start = 0, 0
    for spk, txt in exp:
        for j in range(start, len(out)):
            s2, t2 = out[j]
            if j in used or (spk is None) != (s2 is None):
                continue
            if fuzz.ratio(fold(txt), fold(t2)) >= 90:
                used.add(j)
                matched += 1
                start = j + 1
                if spk is not None:
                    pairs.append((spk, s2))
                break
    right, taken_e, taken_o = 0, set(), set()
    for (e, o), n in Counter(pairs).most_common():  # best one-to-one mapping, by frequency
        if e not in taken_e and o not in taken_o:
            taken_e.add(e)
            taken_o.add(o)
            right += n
    named = [(e, o) for e, o in pairs if not e.startswith("Personne")]
    words_e, words_o = fold(strip_labels(expected)), fold(strip_labels(output))
    return Score(
        matched,
        len(exp),
        max(0, len(out) - matched),
        right,
        sum(1 for s, _ in exp if s is not None),
        sum(1 for e, o in named if e == o),
        sum(1 for s, _ in exp if s is not None and not s.startswith("Personne")),
        Levenshtein.distance(words_o, words_e) / max(1, len(words_e)),
    )


@dataclass
class Row:
    engine: str
    sample: str
    file: str
    score: Score
    seconds: float
    failed: list[str]
    text: str


def run(engines: list[str], verbose: bool) -> list[Row]:
    inputs = {f: extract(NOISY / f) for f, _ in SAMPLES}
    rows: list[Row] = []
    for spec in engines:
        if spec == "rules":
            name, corrector = "before (simple cleaning, no formatting)", None
        elif spec == "apple":
            ok, why = apple_status()
            if not ok:
                print(f"skip apple: {why}")
                continue
            name, corrector = "apple", Corrector(AppleEngine())
        else:
            path = Path(spec) if spec != "bundled" else bundled_path()
            if not path or not path.exists():
                print(f"skip {spec}: file not found")
                continue
            t = time.time()
            engine = LlamaEngine(path)
            print(f"loaded {path.name} in {time.time() - t:.1f}s")
            name, corrector = path.stem, Corrector(engine)
        for f, label in SAMPLES:
            expected = (NOISY / "expected" / (Path(f).stem + ".txt")).read_text(encoding="utf-8")
            res = inputs[f]
            t = time.time()
            if corrector is None:
                text, failed = res.text, []
            else:
                r = corrector.correct(res.raw_text)
                text, failed = r.text, [f"#{c.index}: {c.reason}" for c in r.rejected]
            rows.append(Row(name, label, f, score(text, expected), time.time() - t, failed, text))
            if verbose:
                s = rows[-1].score
                print(f"\n--- {name} / {f}: turns {s.turns}/{s.expected_turns}, person {s.person}/{s.speech_turns}"
                      f", name {s.name}/{s.named_turns} ---\n{text}\n{failed or ''}")
        if corrector is not None:
            corrector.close()
    return rows


def table(rows: list[Row]) -> str:
    lines = [
        "| Engine | Sample | Turns | Extra | Right person | Right name | Words CER ↓ | Time (s) | AI failed |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        s = r.score
        lines.append(
            f"| {r.engine} | {r.sample} | {s.turns}/{s.expected_turns} | {s.extra_turns} | {s.person}/{s.speech_turns} "
            f"| {s.name}/{s.named_turns} | {s.words_cer:.3f} | {r.seconds:.1f} | {'; '.join(r.failed) or '—'} |"
        )
    lines += [
        "",
        "| Engine | Turns | Right person | Right name | Mean words CER ↓ | Total time (s) | AI failed |",
        "|---|---|---|---|---|---|---|",
    ]
    for name in dict.fromkeys(r.engine for r in rows):
        sc = [r.score for r in rows if r.engine == name]
        rs = [r for r in rows if r.engine == name]
        lines.append(
            f"| {name} | {sum(s.turns for s in sc)}/{sum(s.expected_turns for s in sc)} "
            f"| {sum(s.person for s in sc)}/{sum(s.speech_turns for s in sc)} "
            f"| {sum(s.name for s in sc)}/{sum(s.named_turns for s in sc)} "
            f"| {sum(s.words_cer for s in sc) / len(sc):.3f} | {sum(r.seconds for r in rs):.1f} "
            f"| {sum(len(r.failed) for r in rs)} |"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", nargs="+", default=["rules", "apple", "bundled"])
    ap.add_argument("--markdown", type=Path)
    ap.add_argument("--outputs", type=Path, help="also write each output script to this folder")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    rows = run(args.engines, args.verbose)
    out = table(rows)
    print("\n" + out)
    if args.outputs:
        args.outputs.mkdir(parents=True, exist_ok=True)
        for r in rows:
            safe = re.sub(r"[^\w.-]+", "_", r.engine)
            (args.outputs / f"{safe}__{Path(r.file).stem}.txt").write_text(r.text + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(
            "# AI dialogue formatting: evaluation\n\nGenerated by `scripts/eval_correction.py` on "
            "`samples/noisy/` (expected scripts in `samples/noisy/expected/`).\n\n"
            "- **Turns**: expected turns found with the same kind (speech or narration) and the same words.\n"
            "- **Extra**: turns in the output that match no expected turn (a cut in the wrong place).\n"
            "- **Right person**: speech turns given to the right person, under the best one-to-one\n"
            "  mapping of output labels to expected ones (so Personne 1 for Sophie counts).\n"
            "- **Right name**: speech turns whose label is exactly the expected one.\n"
            "- **Words CER**: character error rate of the words alone (labels removed, accents folded);\n"
            "  0 means no word was changed, added or lost. Removing a header counts as a change only if\n"
            "  the expected script keeps it.\n"
            "- **AI failed**: passages where every engine attempt failed and the fixed rules took over.\n"
            "- *before* is the text as the app shows it without formatting (simple cleaning only).\n"
            "  Texts that already name their speakers (theatre, interview, chat screenshot) are laid\n"
            "  out without AI, so they score the same with every engine.\n"
            "- Apple's model does not answer exactly the same way each run: its numbers move by a few\n"
            "  turns between runs.\n\n"
            "The *held-out* samples were written after the rules and prompt were tuned on the others,\n"
            "then used for one more round of general fixes, so they are only partly unseen.\n\n"
            + out + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
