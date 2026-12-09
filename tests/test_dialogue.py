from lis_moi.cleaning import clean_text
from lis_moi.dialogue import (
    ANON_SPEAKERS,
    parse_dialogue,
    sentences_for,
    speakable,
    split_sentences,
)

P1, P2 = ANON_SPEAKERS


def spoken(text):
    """[(speaker, spoken text)] for each sentence."""
    r = parse_dialogue(text)
    return [(s.speaker, speakable(text[s.start : s.end])) for s in sentences_for(text, r)]


def test_name_colon_with_french_space():
    text = "Marie : Bonjour Paul !\nPaul : Salut Marie.\nMarie: Ça va ?"
    r = parse_dialogue(text)
    assert r.speakers == ["Marie", "Paul"]
    assert spoken(text) == [("Marie", "Bonjour Paul !"), ("Paul", "Salut Marie."), ("Marie", "Ça va ?")]


def test_uppercase_script_names_are_merged():
    text = "MARIE : Bonjour.\nPAUL : Bonsoir.\nMarie : Encore moi."
    assert parse_dialogue(text).speakers == ["Marie", "Paul"]


def test_single_label_is_not_a_speaker():
    text = "Remarque : ce texte n'est pas un dialogue.\nIl continue ici."
    r = parse_dialogue(text)
    assert r.speakers == []
    assert all(s.speaker is None for s in r.segments)


def test_dashes_alternate_speakers():
    text = "Il entra.\n— Bonjour.\n– Salut.\n- Tu vas bien ?\n— Très bien."
    assert spoken(text) == [
        (None, "Il entra."),
        (P1, "Bonjour."),
        (P2, "Salut."),
        (P1, "Tu vas bien ?"),
        (P2, "Très bien."),
    ]


def test_alternation_restarts_after_narration():
    text = "— Un.\n— Deux.\nIl se tut.\n— Trois."
    speakers = [spk for spk, _ in spoken(text)]
    assert speakers == [P1, P2, None, P1]


def test_speech_tags_go_to_the_narrator():
    text = "— Tu es en retard, dit-il en souriant.\n— Le bus n'est pas venu ! s'exclama Marie."
    assert spoken(text) == [
        (P1, "Tu es en retard,"),
        (None, "dit-il en souriant"),
        (P2, "Le bus n'est pas venu !"),
        (None, "s'exclama Marie"),
    ]


def test_ordinary_comma_phrase_is_not_a_speech_tag():
    text = "— J'ai mangé, fait la vaisselle et dormi."
    assert spoken(text) == [(P1, "J'ai mangé, fait la vaisselle et dormi.")]


def test_guillemets_in_narration():
    text = "Paul regarda la mer. « J'ai reçu une lettre, murmura-t-il. Elle vient de Montréal. »"
    assert spoken(text) == [
        (None, "Paul regarda la mer."),
        (P1, "J'ai reçu une lettre,"),
        (None, "murmura-t-il"),
        (P1, "Elle vient de Montréal."),
    ]


def test_consecutive_quote_paragraphs_alternate():
    text = "« Tu viens ce soir ? »\n« Oui, bien sûr ! »"
    assert [s for s, _ in spoken(text)] == [P1, P2]


def test_quoted_word_is_not_dialogue():
    text = "Le mot « liberté » est écrit sur la façade."
    r = parse_dialogue(text)
    assert r.speakers == []


def test_multiline_quote_block_with_inner_dashes():
    text = "« Bonjour, Marie.\n— Bonjour, Paul.\n— Tu vas bien ? »\nIls sourirent."
    result = spoken(text)
    assert result[0] == (P1, "Bonjour, Marie.")
    assert result[1][0] != result[2][0]  # the dashes switch speaker
    assert result[-1] == (None, "Ils sourirent.")


def test_sample_dialogue_file(samples):
    text = clean_text((samples / "dialogue.txt").read_text(encoding="utf-8"))
    r = parse_dialogue(text)
    assert r.speakers == [P1, P2]
    lines = spoken(text)
    assert (P1, "Tu es en retard,") in lines
    assert (None, "dit-il en souriant") in lines
    assert (P2, "Ton frère ?") in lines
    assert lines[-1] == (None, "Le serveur apporta deux tasses fumantes.")


def test_sentence_split_handles_abbreviations_and_numbers():
    text = "M. Dupont est arrivé à 10 h. Il a payé 3.5 euros ! Mme Martin, etc. sont là. Fin"
    parts = [text[s:e] for s, e in split_sentences(text)]
    assert parts == ["M. Dupont est arrivé à 10 h.", "Il a payé 3.5 euros !", "Mme Martin, etc. sont là.", "Fin"]


def test_sentence_offsets_match_text():
    text = "Bonjour. Comment allez-vous ? Très bien !"
    for s, e in split_sentences(text):
        assert text[s:e].strip() == text[s:e]


def test_long_sentences_are_split():
    long = "Il marchait, " * 40 + "et il arriva enfin."
    spans = split_sentences(long)
    assert len(spans) > 1
    assert all(e - s <= 280 for s, e in spans)


def test_speakable_removes_marks():
    assert speakable("— « Bonjour ! »") == "Bonjour !"
