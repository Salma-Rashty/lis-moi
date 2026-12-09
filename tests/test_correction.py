"""AI correction: chunking, stitching, guard, rendering -> parser, orchestration with a fake engine."""

import pytest

from lis_moi.correction import Corrector
from lis_moi.correction.chunking import cut_overlap, make_chunks, map_offset, stitch
from lis_moi.correction.engines import DISABLED, Engine, EngineError, select_engine
from lis_moi.correction.guard import check, novel_words, similarity
from lis_moi.correction.render import Segment, french_typography, render, repair, source_labels
from lis_moi.dialogue import ANON_SPEAKERS, parse_dialogue

P1, P2 = ANON_SPEAKERS

STORY = "\n\n".join(
    f"Paragraphe {i}. Il était une fois un village au bord de la mer, où les pêcheurs partaient "
    f"chaque matin avant l'aube. Le numéro {i} racontait des histoires aux enfants du port."
    for i in range(1, 15)
)

# ---------------------------------------------------------------- chunking / stitching


def test_chunks_cover_text_in_order_and_respect_size():
    chunks = make_chunks(STORY, max_chars=400, overlap=120)
    assert len(chunks) > 3
    assert chunks[0].start == 0 and chunks[-1].end == len(STORY.rstrip())
    for a, b in zip(chunks, chunks[1:]):
        assert a.end <= b.start  # no gap in responsibility, no double responsibility
        assert STORY[a.end : b.start].strip() == ""
        assert b.ov_start < b.start  # overlap from the previous chunk
        assert b.start - b.ov_start <= 120
    for c in chunks:
        assert c.end - c.start <= 400


def test_chunks_align_on_paragraphs():
    for c in make_chunks(STORY, max_chars=400):
        assert STORY[c.start : c.start + 10].startswith("Paragraphe")
        assert c.para_break_before == (c.index > 0)


def test_long_paragraph_is_split_on_sentences():
    para = " ".join(f"Phrase numéro {i} du long paragraphe." for i in range(60))
    chunks = make_chunks(para, max_chars=300, overlap=0)
    assert len(chunks) > 1
    for c in chunks:
        assert para[c.end - 1] == "."


def test_identity_correction_round_trips():
    """If the engine changes nothing, chunking + overlap cutting + stitching gives back the text."""
    chunks = make_chunks(STORY, max_chars=400, overlap=120)
    pieces = [cut_overlap(c.model_input(STORY), c.model_input(STORY), c.overlap_len) for c in chunks]
    assert stitch(pieces, chunks) == STORY


def test_overlap_cut_after_corrections():
    src = "Il dit bonjour. Elle repondit a voix basse. Puis ils partirent."
    dst = "Il dit bonjour. Elle répondit à voix basse. Puis ils partirent."
    overlap = len("Il dit bonjour. ")
    assert cut_overlap(src, dst, overlap) == "Elle répondit à voix basse. Puis ils partirent."


def test_map_offset_follows_insertions():
    assert map_offset("abc def", "abc  def", 4) in (4, 5)
    assert map_offset("abcdef", "abcdef", 3) == 3


# ---------------------------------------------------------------- guard

ORIGINAL = "Le train quitta la gare a vingt-deux heures. Une vieiIle dame tricotait une echarpe rouge."


def test_guard_accepts_ocr_and_typography_fixes():
    good = "Le train quitta la gare à vingt-deux heures. Une vieille dame tricotait une écharpe rouge."
    assert check(ORIGINAL, good).ok


def test_guard_accepts_dialogue_reformatting():
    src = "MARIE. - Tu es deja la?\nPAUL. - Depuis une heure."
    out = "Marie : Tu es déjà là ?\nPaul : Depuis une heure."
    assert check(src, out).ok
    src = "Allô? C'est toi?\nOui, c'est moi."
    assert check(src, "— Allô ? C'est toi ?\n— Oui, c'est moi.").ok


@pytest.mark.parametrize(
    "bad",
    [
        # paraphrase
        "Le train partit de la gare à vingt-deux heures. Une dame âgée tricotait un foulard rouge.",
        # summary
        "Le train part à 22 h ; une dame tricote.",
        # translation
        "The train left the station at ten p.m. An old lady was knitting a red scarf.",
        # dropped sentence
        "Le train quitta la gare à vingt-deux heures.",
        # added sentence
        ORIGINAL + " Il faisait très froid ce soir-là.",
        # one word replaced by another
        "Le train quitta la gare à vingt-deux heures. Une vieille femme tricotait une écharpe rouge.",
    ],
)
def test_guard_rejects_rewrites(bad):
    assert not check(ORIGINAL, bad).ok


def test_guard_rejects_name_replaced_by_pronoun():
    assert not check("Vous allez loin? demanda Thomas.", "Vous allez loin ? demanda-t-il.").ok


def test_guard_rejects_dropped_title():
    src = "Au téléphone\n\nLe téléphone sonna. Tu viens ?"
    assert not check(src, "Le téléphone sonna. Tu viens ?").ok


def test_novel_words_tolerates_split_and_joined_words():
    assert novel_words("Il etait une fo is un village", "Il était une fois un village") == []
    assert novel_words("Ia maison", "la maison") == []


def test_similarity_ignores_formatting():
    assert similarity("— « Bonjour ! »", "Bonjour!") == 1.0


# ---------------------------------------------------------------- rendering -> parser


def test_render_dash_dialogue_is_parsed_with_alternating_speakers():
    segs = [
        Segment("narration", "", "Ils entrèrent."),
        Segment("dialogue", "", "Tu viens ? demanda-t-il."),
        Segment("dialogue", "", "Oui, j'arrive !"),
        Segment("narration", "", "Ils partirent."),
    ]
    text = render(segs)
    assert text == "Ils entrèrent.\n\n— Tu viens ? demanda-t-il.\n— Oui, j'arrive !\n\nIls partirent."
    r = parse_dialogue(text)
    assert r.speakers == [P1, P2]


def test_render_named_dialogue_when_labels_exist_in_source():
    source = "MARIE. - Bonjour.\nPAUL. - Salut."
    segs = [Segment("dialogue", "MARIE", "Bonjour."), Segment("dialogue", "Paul", "Salut.")]
    text = render(segs, source=source)
    assert text == "Marie : Bonjour.\nPaul : Salut."
    assert parse_dialogue(text).speakers == ["Marie", "Paul"]


def test_render_drops_invented_speakers():
    source = "- Vous allez loin? demanda Thomas.\n- Jusqu'a Nice."
    segs = [Segment("dialogue", "Thomas", "Vous allez loin ? demanda Thomas."), Segment("dialogue", "Marie", "Jusqu'à Nice.")]
    assert render(segs, source=source) == "— Vous allez loin ? demanda Thomas.\n— Jusqu'à Nice."


def test_render_extracts_label_left_in_text():
    source = "MARIE. - Tu es la?\nPAUL. - Oui."
    segs = [Segment("dialogue", "", "MARIE. - Tu es là ?"), Segment("dialogue", "Paul", "Oui.")]
    assert render(segs, source=source) == "Marie : Tu es là ?\nPaul : Oui."


def test_repair_splits_inline_turns_and_merges_speech_tags():
    segs = [
        Segment("narration", "", "Il attendait. - Vous allez loin ? demanda Thomas. - Jusqu'à Nice."),
        Segment("dialogue", "", "J'en ai gardé deux pour toi,"),
        Segment("dialogue", "la boulangère", "répondit la boulangère en souriant."),
    ]
    fixed = repair(segs)
    assert [(s.type, s.text) for s in fixed] == [
        ("narration", "Il attendait."),
        ("dialogue", "Vous allez loin ? demanda Thomas."),
        ("dialogue", "Jusqu'à Nice."),
        ("dialogue", "J'en ai gardé deux pour toi, répondit la boulangère en souriant."),
    ]


def test_source_labels():
    assert source_labels("MARIE : Salut\nPAUL. — Oui\nRemarque, ceci") == {"marie", "paul"}


def test_french_typography():
    assert french_typography("Allô? Oui! Il dit: «Bonjour».") == "Allô ? Oui ! Il dit : « Bonjour ».".replace("».", "» .").replace("» .", "».")
    assert french_typography("À 10:30, voir http://x.fr") == "À 10:30, voir http://x.fr"


# ---------------------------------------------------------------- orchestration


class FakeEngine(Engine):
    """Fixes accents by a lookup table; can be told to misbehave on some input."""

    label = "fake"

    def __init__(self, sabotage: str | None = None, fail: bool = False):
        self.sabotage = sabotage
        self.fail = fail
        self.calls = 0

    def correct(self, text, retry=False):
        self.calls += 1
        if self.fail:
            raise EngineError("boom")
        if self.sabotage and self.sabotage in text:
            return [Segment("narration", "", "Résumé : il se passe des choses.")]
        fixed = text.replace(" a ", " à ").replace("etait", "était")
        return [Segment("narration", "", p) for p in fixed.split("\n\n")]


def test_corrector_applies_accepted_chunks():
    text = "Il etait a la gare.\n\nElle etait a la plage."
    r = Corrector(FakeEngine()).correct(text)
    assert r.text == "Il était à la gare.\n\nElle était à la plage."
    assert r.rejected == []


def test_corrector_keeps_original_when_guard_rejects():
    text = STORY.replace("Paragraphe 7.", "Paragraphe 7. SABOTAGE")
    r = Corrector(FakeEngine(sabotage="SABOTAGE"), max_chars=400).correct(text)
    assert r.rejected, "the sabotaged chunk must be rejected"
    assert "SABOTAGE" in r.text  # original kept
    assert "Résumé" not in r.text
    assert len(r.text.split()) == len(text.split())


def test_corrector_survives_engine_errors_and_never_drops_text():
    r = Corrector(FakeEngine(fail=True), max_chars=400).correct(STORY)
    assert len(r.rejected) == len(r.chunks)
    assert r.text == STORY


def test_corrector_progress_and_cancel():
    import threading

    stop = threading.Event()
    seen = []

    def progress(done, total):
        seen.append(done)
        if done == 2:
            stop.set()

    r = Corrector(FakeEngine(), max_chars=400).correct(STORY, progress=progress, stop=stop)
    assert r.cancelled and seen[:2] == [1, 2]
    assert len(r.text.split()) == len(STORY.split())


def test_select_engine_disabled():
    assert select_engine(DISABLED) == (None, "Correction IA désactivée")
