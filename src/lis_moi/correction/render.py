"""Turn the model's structured output into normalized text the dialogue parser understands."""

from __future__ import annotations

import re
from dataclasses import dataclass

NARRATION = "narration"
DIALOGUE = "dialogue"


@dataclass
class Segment:
    type: str  # "narration" | "dialogue"
    speaker: str  # "" when unknown
    text: str


_LEADING_MARKS = re.compile(r"^\s*(?:[—–\-]+\s*)+")
_LABEL = re.compile(r"^\s*([A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*(?:\s[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*){0,2})\s*[.:]\s*[—–\-]?\s+")


def normalize_name(name: str) -> str:
    name = re.sub(r"[\s.:—–\-]+$", "", name.strip())
    if name.isupper():
        name = "-".join(p.capitalize() for p in name.title().split("-"))
    return name


def french_typography(text: str) -> str:
    """Spaces before ? ! ; : and inside guillemets, single spaces, apostrophes."""
    t = text.replace("’", "'")
    # space before double punctuation, but not in "?!", "10:30" or "http://"
    t = re.sub(r"(?<=[^\s\d?!:;(])([?!;])", r" \1", t)
    t = re.sub(r"(?<=[^\s\d?!:;(])(:)(?!//)(?!\d)", r" \1", t)
    t = re.sub(r"«\s*", "« ", t)
    t = re.sub(r"\s*»", " »", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" +\n", "\n", t)
    return t.strip()


_SOURCE_LABEL = re.compile(
    r"(?:^|(?<=[.!?…»]\s))\s*([A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*(?:\s[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*){0,2})"
    r"\s*(?:\.\s*[—–\-]|:|[—–])\s",
    re.M,
)


def source_labels(source: str) -> set[str]:
    """Speaker names written as labels in the source ("MARIE :", "PAUL. —"), lowercased."""
    return {normalize_name(m.group(1)).lower() for m in _SOURCE_LABEL.finditer(source)}


def segments_from_dicts(items: list[dict]) -> list[Segment]:
    out = []
    for it in items or []:
        typ = str(it.get("type") or it.get("kind") or NARRATION).strip().lower()
        out.append(
            Segment(
                DIALOGUE if typ.startswith("dial") else NARRATION,
                str(it.get("speaker") or "").strip(),
                str(it.get("text") or ""),
            )
        )
    return out


# "… demanda Thomas. – Jusqu'à Nice." : a dash after the end of a sentence starts a new turn.
_INLINE_TURN = re.compile(r"(?<=[.!?…»])\s+[—–\-]\s+(?=[A-ZÀ-ÖØ-Þ«\d])")


_BARE_LABEL = re.compile(r"^\s*(?:.*[.!?…]\s+)?[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*(?:\s[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*){0,2}\.$")


def repair(segments: list[Segment]) -> list[Segment]:
    """Deterministic fixes for frequent small-model mistakes:
    * turns run together with inline dashes are split;
    * a segment starting in lowercase right after a reply is a speech tag
      ("répondit-elle…") that belongs to that reply."""
    out: list[Segment] = []
    for seg in segments:
        text = re.sub(r"\s+", " ", seg.text).strip()
        if not text:
            continue
        parts = _INLINE_TURN.split(text)
        # "MARIE. - Tu es là ?" : the period ends a name label, not a sentence.
        merged: list[str] = []
        for part in parts:
            if merged and _BARE_LABEL.match(merged[-1]):
                merged[-1] = merged[-1] + " - " + part
            else:
                merged.append(part)
        parts = merged
        for i, part in enumerate(parts):
            typ = seg.type if i == 0 else DIALOGUE
            spk = seg.speaker if i == 0 else ""
            body = _LEADING_MARKS.sub("", part)
            # (whatever type/speaker the model gave it: a lowercase start right after a
            # reply is the speech tag of that reply)
            if out and out[-1].type == DIALOGUE and body[:1].islower():
                out[-1] = Segment(DIALOGUE, out[-1].speaker, out[-1].text.rstrip() + " " + body)
                continue
            out.append(Segment(typ, spk, part))
    return out


_TITLE_LINE = re.compile(r"(?:^|\n)([^\n]{1,70})\n[ \t]*\n")


def split_titles(segments: list[Segment], source: str) -> list[Segment]:
    """If the source has a title line (a short line followed by a blank line, without final
    punctuation) and the model glued it to the following paragraph, split it out again."""
    titles = [m.group(1).strip() for m in _TITLE_LINE.finditer(source)]
    titles = [t for t in titles if t and t[-1] not in ".!?…:;," and not t.startswith(("—", "–", "-", "«"))]
    if not titles:
        return segments
    from .guard import content_key  # local import: guard imports nothing from here

    out: list[Segment] = []
    for seg in segments:
        text = seg.text.strip()
        for t in titles:
            n = len(t)
            head, rest = text[:n], text[n:]
            if rest.startswith((" ", "\n")) and rest.strip() and content_key(head) == content_key(t):
                out.append(Segment(NARRATION, "", head))
                text = rest.strip()
                break
        out.append(Segment(seg.type, seg.speaker, text))
    return out


def render(segments: list[Segment], source: str | None = None) -> str:
    """Narration paragraphs separated by blank lines; one line per dialogue turn:
    "Nom : texte" when the speaker is known, otherwise "— texte".

    With `source`, a speaker name is kept only if it is written as a label in the source
    text: the model may not guess speakers from speech tags or context."""
    labels = source_labels(source) if source is not None else None
    if source is not None:
        segments = split_titles(segments, source)
    blocks: list[list[str]] = []
    prev_dialogue = False
    for seg in repair(segments):
        text = re.sub(r"\s+", " ", seg.text).strip()
        if not text:
            continue
        if seg.type == DIALOGUE:
            speaker = normalize_name(seg.speaker)
            text = _LEADING_MARKS.sub("", text)
            m = _LABEL.match(text)
            if not speaker and m and labels and normalize_name(m.group(1)).lower() in labels:
                speaker = normalize_name(m.group(1))  # label left inside the text
            if speaker and labels is not None and speaker.lower() not in labels:
                speaker = ""  # invented by the model
            if speaker:
                # The model sometimes leaves the label in the text as well.
                m = _LABEL.match(text)
                if m and normalize_name(m.group(1)).lower() == speaker.lower():
                    text = text[m.end() :]
                line = f"{speaker} : {text}"
            else:
                line = f"— {text}"
            if prev_dialogue:
                blocks[-1].append(line)
            else:
                blocks.append([line])
            prev_dialogue = True
        else:
            blocks.append([text])
            prev_dialogue = False
    return french_typography("\n\n".join("\n".join(b) for b in blocks))
