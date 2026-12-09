#!/usr/bin/env python3
"""Evaluate AI correction engines on samples/noisy/ against the expected clean texts.

For each engine and sample it reports:
  * CER  - character error rate vs. the expected text (whitespace collapsed), lower is better
  * turns - dialogue turns the parser detects correctly (right text and right speaker role)
  * lines - expected lines (titles, paragraphs, turns) reproduced exactly: layout errors
  * time - seconds for the whole sample
  * rejected - chunks the safety guard refused (kept as rule-based cleaning)

    uv run python scripts/eval_correction.py                       # rules, apple, bundled model
    uv run python scripts/eval_correction.py --engines rules apple models/candidates/*.gguf
    uv run python scripts/eval_correction.py --markdown docs/correction-eval.md
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from lis_moi.correction import Corrector  # noqa: E402
from lis_moi.correction.engines import AppleEngine, LlamaEngine, apple_status, bundled_path  # noqa: E402
from lis_moi.dialogue import parse_dialogue, speakable  # noqa: E402
from lis_moi.extract import extract  # noqa: E402

NOISY = ROOT / "samples" / "noisy"
SAMPLES = [
    ("boulangerie.jpg", "photo OCR"),
    ("train_de_nuit.pdf", "PDF messy"),
    ("sans_tirets.txt", "no marks"),
    ("theatre.txt", "theatre labels"),
    ("style.txt", "clean, must not change"),
]


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def cer(output: str, expected: str) -> float:
    o, e = norm_ws(output), norm_ws(expected)
    return Levenshtein.distance(o, e) / max(1, len(e))


def turns(text: str) -> list[tuple[str, str]]:
    """Dialogue turns as (speaker role, spoken text), one per dialogue line."""
    r = parse_dialogue(text)
    out: list[tuple[str, str]] = []
    last_line = None
    for seg in r.segments:
        if seg.speaker is None:
            continue
        line_no = text.count("\n", 0, seg.start)
        piece = speakable(text[seg.start : seg.end])
        if out and line_no == last_line and out[-1][0] == seg.speaker:
            out[-1] = (seg.speaker, out[-1][1] + " " + piece)
        else:
            out.append((seg.speaker, piece))
        last_line = line_no
    return out


def turn_accuracy(output: str, expected: str) -> tuple[int, int, int]:
    """(matched, expected, extra) turns. A turn matches if an unused output turn has the same
    speaker role and ≥ 85 % similar text (incises may be split differently)."""
    exp, out = turns(expected), turns(output)
    used: set[int] = set()
    matched = 0
    for spk, txt in exp:
        for j, (s2, t2) in enumerate(out):
            if j in used or s2.lower() != spk.lower():
                continue
            if fuzz.ratio(norm_ws(txt).lower(), norm_ws(t2).lower()) >= 85:
                used.add(j)
                matched += 1
                break
    return matched, len(exp), max(0, len(out) - matched)


def line_accuracy(output: str, expected: str) -> tuple[int, int]:
    """Expected non-empty lines (titles, paragraphs, turns with their markers) found in the
    output with ≥ 95 % similarity: catches merged titles and narration read as dialogue."""
    exp = [norm_ws(l) for l in expected.splitlines() if l.strip()]
    out = [norm_ws(l) for l in output.splitlines() if l.strip()]
    used: set[int] = set()
    hit = 0
    for line in exp:
        for j, o in enumerate(out):
            if j not in used and fuzz.ratio(line, o) >= 95:
                used.add(j)
                hit += 1
                break
    return hit, len(exp)


@dataclass
class Row:
    engine: str
    sample: str
    cer: float
    matched: int
    expected_turns: int
    extra_turns: int
    lines_ok: int
    lines: int
    seconds: float
    rejected: list[str]


class RulesOnly:
    label = "Règles seules (sans IA)"


def run(engines: list[str], verbose: bool) -> list[Row]:
    inputs = {f: extract(NOISY / f) for f, _ in SAMPLES}
    rows: list[Row] = []
    for spec in engines:
        if spec == "rules":
            name, corrector = "rules (baseline)", None
        elif spec == "auto":
            from lis_moi.correction.engines import select_engine

            key, why = select_engine("auto")
            if key != "apple":
                print(f"skip auto: {why}")
                continue
            bpath = bundled_path()
            name = "auto (apple + bundled backup)"
            corrector = Corrector(AppleEngine(), backup=(lambda: LlamaEngine(bpath)) if bpath and bpath.exists() else None)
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
                text, rejected = res.text, []
            else:
                r = corrector.correct(res.raw_text)
                text, rejected = r.text, [f"#{c.index}: {c.reason}" for c in r.rejected]
            secs = time.time() - t
            m, n, extra = turn_accuracy(text, expected)
            lo, ln = line_accuracy(text, expected)
            rows.append(Row(name, label, cer(text, expected), m, n, extra, lo, ln, secs, rejected))
            if verbose:
                print(f"\n--- {name} / {f} (CER {rows[-1].cer:.3f}, turns {m}/{n}) ---\n{text}\n{rejected}")
        if corrector is not None:
            corrector.close()
    return rows


def table(rows: list[Row]) -> str:
    lines = [
        "| Engine | Sample | CER ↓ | Turns detected | Extra turns | Lines correct | Time (s) | Rejected chunks |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        rej = "; ".join(r.rejected) if r.rejected else "—"
        lines.append(
            f"| {r.engine} | {r.sample} | {r.cer:.3f} | {r.matched}/{r.expected_turns} | {r.extra_turns} "
            f"| {r.lines_ok}/{r.lines} | {r.seconds:.1f} | {rej} |"
        )
    lines += [
        "",
        "| Engine | Mean CER ↓ | Turns detected | Lines correct | Total time (s) | Rejected |",
        "|---|---|---|---|---|---|",
    ]
    for name in dict.fromkeys(r.engine for r in rows):
        rs = [r for r in rows if r.engine == name]
        lines.append(
            f"| {name} | {sum(r.cer for r in rs) / len(rs):.3f} | "
            f"{sum(r.matched for r in rs)}/{sum(r.expected_turns for r in rs)} | "
            f"{sum(r.lines_ok for r in rs)}/{sum(r.lines for r in rs)} | "
            f"{sum(r.seconds for r in rs):.1f} | {sum(len(r.rejected) for r in rs)} |"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", nargs="+", default=["rules", "apple", "bundled"])
    ap.add_argument("--markdown", type=Path)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    rows = run(args.engines, args.verbose)
    out = table(rows)
    print("\n" + out)
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(
            "# AI correction evaluation\n\nGenerated by `scripts/eval_correction.py` on samples/noisy/.\n\n" + out + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
