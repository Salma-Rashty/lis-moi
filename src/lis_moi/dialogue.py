"""Split French text into speaker segments and sentences, keeping character offsets.

Offsets always refer to the text shown in the editor, so the sentence being spoken
can be highlighted.

Supported dialogue conventions:
  * "Marie : Bonjour" / "Marie: Bonjour" / "Personne 2 : Bonjour" (name followed by a colon);
    "Narrateur : …" lines are narration (the AI formatter writes scripts this way)
  * lines starting with —, – or - (speakers alternate on each new dash)
  * « guillemets » quotes (each new quoted paragraph is a new turn)
Speech tags inside dialogue ("…, dit-elle.") go to the narrator.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from .cleaning import DIALOGUE_LINE_RE, SPEAKER_LINE_RE

NARRATOR = None  # speaker value for narration
ANON_SPEAKERS = ("Personne 1", "Personne 2")
NARRATOR_LABELS = {"Narrateur", "Narratrice", "Narration"}

# Past-tense speech verbs: unambiguous, may be followed by any subject ("répondit le vieil homme").
_STRONG_VERBS = (
    "dit|demanda|répondit|répliqua|s'écria|s'exclama|murmura|ajouta|reprit|cria|chuchota|"
    "lança|expliqua|déclara|soupira|continua|poursuivit|interrompit|rétorqua|protesta|souffla|"
    "observa|remarqua|admit|avoua|insista|conclut|hurla|grogna|songea|pensa|questionna|proposa|"
    "annonça|affirma|objecta|s'étonna|s'inquiéta|bredouilla|balbutia|gémit|ricana"
)
# Present/imperfect or ambiguous forms ("fait la vaisselle"): need "-il"/"-elle" or a name.
_WEAK_VERBS = (
    "dis|disait|demande|demandait|répond|répondait|réplique|murmure|ajoute|reprend|crie|chuchote|"
    "fit|fait|lance|explique|soupire|pense|sourit|rit|continue"
)
_PRONOUN = r"(?:-t)?-(?:il|elle|on|ils|elles|je|tu|nous|vous)\b"
_NAME = r"\s+[A-ZÀ-ÖØ-Þ]\w*"
_DET_NOUN = r"\s+(?:le|la|les|l'|son|sa|ses|mon|ma|mes|notre|leur|un|une)\s?\w+"
# ", dit-elle." / ", répondit Paul," / "! s'écria Marie." — the tag runs to the next punctuation.
_INCISE_RE = re.compile(
    r"(?:(?<=,)|(?<=[!?]))\s+("
    rf"(?:(?i:{_STRONG_VERBS})(?:{_PRONOUN}|{_NAME}|{_DET_NOUN})"
    rf"|(?i:{_WEAK_VERBS})(?:{_PRONOUN}|{_NAME}))"
    r"[^.!?,;«»—–]*)"
    r"(?=[.,;!?]|\s*[—–]|$)"
)


@dataclass
class Segment:
    start: int
    end: int
    speaker: str | None  # None = narrator


@dataclass
class ParseResult:
    segments: list[Segment]
    speakers: list[str] = field(default_factory=list)  # in order of first appearance

    @property
    def has_dialogue(self) -> bool:
        return bool(self.speakers)


@dataclass
class Sentence:
    start: int
    end: int
    speaker: str | None


# ---------------------------------------------------------------- sentences

_ABBREVIATIONS = {
    "m", "mm", "mme", "mmes", "mlle", "mlles", "dr", "pr", "me", "st", "ste", "etc", "cf",
    "p", "pp", "vol", "chap", "n", "no", "art", "av", "bd", "ex", "fig", "env", "approx",
    "min", "max", "éd", "trad", "coll", "mr", "mrs", "ms", "jr", "sr", "vs", "id", "ibid",
}
_SENT_END_RE = re.compile(r"([.!?]+|\.\.\.)(\s*»)?(?=\s+|$)")
MAX_SENTENCE = 280


def split_sentences(text: str, start: int = 0, end: int | None = None) -> list[tuple[int, int]]:
    """Return (start, end) offsets of the sentences in text[start:end], trimmed of spaces."""
    end = len(text) if end is None else end
    spans: list[tuple[int, int]] = []
    seg_start = start
    for m in _SENT_END_RE.finditer(text, start, end):
        stop = m.end()
        if m.group(1) == ".":
            word = re.search(r"(\w+)$", text[seg_start : m.start()])
            w = word.group(1) if word else ""
            if w.lower() in _ABBREVIATIONS or (len(w) == 1 and w.isupper()):
                continue
            if re.match(r"\s*\d", text[stop:stop + 3]) and w.isdigit():
                continue  # 3.5 / numbered lists
        nxt = text[stop:end].lstrip()
        if nxt and nxt[0].islower():
            continue  # "...: oui ! dit-il" -> not a new sentence
        spans.append((seg_start, stop))
        seg_start = stop
    if seg_start < end:
        spans.append((seg_start, end))

    # Newlines are hard boundaries too.
    out: list[tuple[int, int]] = []
    for s, e in spans:
        pos = s
        for line in re.finditer(r"[^\n]+", text[s:e]):
            out.append((s + line.start(), s + line.end()))
            pos = s + line.end()
    out = [_trim(text, s, e) for s, e in out]
    out = [(s, e) for s, e in out if e > s and re.search(r"\w", text[s:e])]

    final: list[tuple[int, int]] = []
    for s, e in out:
        final.extend(_split_long(text, s, e))
    return final


def _trim(text: str, s: int, e: int) -> tuple[int, int]:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    return s, e


def _split_long(text: str, s: int, e: int) -> list[tuple[int, int]]:
    if e - s <= MAX_SENTENCE:
        return [(s, e)]
    chunk = text[s:e]
    target = len(chunk) // 2
    best = None
    for m in re.finditer(r"[;:,]\s|\s[—–]\s", chunk):
        cut = m.end()
        if best is None or abs(cut - target) < abs(best - target):
            best = cut
    if best is None or best < 20 or len(chunk) - best < 20:
        best = chunk.rfind(" ", 0, target) + 1 or target
    left = _trim(text, s, s + best)
    right = _trim(text, s + best, e)
    return _split_long(text, *left) + _split_long(text, *right)


# ---------------------------------------------------------------- dialogue parsing


def _named_speakers(text: str) -> set[str]:
    """Names used as 'Name : …' line prefixes that look like real speakers."""
    counts: Counter[str] = Counter()
    for line in text.split("\n"):
        m = SPEAKER_LINE_RE.match(line)
        if m and _norm_name(m.group("name")) not in NARRATOR_LABELS:
            counts[_norm_name(m.group("name"))] += 1
    # A single "Remarque : …" is not a script; require a repeated name or two names.
    valid = {n for n, c in counts.items() if c >= 2}
    if len(counts) >= 2 and sum(counts.values()) >= 2:
        valid |= set(counts)
    return valid


def _norm_name(name: str) -> str:
    name = name.strip()
    return name.title() if name.isupper() else name


def parse_dialogue(text: str) -> ParseResult:
    segments: list[Segment] = []
    speakers: list[str] = []
    named = _named_speakers(text)
    turn = 0  # alternation index for anonymous speakers
    in_quote_block = False  # inside « ... » spanning several lines
    prev_was_dialogue = False

    def add(s: int, e: int, spk: str | None) -> None:
        s, e = _trim(text, s, e)
        if e <= s or not re.search(r"\w", text[s:e]):
            return
        if spk is not None and spk not in speakers:
            speakers.append(spk)
        if segments and segments[-1].speaker == spk and segments[-1].end == s:
            segments[-1].end = e
        else:
            segments.append(Segment(s, e, spk))

    def add_with_incises(s: int, e: int, spk: str) -> None:
        pos = s
        for m in _INCISE_RE.finditer(text, s, e):
            add(pos, m.start(1), spk)
            add(m.start(1), m.end(1), NARRATOR)
            pos = m.end(1)
        add(pos, e, spk)

    for line_m in re.finditer(r"[^\n]*", text):
        ls, le = line_m.start(), line_m.end()
        line = text[ls:le]
        if not line.strip():
            if not in_quote_block and prev_was_dialogue:
                pass  # blank line between dialogue lines keeps alternation
            continue

        sm = SPEAKER_LINE_RE.match(line)
        if sm and _norm_name(sm.group("name")) in NARRATOR_LABELS:
            add(ls + sm.start("text"), le, NARRATOR)
            prev_was_dialogue = False
            continue
        if sm and _norm_name(sm.group("name")) in named:
            spk = _norm_name(sm.group("name"))
            add_with_incises(ls + sm.start("text"), le, spk)
            prev_was_dialogue = True
            continue

        dm = DIALOGUE_LINE_RE.match(line)
        if dm:
            if not prev_was_dialogue:
                turn = 0
            spk = ANON_SPEAKERS[turn % 2]
            turn += 1
            body_start = ls + dm.end()
            # A dash line may itself contain « » or close a quote block.
            line_text = text[body_start:le]
            add_with_incises(body_start, le, spk)
            if "»" in line_text and line_text.count("»") > line_text.count("«"):
                in_quote_block = False
            prev_was_dialogue = True
            continue

        # Guillemets inside a narration paragraph.
        if "«" in line or in_quote_block:
            spk = ANON_SPEAKERS[turn % 2] if prev_was_dialogue else ANON_SPEAKERS[0]
            if not prev_was_dialogue:
                turn = 0
            turn += 1
            pos = ls
            had_quote = False
            i = ls
            if in_quote_block:
                close = text.find("»", ls, le)
                q_end = close if close != -1 else le
                add_with_incises(ls, q_end, spk)
                had_quote = True
                if close == -1:
                    prev_was_dialogue = True
                    continue
                in_quote_block = False
                pos = i = close + 1
            while True:
                op = text.find("«", i, le)
                if op == -1:
                    break
                cl = text.find("»", op, le)
                q_end = cl if cl != -1 else le
                inner = text[op + 1 : q_end]
                if _is_spoken_quote(inner) or cl == -1:
                    add(pos, op, NARRATOR)
                    add_with_incises(op + 1, q_end, spk)
                    had_quote = True
                    pos = q_end + 1 if cl != -1 else le
                if cl == -1:
                    in_quote_block = True
                    break
                i = cl + 1
            add(pos, le, NARRATOR)
            if not had_quote:
                turn -= 1
            prev_was_dialogue = had_quote
            continue

        add(ls, le, NARRATOR)
        prev_was_dialogue = False

    return ParseResult(segments=segments, speakers=speakers)


def _is_spoken_quote(inner: str) -> bool:
    """« liberté » is a quoted word, « Viens ici ! » is speech."""
    words = inner.split()
    return len(words) >= 3 or bool(re.search(r"[.!?]\s*$", inner.strip()))


def narrator_segments(text: str) -> ParseResult:
    s, e = _trim(text, 0, len(text))
    return ParseResult(segments=[Segment(s, e, NARRATOR)] if e > s else [], speakers=[])


def sentences_for(text: str, parsed: ParseResult) -> list[Sentence]:
    out: list[Sentence] = []
    for seg in parsed.segments:
        for s, e in split_sentences(text, seg.start, seg.end):
            out.append(Sentence(s, e, seg.speaker))
    return out


def speakable(text: str) -> str:
    """Text to send to the TTS engine for one sentence: drop dialogue marks and guillemets."""
    t = re.sub(r"^[\s—–\-]+", "", text)
    t = t.replace("«", "").replace("»", "")
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^[,;:]\s*", "", t)
    return t
