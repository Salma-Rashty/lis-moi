"""Texts that already name their speakers: put each turn on one "Nom : texte" line, without AI.

The names come from the text only. Labels damaged by OCR are recognised too:

    Médecin Q Bonjour Monsieur, …      (an icon read as a letter or a symbol)
    Médecin® D'accord. …
    Monsieur                           (the name alone, the reply on the next line)
    * Bonjour, je ne sais pas …
    Patient Merci à vous.              (a known name followed directly by the reply)
    MARIE. — Tu es là ?  /  PAUL : Oui.

A turn's broken lines are joined, icons and junk lines (page numbers, stray symbols) are
removed, and what comes before the first name (a title) stays as narration."""

from __future__ import annotations

import re
from collections import Counter

from . import guard
from .prompt import NARRATOR
from .render import Segment, normalize_name, render
from .units import _is_junk_line, fix_ocr_chars, is_narrative, remove_junk

_WORD = r"[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]+"  # two letters at least: "Il" is not "I" + an icon
_NAME = rf"{_WORD}(?:[ \t]{_WORD}){{0,2}}"  # one to three capitalized words
# An icon in front of a reply, as OCR reads it: one to three marks, each a symbol (*, •, ®,
# », ›, a comma…), glued or not, or a lone letter (Q, A, l, 1, y, a…) after a space. The reply
# after it starts with a capital.
_MARK = r"(?:[ \t]*[^\w\s«\"'(\[—–\-.!?…:;]|[ \t]+[QAIl1|ya](?![\w'’]))"
_ICON = rf"(?:{_MARK}){{1,3}}"
_REPLY = r"[ \t]+(?=[A-ZÀ-ÖØ-Þ«\"'\d])"
_SEP = re.compile(rf"^({_NAME})[ \t]*(?::|\.[ \t]*[—–\-]|[—–])[ \t]*(?=\S)")  # Paul : / MARIE. — / Paul —
_WITH_ICON = re.compile(rf"^({_NAME})({_ICON}){_REPLY}")  # Médecin Q Bonjour / Médecin® D'accord
_ALONE = re.compile(rf"^({_NAME})(?:{_ICON})?[ \t]*$")  # Médecin  (the reply on the next line)
_LEADING_ICON = re.compile(rf"^(?:{_MARK})+{_REPLY}|^[^\w\s«\"'(\[—–\-.!?…:;]{{1,2}}{_REPLY}")
_NOT_LABELS = ("chapitre", "acte", "scène", "scene", "partie", "page", "fin")


def _candidate(line: str, nxt: str) -> tuple[str, bool] | None:
    """(name, strong) if the line starts like a labelled turn. strong: a separator or an icon
    follows the name; a name alone on its line counts only if a reply follows."""
    if m := _SEP.match(line):
        return normalize_name(m.group(1)), True
    if m := _WITH_ICON.match(line):
        # a comma alone is weak: "Marie, Paul et Léa partirent." is not a turn
        return normalize_name(m.group(1)), m.group(2).replace(" ", "") != ","
    if (m := _ALONE.match(line)) and nxt and not _ALONE.match(nxt):
        # "Patient" then "* Oui, …": the reply's icon on the next line makes it sure
        return normalize_name(m.group(1)), bool(_LEADING_ICON.match(nxt))
    return None


def find_labels(lines: list[str]) -> set[str]:
    """Speaker names written in the text. A name counts if it labels two turns or more; a
    name seen once counts if another name has a separator or an icon too (two people talking)."""
    counts: Counter[str] = Counter()
    strong: set[str] = set()
    for line, nxt in zip(lines, lines[1:] + [""]):
        found = _candidate(line, nxt)
        if found and not found[0].lower().startswith(_NOT_LABELS):
            counts[found[0]] += 1
            if found[1]:
                strong.add(found[0])
    labels = {n for n, c in counts.items() if c >= 2}
    if len(labels | strong) >= 2:
        labels |= strong
    return labels if len(labels) >= 2 or any(c >= 2 for c in counts.values()) else set()


def _split_label(line: str, labels: set[str]) -> tuple[str | None, str]:
    """(speaker, rest of the line) when the line starts with a known name."""
    for pattern in (_SEP, _WITH_ICON, _ALONE):
        m = pattern.match(line)
        if m and normalize_name(m.group(1)) in labels:
            return normalize_name(m.group(1)), line[m.end() :].strip()
    # "Patient Merci à vous." : a known name, then the reply with no mark in between
    for name in sorted(labels, key=len, reverse=True):
        m = re.match(rf"({re.escape(name)})[ \t]+(?=[A-ZÀ-ÖØ-Þ«\"'])", line, re.I)
        if m and normalize_name(m.group(1)) == name:
            return name, line[m.end() :].strip()
    return None, line


def _append(text: str, line: str) -> str:
    if re.search(r"\w-$", text) and line[:1].islower():
        return text[:-1] + line  # a word cut at the end of a line ("pei-" "gnez-vous")
    return f"{text} {line}" if text else line


def format_script(text: str) -> tuple[str, list[str]] | None:
    """The text as "Nom : texte" lines, and the junk lines removed; None if it names no speakers
    (or, as a safety net, if the script lost or gained a word compared with the lines kept)."""
    lines = [l.strip() for l in fix_ocr_chars(text.replace("\r\n", "\n")).split("\n")]
    content = [l for l in lines if l]
    labels = find_labels(content)
    if not labels:
        return None

    turns: list[list] = []  # [speaker or NARRATOR, text, new_paragraph]
    removed: list[str] = []
    waiting: str | None = None  # a name alone on its line: its reply is on the next line
    blank = False
    for line in lines:
        if not line:
            blank = True
            continue
        if _is_junk_line(line):
            removed.append(line)
            continue
        speaker, rest = _split_label(line, labels)
        if speaker is None and waiting:
            speaker, rest = waiting, line
        if speaker is not None:
            waiting = None
            rest = _LEADING_ICON.sub("", rest)
            if not rest:
                waiting = speaker
                continue
            turns.append([speaker, rest, False])
            blank = False
            continue
        if turns and turns[-1][0] != NARRATOR and not (is_narrative(line) or line.startswith("(")):
            # A blank line inside a turn is an OCR gap, not the end of the turn.
            turns[-1][1] = _append(turns[-1][1], line)
        elif turns and turns[-1][0] == NARRATOR and not blank and turns[-1][1][-1:] not in ".!?…»:":
            turns[-1][1] = _append(turns[-1][1], line)  # a narration line cut in two
        else:
            turns.append([NARRATOR, line, blank and bool(turns)])
        blank = False

    segments = [Segment(spk, remove_junk(txt), new) for spk, txt, new in turns]
    script = render([s for s in segments if s.text])
    # Joining lines and dropping icons and junk lines are safe by construction; the layout
    # must not lose or add a word on top of that.
    kept = "\n".join(txt if spk == NARRATOR else f"{spk} {txt}" for spk, txt, _ in turns)
    if not guard.check(kept, script, drop_junk=True).ok:
        return None
    return script, removed
