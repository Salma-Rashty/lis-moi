"""Cut a text into small numbered pieces ("units") that the model only has to label.

A unit is a sentence, a speech tag ("demanda Thomas."), or a title line. The model never
writes text: it says who says each unit, so the words cannot be changed. What is cleaned
here, without the model:
  * broken line breaks (lines are re-joined inside a sentence);
  * page numbers and stray symbols between sentences;
  * OCR characters inside words: "vieiIle" → "vieille", "contr0leur" → "controleur".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..dialogue import _INCISE_RE, split_sentences

_DASH = re.compile(r"^\s*[—–\-]+\s*")
_NAME = r"[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*(?:\s[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’\-]*){0,2}"
# "MARIE. — …", "PAUL : …", "Marie – …" at the start of a line
_LINE_LABEL = re.compile(rf"^\s*({_NAME})\s*(?:\.\s*[—–\-]|:|[—–])\s+(?=\S)")
_TERMINAL = ".!?…»:;"


@dataclass
class Unit:
    text: str
    dash: bool = False  # starts with a dialogue dash in the source
    reply: bool = False  # in a dash line, before any speech tag: always speech
    quoted: bool = False  # « … » around the whole unit: speech
    tag: bool = False  # a speech tag cut out of a reply ("répondit-elle."): always narration
    label: str = ""  # speaker written as a label in the source ("MARIE. —", "Paul :")
    new_line: bool = False  # starts a line in the source
    new_paragraph: bool = False  # a blank line before it in the source
    laid_out: bool = False  # its paragraph is laid out on several lines (one per turn, often)
    narrative: bool = False  # "Marc entra…", "Elle soupira." : third-person past, narration
    cont: bool = False  # "…, dit Camille, il y avait…": the reply goes on after a tag


def fix_ocr_chars(text: str) -> str:
    """Characters misread inside a lowercase word: I/1/| → l, 0 → o."""
    lower = "a-zà-öø-ÿœæ"
    text = re.sub(rf"(?<=[{lower}])[I1|](?=[{lower}])", "l", text)
    text = re.sub(rf"(?<=[{lower}])[I1|]{{2}}(?=[{lower}])", "ll", text)
    text = re.sub(rf"(?<=[{lower}])0(?=[{lower}])", "o", text)
    text = re.sub(rf"(?<=-)[I|](?=[{lower}])", "l", text)  # "dit-eIle"
    text = re.sub(rf"(?<=-e)I(?=[{lower}])", "l", text)
    return text


# Junk between sentences: a page number or a stray symbol on its own.
_JUNK_BETWEEN = re.compile(r"(?:(?<=^)|(?<=[.!?…»]\s))\s*(?:\d{1,4}|[|~■•*_=#^]+)\s+(?=[A-ZÀ-ÖØ-Þ«—–\-])")
_JUNK_END = re.compile(r"(?<=[.!?…»])\s+(?:\d{1,4}|[|~■•*_=#^]+)\s*$")
_STRAY = re.compile(r"(?<=\s)[|~■•^]+(?=\s)")


def remove_junk(text: str) -> str:
    text = _STRAY.sub(" ", text)
    text = _JUNK_BETWEEN.sub("", text)
    text = _JUNK_END.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _is_junk_line(line: str) -> bool:
    s = line.strip()
    return not re.search(r"[^\W\d_]", s) or bool(re.fullmatch(r"(?:page|p\.)\s*\d+(?:\s*/\s*\d+)?", s, re.I))


def _join_lines(paragraph: str) -> str:
    """Keep the line breaks that separate sentences, titles or turns; join the others."""
    lines = [l.strip() for l in paragraph.split("\n") if l.strip() and not _is_junk_line(l)]
    out = ""
    for line in lines:
        if not out:
            out = line
            continue
        prev = out.rstrip()
        if prev.endswith(("-", "—", "–")) and not prev.endswith(" -") and re.search(r"\w-$", prev):
            out = prev[:-1] + line  # a word cut at the end of a line ("voy-" "age")
            continue
        if re.search(r"\s[—–\-]$", prev):
            # "rouge. -" / "Vous allez loin ?": the dash belongs to the next line
            out = prev[:-1].rstrip() + "\n- " + line
            continue
        breaks = (
            prev[-1] in _TERMINAL
            or _DASH.match(line) is not None
            or line.startswith("«")
            or (line[:1].isupper() and len(prev.split("\n")[-1]) <= 70 and prev[-1] not in ",")
        )
        out = prev + ("\n" if breaks else " ") + line
    return out


def _labels(text: str) -> set[str]:
    """Line labels that look like a script: one used twice, or two different ones."""
    from collections import Counter

    from .render import normalize_name

    counts = Counter(
        normalize_name(m.group(1))
        for line in text.split("\n")
        if (m := _LINE_LABEL.match(line))
        and not m.group(1).lower().startswith(("chapitre", "acte", "scène", "scene", "partie"))
    )
    if len(counts) >= 2:
        return set(counts)
    return {n for n, c in counts.items() if c >= 2}


def split_units(text: str) -> list[Unit]:
    text = fix_ocr_chars(text.replace("\r\n", "\n"))
    valid_labels = _labels(text)
    units: list[Unit] = []
    for p_index, para in enumerate(re.split(r"\n[ \t]*\n", text)):
        joined = remove_junk_lines(_join_lines(para))
        laid_out = joined.count("\n") >= 1
        first_in_para = True
        for line in joined.split("\n"):
            line = remove_junk(line)
            if not line:
                continue
            first_in_line = True
            label = ""
            m = _LINE_LABEL.match(line)
            if m:
                from .render import normalize_name

                if normalize_name(m.group(1)) in valid_labels:
                    label, line = normalize_name(m.group(1)), line[m.end() :]
            in_reply = False  # inside "— …" until the first speech tag of the line
            for piece in _pieces(line, laid_out):
                for u in _split_tags(piece):
                    if not u.tag:
                        u.label = label
                    if u.dash:
                        in_reply = True  # a dash starts a reply, even in mid-line
                    if u.tag:
                        in_reply = False
                    u.reply = (in_reply or u.cont) and not u.tag
                    if u.cont:
                        in_reply = True
                    u.laid_out = laid_out
                    u.narrative = not u.tag and is_narrative(u.text)
                    u.new_line = first_in_line
                    u.new_paragraph = first_in_para and p_index > 0
                    first_in_line = first_in_para = False
                    units.append(u)
    return units


def _pieces(line: str, laid_out: bool) -> list[str]:
    """Sentences; on a text laid out line by line, the whole line (a line is usually one
    turn), cut only where a new dash starts a reply."""
    sentences = [line[s:e] for s, e in split_sentences(line)]
    if not laid_out:
        return sentences
    out: list[str] = []
    for sent in sentences:
        if out and not _DASH.match(sent):
            out[-1] += " " + sent
        else:
            out.append(sent)
    return out


# Third-person past narration at the start of a sentence: "Marc entra", "Elle posa",
# "Ils s'assirent". Present-tense look-alikes ("il dit", "il faut") are left out.
_SUBJECT = (
    r"(?:[Ii]ls?|[Ee]lles?|[Oo]n|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+"
    r"|(?:[Ll]e|[Ll]a|[Ll]es|[Ll]'|[Uu]n|[Uu]ne|[Ss]on|[Ss]a|[Ss]es|[Mm]on|[Mm]a)\s?[a-zà-öø-ÿ]+)"
)
_CLITICS = r"(?:(?:ne|n'|se|s'|me|m'|te|t'|lui|leur|la|le|les|l'|en|y)\s*)*"
_OPENING = r"(?:[^,.!?;:]{1,30},\s*)?"  # "Ce matin-là, " / "Le lendemain, "
_PAST = re.compile(
    rf"^{_OPENING}({_SUBJECT})\s+{_CLITICS}([a-zà-öø-ÿ]{{2,}}(?:a|èrent|irent|urent|it|int|ut))\b"
)
_PRESENT_LOOKALIKES = {
    "a", "va", "dit", "fait", "sait", "suit", "vit", "peut", "veut", "faut", "doit", "croit",
    "voit", "lit", "rit", "écrit", "met", "prend", "sera", "aura", "fera", "ira", "pourra",
    "viendra", "voudra", "faudra", "devra", "verra", "saura", "est", "était", "pleut", "plaît",
    "plait", "suffit", "s'agit", "agit", "part", "sort", "court", "ira", "finira", "partira",
}
_NOT_SUBJECTS = {"Tu", "Je", "Nous", "Vous", "Ça", "Ce", "Cela", "Oui", "Non", "Merci", "Bonjour", "Allô"}


def is_narrative(text: str) -> bool:
    m = _PAST.match(text.strip())
    if not m or m.group(1) in _NOT_SUBJECTS or text.rstrip(" »").endswith(("?", "!")):
        return False
    verb = m.group(2).lower()
    # future tense looks like the past of -rer verbs: "viendra", "parlera" are not narration
    return verb not in _PRESENT_LOOKALIKES and not verb.endswith(("era", "dra", "rra"))


def remove_junk_lines(text: str) -> str:
    return "\n".join(l for l in text.split("\n") if l.strip() and not _is_junk_line(l))


def _split_tags(sentence: str) -> list[Unit]:
    """'Vous allez loin ? demanda Thomas.' → reply, tag. A dash or « marks speech."""
    dash = _DASH.match(sentence) is not None
    body = _DASH.sub("", sentence) if dash else sentence
    out: list[Unit] = []
    pos = 0
    for m in _INCISE_RE.finditer(body):
        before = body[pos : m.start(1)].strip()
        if before:
            out.append(Unit(before))
        out.append(Unit(m.group(1).strip() + _trailing_punct(body, m.end(1)), tag=True))
        pos = m.end(1)
        while pos < len(body) and body[pos] in ".,;!?… ":
            pos += 1
    rest = body[pos:].strip()
    if rest:
        out.append(Unit(rest))
    if not out:
        return []
    speech = [u for u in out if not u.tag]
    for k, u in enumerate(speech):
        # The dash opens the reply; what follows a tag in the same sentence continues it.
        u.dash = dash and k == 0
        u.cont = k > 0 and (out.index(u) > 0 and out[out.index(u) - 1].tag) and u.text[:1].islower()
        if u.text.startswith("«") and u.text.rstrip(" .,!?…").endswith("»") and u.text.count("«") == 1:
            u.quoted = True
    return out


def _trailing_punct(body: str, end: int) -> str:
    m = re.match(r"\s*([.,;!?…]+)", body[end:])
    return m.group(1) if m else ""


def numbered(units: list[Unit], offset: int = 1) -> str:
    """Units as the model sees them: numbered, on the source's lines and paragraphs."""
    out = ""
    for i, u in enumerate(units, offset):
        sep = "\n\n" if u.new_paragraph else "\n" if u.new_line else " "
        mark = f"{u.label.upper()} : " if u.label and u.new_line else "— " if u.dash else ""
        out += ("" if not out else sep) + f"[{i}] {mark}{u.text}"
    return out


_NOT_NAMES = {
    "le", "la", "les", "un", "une", "des", "il", "elle", "ils", "elles", "on", "je", "tu", "nous",
    "vous", "ce", "cet", "cette", "ces", "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses",
    "et", "mais", "ou", "donc", "or", "ni", "car", "oui", "non", "merci", "bonjour", "bonsoir",
    "salut", "allô", "allo", "ah", "oh", "eh", "bon", "ben", "bien", "alors", "puis", "quand",
    "comme", "si", "dans", "sur", "sous", "avec", "pour", "par", "de", "du", "au", "aux", "en",
    "chapitre", "acte", "scène", "scene", "partie", "madame", "monsieur", "mademoiselle", "dehors",
    "pardon", "voilà", "voici", "encore", "super", "dommage", "quelle", "quel", "qui", "que", "quoi",
    "où", "comment", "pourquoi", "tout", "toute", "tous", "moi", "toi", "lui", "ça", "c'est",
}


_PLACE_BEFORE = {"à", "a", "de", "d", "en", "vers", "au", "aux", "depuis", "jusqu'à", "jusqu'a", "près"}
_VERB_END = ("a", "ait", "it", "ut", "èrent", "irent", "urent", "int", "ent")


def name_candidates(units: list[Unit]) -> list[str]:
    """Capitalized words that look like people's names, in order of appearance: in the
    middle of a sentence ("Merci, Léa"), or at its start before a verb ("Marc entra").
    Words after à/de/en are places ("à Nice")."""
    found: list[str] = []
    for u in units:
        if u.label:
            found.append(u.label)
        words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ’'\-]+", u.text.replace("’", "'"))
        for k, w in enumerate(words):
            w = w.strip("'-")
            if len(w) < 2 or not w[:1].isupper() or w.lower() in _NOT_NAMES or (w.isupper() and len(w) > 1):
                continue
            prev = words[k - 1].lower().strip("'") if k else ""
            if prev in _PLACE_BEFORE:
                continue
            if k == 0:
                nxt = words[1] if len(words) > 1 else ""
                if not (nxt[:1].islower() and len(nxt) >= 3 and nxt.endswith(_VERB_END)):
                    continue
            found.append(w)
    return list(dict.fromkeys(found))


_SECOND_PERSON = re.compile(r"\b(?:tu|te|toi|ton|ta|tes|vous|votre|vos)\b|\bt'", re.I)
_ANSWER = re.compile(r"^(?:oui|non|si|ouais|nan|bien sûr|d'accord|pas du tout|absolument|jamais)\b", re.I)


# "Gardez la monnaie", "donnez-m'en" (vous-imperative at the start of a clause) and
# ", madame !" (calling someone): narration doesn't speak to anyone.
_IMPERATIVE = re.compile(r"(?:^|[,;:]\s*|\b(?:alors|et|mais|puis)\s+)(?!(?:chez|assez|nez)\b)[a-zà-ÿ]{2,}ez\b(?!\s+(?:vous|-vous))", re.I)
_VOCATIVE = re.compile(r",\s*(?:madame|monsieur|mademoiselle|messieurs|mesdames|docteur|maître|chef|patron|les enfants|mon (?:ami|vieux|cher)|ma (?:chère|belle))\b", re.I)


def addresses_someone(text: str) -> bool:
    return bool(_SECOND_PERSON.search(text) or _IMPERATIVE.search(text) or _VOCATIVE.search(text))


def is_answer(text: str) -> bool:
    return bool(_ANSWER.match(text.strip()))
