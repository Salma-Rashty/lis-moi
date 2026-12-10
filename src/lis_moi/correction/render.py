"""Turn labelled pieces into a script the dialogue parser reads directly:

    Le téléphone sonna trois fois avant que Claire ne décroche.

    Claire : Allô ? C'est toi, Julien ?
    Julien : Oui, c'est moi.
    répondit-il.

One line per turn. SpeakerNames checks the names the model gives against the people named
in the text: a name it made up becomes "Personne N"."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .prompt import ANONYMOUS, NARRATOR


@dataclass
class Segment:
    speaker: str  # NARRATOR, a name, or "Personne N"
    text: str
    new_paragraph: bool = False  # a blank line before it in the source

    @property
    def narration(self) -> bool:
        return self.speaker == NARRATOR


_NAME_WORD = r"[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*"
# A label at the start of a script line (what render produces)
SCRIPT_LABEL = re.compile(
    rf"^[ \t]*({_NAME_WORD}(?:[ \t]{_NAME_WORD}){{0,2}}(?:[ \t]\d{{1,2}})?)[ \t]?:[ \t]+", re.M
)
_ANON = re.compile(r"^\s*(?:personne|personnage|inconnu|interlocuteur|locuteur|speaker)\s*(\d{1,2})?\s*$", re.I)
_NARRATOR_NAMES = {"", "narrateur", "narratrice", "narration", "récit", "recit", "narrator", "voix off"}
# Words that are not names by themselves ("Madame Girard" is checked on "Girard").
_TITLES = {
    "madame", "monsieur", "mademoiselle", "mme", "mlle", "m", "mr", "docteur", "dr", "maître",
    "maitre", "professeur", "le", "la", "les", "de", "du", "des", "l", "d",
}


def normalize_name(name: str) -> str:
    name = re.sub(r"[\s.:—–\-]+$", "", name.strip())
    if name.isupper():
        name = "-".join(p.capitalize() for p in name.title().split("-"))
    return name[:1].upper() + name[1:]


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


def _fold(word: str) -> str:
    w = unicodedata.normalize("NFD", word.lower())
    return "".join(c for c in w if not unicodedata.combining(c))


class SpeakerNames:
    """Decides the label of each turn, consistently over the whole text.

    Accepted: "Narrateur", "Personne N", and names made of the `people` found in the text
    (units.name_candidates: "Léa", "Girard" → "Madame Girard"), not any word of it ("L'odeur").
    Anything else is an invented name: it gets the next free "Personne N", the same one every
    time it comes back."""

    TITLES = _TITLES

    def __init__(self, people: list[str] | tuple[str, ...]) -> None:
        self.words = {_fold(w) for p in people for w in re.findall(r"[^\W\d_]+", p)}
        self.known: set[str] = set()
        self.replaced: dict[str, str] = {}

    def _next_anonymous(self) -> str:
        used = set()
        for k in self.known:
            m = re.fullmatch(rf"{ANONYMOUS} (\d+)", k)
            if m:
                used.add(int(m.group(1)))
        n = 1
        while n in used:
            n += 1
        return f"{ANONYMOUS} {n}"

    def label(self, raw: str) -> str:
        raw = re.sub(r"\s+", " ", raw).strip()
        if raw.lower() in _NARRATOR_NAMES:
            return NARRATOR
        m = _ANON.match(raw)
        if m and m.group(1):
            # The model's own number, kept unless an invented name already took it.
            key = f"#{int(m.group(1))}"
            if key not in self.replaced:
                name = f"{ANONYMOUS} {int(m.group(1))}"
                taken = name in self.replaced.values()
                self.replaced[key] = self._next_anonymous() if taken else name
                self.known.add(self.replaced[key])
            return self.replaced[key]
        name = normalize_name(raw) if not m else "?"
        if name in self.known:
            return name
        if self._is_real_name(name):
            self.known.add(name)
            return name
        if name not in self.replaced:
            self.replaced[name] = self._next_anonymous()
            self.known.add(self.replaced[name])
        return self.replaced[name]

    def _is_real_name(self, name: str) -> bool:
        if not re.fullmatch(rf"{_NAME_WORD}(?: {_NAME_WORD}){{0,2}}", name):
            return False  # the parser reads capitalized labels of 1 to 3 words
        significant = [p for p in re.findall(r"[^\W\d_]+", name) if _fold(p) not in _TITLES]
        return bool(significant) and all(_fold(p) in self.words for p in significant)


def _is_tag(seg: Segment, prev: Segment | None) -> bool:
    """A speech tag ("répondit-il.") right after a reply: it belongs with the dialogue."""
    return seg.narration and prev is not None and not prev.narration and seg.text[:1].islower()


def render(segments: list[Segment]) -> str:
    """One line per turn, "Label : texte"; narration as plain lines (the parser gives them to
    the narrator voice). Narration paragraphs are separated from each other and from dialogue
    by a blank line; speech tags stay with the dialogue."""
    lines: list[str] = []
    prev_block = None
    prev: Segment | None = None
    for seg in segments:
        block = "dialogue" if (not seg.narration or _is_tag(seg, prev)) else "narration"
        if lines and (block == "narration" or prev_block == "narration" or seg.new_paragraph):
            lines.append("")
        text = french_typography(seg.text)
        lines.append(text if seg.narration else f"{seg.speaker} : {text}")
        prev_block, prev = block, seg
    return "\n".join(lines)


def script_speakers(script: str) -> list[str]:
    """Speakers (not the narrator) in order of first appearance."""
    seen: list[str] = []
    for m in SCRIPT_LABEL.finditer(script):
        name = m.group(1)
        if name != NARRATOR and name not in seen:
            seen.append(name)
    return seen


def strip_labels(script: str) -> str:
    """The script's text without its "Label : " prefixes (for comparing words)."""
    return SCRIPT_LABEL.sub("", script)
