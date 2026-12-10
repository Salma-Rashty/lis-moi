"""Turn a raw text into a dialogue script, one "Nom : texte" line per turn.

A text that already names its speakers is only laid out again (script.py), without AI.
Otherwise it is cut into pieces (units.py), an engine says who says each piece, fixed rules
correct the labels, and the lines are written from the source's words: the engine never
writes text, so only junk is removed and misread characters inside words are repaired."""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from ..cleaning import clean_text
from . import guard
from .engines import Engine
from .prompt import ANONYMOUS, IGNORE, NARRATOR, user_message
from .render import _TITLES, Segment, SpeakerNames, _fold, normalize_name, render, script_speakers
from .script import format_script
from .units import Unit, addresses_someone, is_answer, name_candidates, numbered, split_units

MAX_CHARS = 1100  # text per request (≈ 300–350 tokens of French, plus the numbers)
CONTEXT_UNITS = 4  # pieces of the previous chunk shown, with their speakers
MIN_COVERAGE = 0.8  # share of pieces the engine must label, or the answer is refused
NO_AI = "aucun : les noms sont déjà dans le texte"


@dataclass
class ChunkReport:
    index: int
    accepted: bool  # False: the AI failed and fixed rules labelled the chunk
    coverage: float  # share of pieces the engine labelled
    reason: str = ""
    seconds: float = 0.0


@dataclass
class CorrectionResult:
    text: str
    engine: str
    chunks: list[ChunkReport] = field(default_factory=list)
    seconds: float = 0.0
    cancelled: bool = False
    removed: list[str] = field(default_factory=list)  # pieces dropped as page headers etc.

    @property
    def rejected(self) -> list[ChunkReport]:
        return [c for c in self.chunks if not c.accepted]

    @property
    def speakers(self) -> list[str]:
        return script_speakers(self.text)


def make_chunks(units: list[Unit], max_chars: int = MAX_CHARS) -> list[list[int]]:
    """Unit indices per request, cut at a line start when possible."""
    chunks: list[list[int]] = []
    cur: list[int] = []
    size = 0
    for i, u in enumerate(units):
        if cur and size + len(u.text) > max_chars:
            # go back to the last line start in the second half of the chunk
            cut = next((k for k in range(len(cur) - 1, len(cur) // 2, -1) if units[cur[k]].new_line), len(cur))
            chunks.append(cur[:cut])
            cur = cur[cut:]
            size = sum(len(units[k].text) for k in cur)
        cur.append(i)
        size += len(u.text) + 1
    if cur:
        chunks.append(cur)
    return chunks


def _renumber(speakers: list) -> None:
    """Personne 1, 2, … in order of first appearance (labels the rules dropped leave gaps)."""
    order: dict[str, str] = {}
    for s in speakers:
        if s and re.fullmatch(rf"{ANONYMOUS} \d+", s) and s not in order:
            order[s] = f"{ANONYMOUS} {len(order) + 1}"
    for i, s in enumerate(speakers):
        if s in order:
            speakers[i] = order[s]


_JUNK_PIECE = re.compile(r"^[\W\d_]*$|.*\d")


def _may_ignore(u: Unit) -> bool:
    """'Ignorer' is only allowed on what looks like a header or page number."""
    words = u.text.split()
    letters = re.sub(r"[^\w]", "", u.text)
    return len(words) <= 8 and not u.dash and not u.tag and (bool(_JUNK_PIECE.match(u.text)) or letters.isupper())


class Corrector:
    """`engine` labels every chunk. `backup` (optional, created lazily by a factory) gets a
    chance on chunks the main engine failed, before the fixed rules take over."""

    def __init__(
        self,
        engine: Engine,
        min_coverage: float = MIN_COVERAGE,
        max_chars: int | None = None,
        backup: Callable[[], Engine] | None = None,
    ):
        self.engine = engine
        self.min_coverage = min_coverage
        self.max_chars = max_chars or MAX_CHARS
        self._backup_factory = backup
        self._backup: Engine | None = None
        self.backup_used = 0

    # ------------------------------------------------------------------ main

    def correct(
        self,
        text: str,
        progress: Callable[[int, int], None] | None = None,
        stop: threading.Event | None = None,
    ) -> CorrectionResult:
        t0 = time.time()
        formatted = format_script(text)
        if formatted is not None:  # the speakers are named in the text: no AI, no guessing
            script, removed = formatted
            return CorrectionResult(script, NO_AI, [], time.time() - t0, False, removed)
        units = split_units(text)
        # Safety net for the cutting itself: every word of the source must be in a piece.
        check = guard.check(text, " ".join(u.text for u in units), drop_junk=True)
        if not check.ok and units:
            report = ChunkReport(0, False, 0.0, f"découpage impossible ({check.reason})")
            return CorrectionResult(clean_text(text), self.engine.label, [report], time.time() - t0)

        self.candidates = name_candidates(units)
        names = SpeakerNames(self.candidates)
        speakers: list[str | None] = [None] * len(units)  # None = ignored piece
        reports: list[ChunkReport] = []
        cancelled = False
        chunks = make_chunks(units, self.max_chars)
        for index, idx in enumerate(chunks):
            t = time.time()
            if stop is not None and stop.is_set():
                cancelled = True
                labels, ok, coverage, reason = self._rules(units, idx, speakers), False, 0.0, "annulé"
            else:
                labels, ok, coverage, reason = self._label_chunk(units, idx, speakers)
                if labels is None:
                    labels = self._rules(units, idx, speakers)
            carry = None  # a name the rules took off a narration piece (the model slipped by one)
            for i, spk in zip(idx, labels):
                speakers[i] = self._fix(units, i, spk, speakers, names, carry)
                person = normalize_name(spk)
                slipped = speakers[i] == NARRATOR and units[i].narrative and names._is_real_name(person)
                carry = person if slipped else None
            self._fix_tag_speakers(units, speakers, idx, names)
            self._fix_addressees(units, speakers, idx, names)
            self._alternate(units, speakers, idx, names)
            reports.append(ChunkReport(index, ok, coverage, reason, time.time() - t))
            if progress:
                progress(index + 1, len(chunks))

        _renumber(speakers)
        removed = [u.text for u, s in zip(units, speakers) if s is None]
        script = render(self._segments(units, speakers, range(len(units))))
        return CorrectionResult(script, self.engine.label, reports, time.time() - t0, cancelled, removed)

    # ------------------------------------------------------------------ engine

    def _context(self, units: list[Unit], idx: list[int], speakers: list) -> str:
        before = [i for i in range(idx[0]) if speakers[i]][-CONTEXT_UNITS:]
        return "\n".join(f"{speakers[i]} : {units[i].text}" for i in before)

    def _label_chunk(self, units, idx, speakers) -> tuple[list[str] | None, bool, float, str]:
        chunk = [units[i] for i in idx]
        text = numbered(chunk)
        context = self._context(units, idx, speakers)
        first_reason, coverage = "", 0.0
        for engine, retry in ((self.engine, False), (self.engine, True), ("backup", False)):
            if engine == "backup":
                engine = self._get_backup()
                if engine is None:
                    break
            try:
                message = user_message(text, len(chunk), context, retry, self.candidates)
                items = engine.assign(message, len(chunk))
            except Exception as e:  # noqa: BLE001 - any engine failure: next attempt
                first_reason = first_reason or f"erreur : {e}"
                continue
            got: dict[int, str] = {}
            for it in items or []:
                try:
                    n = int(it.get("n"))
                except (TypeError, ValueError, AttributeError):
                    continue
                if 1 <= n <= len(chunk) and n not in got:
                    got[n] = str(it.get("speaker") or "").strip()
            coverage = len(got) / len(chunk)
            if coverage < self.min_coverage:
                first_reason = first_reason or f"réponse incomplète ({len(got)}/{len(chunk)} morceaux)"
                continue
            if engine is self._backup:
                self.backup_used += 1
            # a piece the engine skipped: same speaker as the one before it
            labels, last = [], NARRATOR
            for n in range(1, len(chunk) + 1):
                last = got.get(n, last)
                labels.append(last)
            return labels, True, coverage, ""
        return None, False, coverage, first_reason or "aucune réponse"

    def _get_backup(self) -> Engine | None:
        if self._backup is None and self._backup_factory is not None:
            try:
                self._backup = self._backup_factory()
            except Exception:  # noqa: BLE001
                self._backup_factory = None
        return self._backup

    # ------------------------------------------------------------------ fixed rules

    @staticmethod
    def _rules(units: list[Unit], idx: list[int], speakers: list) -> list[str]:
        """Labels without AI: a dash or « » starts a reply, the rest of its line continues
        it, replies alternate between two people; tags and plain text are narration."""
        out: list[str] = []
        prev = speakers[idx[0] - 1] if idx[0] > 0 else None
        talkers = [s for s in speakers[: idx[0]] if s not in (None, NARRATOR)]
        last = talkers[-1] if talkers else None
        for i in idx:
            u = units[i]
            if u.tag:
                lab = NARRATOR
            elif u.dash or u.quoted:
                if not u.new_line and prev not in (None, NARRATOR):
                    lab = prev
                else:
                    lab = f"{ANONYMOUS} 2" if last == f"{ANONYMOUS} 1" else f"{ANONYMOUS} 1"
            elif not u.new_line and prev not in (None, NARRATOR):
                lab = prev  # the rest of the reply on the same line
            else:
                lab = NARRATOR
            out.append(lab)
            prev = lab
            if lab != NARRATOR:
                last = lab
        return out

    @staticmethod
    def _fix(
        units: list[Unit], i: int, raw: str, speakers: list, names: SpeakerNames, carry: str | None = None
    ) -> str | None:
        """The engine's label for piece i, corrected by fixed rules. `carry`: a name the rules
        just took off the narration piece before; if this piece is speech the model called
        narration, the labels slipped by one and the name is this piece's."""
        u = units[i]
        if u.tag:
            return NARRATOR  # "demanda Thomas." is always the narrator
        if raw.strip().lower() == IGNORE.lower():
            return None if _may_ignore(u) else NARRATOR
        if u.cont:
            k = i - 1
            while k >= 0 and units[k].tag:
                k -= 1
            if k >= 0 and speakers[k] not in (None, NARRATOR):
                return speakers[k]  # the same reply, after "dit Camille,"
        spk = names.label(raw)
        prev = speakers[i - 1] if i > 0 else None
        if (
            u.laid_out and not u.new_line and not u.dash and prev not in (None, NARRATOR)
            and not units[i - 1].tag and spk not in (NARRATOR, prev)
        ):
            # Text laid out on lines: the speaker doesn't change in the middle of a line.
            return prev
        exclaims = u.text.rstrip(" »").endswith(("?", "!", "?!", "…?"))
        if spk != NARRATOR and u.narrative and not (u.dash or u.reply or u.quoted):
            return NARRATOR  # "Elle posa la bouilloire…": third-person past is narration
        talkers = [s for s in speakers[:i] if s not in (None, NARRATOR)]
        if u.dash and spk != NARRATOR and talkers and spk == talkers[-1]:
            # Each new dash is a new speaker: if the reply just before it (speech tags aside)
            # is by the same person, it is the other one's turn.
            k = i - 1
            while k >= 0 and (units[k].tag or speakers[k] is None):
                k -= 1
            if k >= 0 and speakers[k] == spk:
                return Corrector._other(spk, talkers, names)
        after_reply = i > 0 and prev not in (None, NARRATOR) and not u.new_paragraph
        if (
            after_reply and is_answer(u.text) and units[i - 1].text.rstrip(" »").endswith("?")
            and spk in (prev, NARRATOR)
        ):
            return Corrector._other(prev, talkers, names)  # nobody answers their own question
        speech = u.dash or u.reply or u.quoted or exclaims or addresses_someone(u.text)
        if spk == NARRATOR and carry and speech and not u.narrative and not Corrector._names(carry, u.text, names):
            return names.label(carry)
        if spk == NARRATOR and talkers and not u.narrative and not u.new_paragraph and addresses_someone(u.text):
            # "On appelle ton frère.", "Ça vous fait six euros." in a conversation: narration
            # doesn't say tu or vous. After a reply it is the other person's turn.
            return Corrector._other(prev, talkers, names) if after_reply else Corrector._other(talkers[-1], talkers, names)
        if spk == NARRATOR and (u.dash or u.reply or u.quoted or exclaims):
            # A dash or « … » line is speech: same person if it continues the line,
            # otherwise the other person of the conversation.
            recent = [s for s in speakers[:i] if s not in (None, NARRATOR)]
            if not u.new_line and recent and speakers[i - 1] == recent[-1]:
                return recent[-1]
            others = [s for s in reversed(recent) if not recent or s != recent[-1]]
            return others[0] if others else names.label(f"{ANONYMOUS} {2 if recent else 1}")
        return spk

    @staticmethod
    def _names(person: str, text: str, names: SpeakerNames) -> bool:
        """Does `text` call `person` by name (then it is said to them, not by them)?"""
        words = {_fold(w) for w in re.findall(r"[^\W\d_]+", text)}
        own = [w for w in re.findall(r"[^\W\d_]+", person) if _fold(w) not in names.TITLES]
        return bool(own) and all(_fold(w) in words for w in own)

    @staticmethod
    def _other(current: str, talkers: list[str], names: SpeakerNames) -> str:
        """The other person in the conversation: the last one who spoke before `current`."""
        for s in reversed(talkers):
            if s != current:
                return s
        n = 1
        while f"{ANONYMOUS} {n}" in talkers or f"{ANONYMOUS} {n}" == current:
            n += 1
        return names.label(f"{ANONYMOUS} {n}")

    _TAG_NAME = re.compile(
        r"^\S+\s+((?:(?:" + "|".join(sorted(_TITLES)) + r")\s+)?[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*"
        r"(?:\s[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*)?)\s*[.,;!?…]*$",
        re.I,
    )

    @staticmethod
    def _tag_name(tag: str, names: SpeakerNames) -> str | None:
        """'répondit Thomas,' -> 'Thomas' (a name from the text), else None."""
        m = Corrector._TAG_NAME.match(tag.strip())
        if not m or not re.search(r"[A-ZÀ-ÖØ-Þ]", m.group(1)):
            return None
        name = normalize_name(m.group(1))
        return name if names._is_real_name(name) else None

    @staticmethod
    def _fix_tag_speakers(units: list[Unit], speakers: list, idx: list[int], names: SpeakerNames) -> None:
        """A tag that names the speaker ("répondit Thomas,") settles who said the reply around
        it: the pieces of that reply before the tag and its continuation after it."""
        for t in idx:
            if not units[t].tag:
                continue
            name = Corrector._tag_name(units[t].text, names)
            if name is None:
                continue
            names.known.add(name)
            reply = []
            k = t - 1
            while k >= 0 and not units[k].tag and speakers[k] not in (None, NARRATOR):
                reply.append(k)
                if units[k].new_line or units[k].dash:
                    break  # the start of the reply
                k -= 1
            k = t + 1
            while k < len(units) and units[k].cont:
                reply.append(k)
                k += 1
            for k in reply:
                speakers[k] = name

    @staticmethod
    def _fix_addressees(units: list[Unit], speakers: list, idx: list[int], names: SpeakerNames) -> None:
        """Nobody calls themselves by name: a reply that names its own speaker ("Bonjour,
        madame Girard !" given to Girard) is said TO that person, so it goes to the nearest
        other speaker of the conversation (as the engine labelled them: an engine that gives
        each reply to the person spoken to is set right this way)."""
        turns: list[tuple[str, list[int]]] = []  # (speaker, piece indices) of each reply
        for i in idx:
            spk = speakers[i]
            if spk in (None, NARRATOR):
                continue
            if turns and turns[-1][0] == spk and turns[-1][1][-1] == i - 1:
                turns[-1][1].append(i)
            else:
                turns.append((spk, [i]))
        before = [s for s in speakers[: idx[0]] if s not in (None, NARRATOR)]
        labelled = before + [s for s, _ in turns]  # speakers as labelled, before any change
        for t, (spk, pieces) in enumerate(turns):
            if spk.startswith(ANONYMOUS):
                continue
            words = {_fold(w) for i in pieces for w in re.findall(r"[^\W\d_]+", units[i].text)}
            own = [w for w in re.findall(r"[^\W\d_]+", spk) if _fold(w) not in names.TITLES]
            if not own or not all(_fold(w) in words for w in own):
                continue
            here = len(before) + t
            nearest = sorted(range(len(labelled)), key=lambda k: (abs(k - here), k > here))
            new = next((labelled[k] for k in nearest if labelled[k] != spk), None) or names.label(ANONYMOUS)
            for i in pieces:
                speakers[i] = new

    @staticmethod
    def _alternate(units: list[Unit], speakers: list, idx: list[int], names: SpeakerNames) -> None:
        """Each new dash is a new speaker. Run after the other fixes, which can leave two dash
        replies in a row to one person: the second goes to the other one, unless a tag names
        its speaker ("répondit Thomas")."""
        for i in idx:
            u, spk = units[i], speakers[i]
            if not u.dash or spk in (None, NARRATOR):
                continue
            k = i - 1
            while k >= 0 and (units[k].tag or speakers[k] is None):
                k -= 1
            if k < 0 or speakers[k] != spk:
                continue
            line = [i]  # the reply: this piece and the rest of its line
            j = i + 1
            while j < len(units) and not units[j].new_line and not units[j].dash:
                line.append(j)
                j += 1
            if any(units[j].tag and Corrector._tag_name(units[j].text, names) for j in line):
                continue
            talkers = [s for s in speakers[:i] if s not in (None, NARRATOR)]
            new = Corrector._other(spk, talkers, names)
            for j in line:
                if speakers[j] == spk:
                    speakers[j] = new

    @staticmethod
    def _segments(units: list[Unit], speakers: list, idx) -> list[Segment]:
        """Consecutive pieces of one reply make one turn; narration keeps its lines."""
        segs: list[Segment] = []
        prev_spk = None
        for i in idx:
            spk = speakers[i]
            if spk is None:
                continue
            u = units[i]
            text = u.text
            if u.quoted and spk != NARRATOR:
                text = text.strip()[1:].replace("»", "", 1).strip() if text.count("«") == 1 else text
            same = segs and spk == prev_spk and (spk != NARRATOR or not (u.new_line or u.new_paragraph))
            if same:
                segs[-1] = Segment(spk, segs[-1].text + " " + text, segs[-1].new_paragraph)
            else:
                segs.append(Segment(spk, text, u.new_paragraph))
            prev_spk = spk
        return segs

    def close(self) -> None:
        for e in (self.engine, self._backup):
            if e is not None:
                e.close()


__all__ = ["NO_AI", "ChunkReport", "CorrectionResult", "Corrector", "make_chunks"]
