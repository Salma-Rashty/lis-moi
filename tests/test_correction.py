"""AI dialogue formatting: cutting into pieces, cleanup, labels, rendering -> parser,
and the corrector with fake engines (the engine only labels pieces, it never writes text)."""

import re
import threading

import pytest

from lis_moi.correction import Corrector
from lis_moi.correction.corrector import make_chunks
from lis_moi.correction.engines import DISABLED, Engine, EngineError, select_engine
from lis_moi.correction.guard import check, novel_words
from lis_moi.correction.prompt import NARRATOR, parse_json, user_message
from lis_moi.correction.render import Segment, SpeakerNames, french_typography, render, script_speakers, strip_labels
from lis_moi.correction.units import (
    addresses_someone,
    fix_ocr_chars,
    is_answer,
    is_narrative,
    name_candidates,
    numbered,
    remove_junk,
    split_units,
)
from lis_moi.dialogue import parse_dialogue


def pieces(message: str) -> list[str]:
    """The numbered pieces of a user message, as the engine sees them."""
    body = message.split("<<<", 1)[1].split(">>>", 1)[0]
    return re.findall(r"\[(\d+)\]\s*(.*?)\s*(?=\[\d+\]|$)", body, re.S)


class ScriptedEngine(Engine):
    """Labels each piece with the first matching rule: {substring: speaker}; default Narrateur."""

    key, label = "fake", "Faux"

    def __init__(self, rules: dict[str, str] | None = None, fail: int = 0, skip_every: int = 0):
        self.rules = rules or {}
        self.fail = fail  # number of calls that raise first
        self.skip_every = skip_every  # leave out every n-th piece
        self.calls = 0
        self.messages: list[str] = []

    def assign(self, message: str, count: int) -> list[dict]:
        self.calls += 1
        self.messages.append(message)
        if self.calls <= self.fail:
            raise EngineError("panne simulée")
        out = []
        for n, text in pieces(message):
            if self.skip_every and int(n) % self.skip_every == 0:
                continue
            spk = next((s for k, s in self.rules.items() if k in text), NARRATOR)
            out.append({"n": int(n), "speaker": spk})
        return out


ONE_PARAGRAPH = (
    "Léa poussa la porte du café. Bonjour Marc, tu es en avance ! Oui, je suis arrivé il y a dix minutes. "
    "Tu as commandé ? Pas encore, je t'attendais. Elle s'assit en face de lui."
)
NAMED = "— Tu viens, Thomas ? demanda la vieille dame.\n— Oui, j'arrive, répondit Thomas, une seconde."

# ---------------------------------------------------------------- units: cutting


def test_dash_lines_are_cut_into_replies_and_tags():
    units = split_units("— Tu viens ? demanda-t-il.\n— Non, répondit Marie, je reste ici.")
    assert [u.text for u in units] == ["Tu viens ?", "demanda-t-il.", "Non,", "répondit Marie,", "je reste ici."]
    assert [u.tag for u in units] == [False, True, False, True, False]
    assert units[0].dash and units[2].dash and not units[4].dash
    assert units[4].cont  # the reply goes on after the tag: same speaker, not a new turn


def test_one_paragraph_is_cut_into_sentences():
    units = split_units(ONE_PARAGRAPH)
    assert len(units) == 6
    assert units[0].narrative and units[-1].narrative
    assert not units[1].narrative


def test_cutting_keeps_every_word():
    for text in (ONE_PARAGRAPH, NAMED, "LE ROMAN\n\nElle entra.\n\n— Bonjour !"):
        joined = " ".join(u.text for u in split_units(text))
        assert check(text, joined, drop_junk=True).ok


def test_paragraph_flags():
    units = split_units("LE ROMAN\n\nElle entra dans la pièce.\n\n— Bonjour !")
    assert [u.new_paragraph for u in units] == [False, True, True]


# ---------------------------------------------------------------- units: cleanup


def test_ocr_letters_inside_words():
    assert fix_ocr_chars("La viIle et le vi1lage") == "La ville et le village"
    assert fix_ocr_chars("En 2024, Louis XIV") == "En 2024, Louis XIV"  # numbers and capitals stay


def test_page_numbers_and_stray_symbols_go():
    assert remove_junk("Il part. 12 Elle reste. | Fin. 34") == "Il part. Elle reste. Fin."
    assert remove_junk("Il avait 12 ans.") == "Il avait 12 ans."


def test_broken_lines_are_joined():
    units = split_units("Elle regarda par la fenê-\ntre longtemps, puis elle\nsortit.")
    assert [u.text for u in units] == ["Elle regarda par la fenêtre longtemps, puis elle sortit."]


def test_junk_lines_are_dropped():
    units = split_units("Elle entra.\n— 14 —\n■ ■\nIl sortit.")
    assert "14" not in " ".join(u.text for u in units)


# ---------------------------------------------------------------- units: clues


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Il ferma la fenêtre.", True),
        ("Marc entra.", True),
        ("Le lendemain, elle partit tôt.", True),
        ("La porte s'ouvrit.", True),
        ("Tu fermes la fenêtre ?", False),
        ("Je partirai demain.", False),
        ("Il ferma la fenêtre ?", False),
    ],
)
def test_is_narrative(text, expected):
    assert is_narrative(text) is expected


def test_name_candidates_skip_places():
    assert name_candidates(split_units("— Bonjour Paul, dit Léa. Ils habitaient à Lyon.")) == ["Paul", "Léa"]


def test_second_person_and_answers():
    assert addresses_someone("Tu viens ?") and addresses_someone("Je t'attendais.")
    assert not addresses_someone("Il viendra demain.")
    assert is_answer("Non, merci.") and not is_answer("Nonobstant tout cela.")


def test_numbered_pieces_for_the_prompt():
    text = numbered(split_units("Il entra. Bonjour !"))
    assert text == "[1] Il entra. [2] Bonjour !"
    msg = user_message(text, 2, names=["Paul"])
    assert "Paul" in msg and "1 à 2" in msg


def test_parse_json_accepts_fenced_answers():
    assert parse_json('```json\n{"labels":[{"n":1,"speaker":"Léa"}]}\n```') == [{"n": 1, "speaker": "Léa"}]


def test_chunks_cover_every_piece_once():
    units = split_units(" ".join([ONE_PARAGRAPH] * 12))
    chunks = make_chunks(units, max_chars=400)
    assert len(chunks) > 3
    assert [i for c in chunks for i in c] == list(range(len(units)))


# ---------------------------------------------------------------- render


def test_speaker_names_accept_only_people_named_in_the_text():
    names = SpeakerNames(["Paul", "Léa"])
    assert names.label("Léa") == "Léa"
    assert names.label("léa") == "Léa"
    assert names.label("narration") == NARRATOR and names.label("") == NARRATOR
    assert names.label("Inventé") == "Personne 1"
    assert names.label("Inventé") == "Personne 1"  # the same replacement every time
    assert names.label("Madame Léa") == "Madame Léa"  # titles are allowed around a real name
    assert names.label("Bonjour") == "Personne 2"  # a word of the text, but not a person


def test_invented_name_and_model_numbers_dont_merge():
    names = SpeakerNames([])
    got = [names.label(x) for x in ["Bob", "Personne 1", "Bob", "Personne 1"]]
    assert got == ["Personne 1", "Personne 2", "Personne 1", "Personne 2"]


def test_render_layout():
    script = render([
        Segment(NARRATOR, "Il entra.", False),
        Segment("Léa", "Bonjour Paul !", True),
        Segment("Paul", "Salut.", False),
        Segment(NARRATOR, "dit-il.", False),
    ])
    assert script == "Il entra.\n\nLéa : Bonjour Paul !\nPaul : Salut.\ndit-il."
    assert script_speakers(script) == ["Léa", "Paul"]
    assert strip_labels(script).split("\n")[0] == "Il entra."


def test_parser_reads_narrator_and_anonymous_labels():
    script = "Narrateur : Il entra.\nPersonne 1 : Bonjour.\nPersonne 2 : Salut.\nNarrateur : dit-il."
    d = parse_dialogue(script)
    assert d.speakers == ["Personne 1", "Personne 2"]
    kinds = [(s.speaker, script[s.start : s.end].strip()) for s in d.segments]
    assert kinds[0] == (None, "Il entra.")
    assert ("Personne 2", "Salut.") in kinds


def test_french_typography():
    assert french_typography("Tu viens? Oui!") == "Tu viens ? Oui !"


# ---------------------------------------------------------------- corrector


def _lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


CAFE = {"Bonjour": "Léa", "Oui": "Marc", "Tu as": "Léa", "Pas encore": "Marc"}


def test_words_never_change():
    r = Corrector(ScriptedEngine(CAFE)).correct(ONE_PARAGRAPH)
    assert not novel_words(ONE_PARAGRAPH, strip_labels(r.text))
    assert check(ONE_PARAGRAPH, strip_labels(r.text)).ok


def test_one_paragraph_becomes_turns():
    r = Corrector(ScriptedEngine(CAFE)).correct(ONE_PARAGRAPH)
    assert _lines(r.text) == [
        "Léa poussa la porte du café.",
        "Léa : Bonjour Marc, tu es en avance !",
        "Marc : Oui, je suis arrivé il y a dix minutes.",
        "Léa : Tu as commandé ?",
        "Marc : Pas encore, je t'attendais.",
        "Elle s'assit en face de lui.",
    ]
    assert r.speakers == ["Léa", "Marc"] and not r.rejected


def test_tags_are_narration_and_replies_continue_after_them():
    # the engine wrongly gives the tags to the speakers: the rules fix that
    engine = ScriptedEngine({"Tu viens": "Thomas", "demanda": "Thomas", "Oui": "Thomas", "répondit": "Thomas",
                             "une seconde": "Personne 1"})
    r = Corrector(engine).correct(NAMED)
    lines = _lines(r.text)
    assert "demanda la vieille dame." in lines
    assert "répondit Thomas," in lines
    # "Tu viens, Thomas ?" is said TO Thomas, and the reply after the tag stays with Thomas
    assert lines[0].startswith("Personne 1 : Tu viens, Thomas ?")
    assert lines[-1] == "Thomas : une seconde."
    assert len(parse_dialogue(r.text).speakers) == 2


def test_a_tag_with_a_name_settles_the_speaker():
    text = "— Je pars demain, dit Madame Girard.\n— Déjà ?\n— Oui, répondit-elle."
    r = Corrector(ScriptedEngine({"Je pars": "Personne 1", "Déjà": "Personne 2", "Oui": "Personne 1"})).correct(text)
    assert _lines(r.text)[0] == "Madame Girard : Je pars demain,"


def test_new_dash_with_same_speaker_switches_person():
    r = Corrector(ScriptedEngine({"": "Personne 1"})).correct("— Tu viens ?\n— Non.")
    assert _lines(r.text) == ["Personne 1 : Tu viens ?", "Personne 2 : Non."]


def test_header_can_be_ignored_but_not_speech():
    text = "CHAPITRE 3\n\nElle entra.\n\n— Bonjour !"
    r = Corrector(ScriptedEngine({"CHAPITRE": "Ignorer", "Bonjour": "Ignorer"})).correct(text)
    assert "CHAPITRE" not in r.text and r.removed == ["CHAPITRE 3"]
    assert "Bonjour !" in r.text  # speech is never dropped


def test_engine_failure_retries_then_rules():
    once = ScriptedEngine({"Tu viens": "Personne 1", "Non": "Personne 2"}, fail=1)
    r = Corrector(once).correct("— Tu viens ?\n— Non.")
    assert once.calls == 2 and not r.rejected

    broken = ScriptedEngine(fail=99)
    r = Corrector(broken).correct("Il entra.\n— Tu viens ?\n— Non.")
    assert len(r.rejected) == 1 and "panne" in r.rejected[0].reason
    assert _lines(r.text) == ["Il entra.", "Personne 1 : Tu viens ?", "Personne 2 : Non."]


def test_incomplete_answer_is_refused_and_backup_used():
    lazy = ScriptedEngine(skip_every=2)
    good = ScriptedEngine(CAFE)
    c = Corrector(lazy, backup=lambda: good)
    r = c.correct(ONE_PARAGRAPH)
    assert lazy.calls == 2 and good.calls == 1 and c.backup_used == 1
    assert not r.rejected and r.speakers == ["Léa", "Marc"]


def test_skipped_piece_inherits_previous_label():
    engine = ScriptedEngine({"Bonjour": "Léa"}, skip_every=2)
    r = Corrector(engine, min_coverage=0.5).correct("Bonjour Marc ! Comment vas-tu ? Il fait beau.")
    # "Léa" isn't in this text, so it becomes Personne 1; the skipped piece follows it
    assert _lines(r.text)[0] == "Personne 1 : Bonjour Marc ! Comment vas-tu ?"


def test_cancel_and_progress():
    stop = threading.Event()
    seen = []

    def progress(done, total):
        seen.append((done, total))
        stop.set()

    text = " ".join([ONE_PARAGRAPH] * 10)
    r = Corrector(ScriptedEngine(), max_chars=300).correct(text, progress=progress, stop=stop)
    assert r.cancelled and seen[0][0] == 1 and seen[-1][0] == seen[-1][1]
    assert not novel_words(text, strip_labels(r.text))  # the rest is formatted by the rules


def test_previous_speakers_are_sent_as_context():
    engine = ScriptedEngine(CAFE)
    Corrector(engine, max_chars=200).correct(" ".join([ONE_PARAGRAPH] * 3))
    assert len(engine.messages) > 1
    assert re.search(r"^(Léa|Marc|Narrateur) : ", engine.messages[1].split(">>>")[1], re.M)


def test_disabled_and_empty():
    assert select_engine(DISABLED)[0] is None
    assert Corrector(ScriptedEngine()).correct("").text == ""


def test_label_slipped_onto_narration_moves_to_the_next_reply():
    text = "Ce matin-là, Léa entra dans la boutique.\nBonjour, madame Girard ! Il vous reste du pain ?\n— Oui, ma petite."
    engine = ScriptedEngine({"Ce matin": "Léa", "Bonjour": NARRATOR, "Oui": "Madame Girard"})
    lines = _lines(Corrector(engine).correct(text).text)
    assert lines[0].startswith("Ce matin-là")
    assert lines[1] == "Léa : Bonjour, madame Girard ! Il vous reste du pain ?"
    # but never to a reply that calls that person by name
    engine = ScriptedEngine({"Ce matin": "Madame Girard", "Bonjour": NARRATOR})
    assert not _lines(Corrector(engine).correct(text).text)[1].startswith("Madame Girard")


def test_name_candidates_ignore_sentence_starts_and_elisions():
    units = split_units("Léa entra. L'odeur du pain flottait. Bonjour, madame Girard ! J'en veux deux.")
    assert name_candidates(units) == ["Léa", "Girard"]


def test_engine_that_labels_the_person_spoken_to_is_set_right():
    text = ("Léa entra dans la boutique.\n— Bonjour, madame Girard !\n— Bonjour, ma petite Léa.\n"
            "— Une baguette, s'il vous plaît.\n— Voilà.")
    swapped = ScriptedEngine({"madame Girard": "Girard", "petite Léa": "Léa", "baguette": "Girard", "Voilà": "Léa"})
    lines = _lines(Corrector(swapped).correct(text).text)
    assert lines[1:] == ["Léa : Bonjour, madame Girard !", "Girard : Bonjour, ma petite Léa.",
                         "Léa : Une baguette, s'il vous plaît.", "Girard : Voilà."]
