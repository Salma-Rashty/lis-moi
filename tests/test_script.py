"""Texts that already name their speakers: laid out again as "Nom : texte" without AI, and
the OCR step that keeps a name column next to its reply."""

from lis_moi.correction import Corrector
from lis_moi.correction.corrector import NO_AI
from lis_moi.correction.engines import Engine
from lis_moi.correction.script import find_labels, format_script
from lis_moi.dialogue import parse_dialogue
from lis_moi.ocr import _attach_names

# The kind of text OCR gives for a chat-style page with a name column and an audio icon:
# the icon read as Q, *, •, 1, A or ®, names alone on their line, lines cut in a reply.
OCR_CHAT = """À la pharmacie
Pharmacien Q Bonjour Madame, que puis-je
pour vous ?
Cliente
* Bonjour, j'ai mal à la gorge depuis
deux jours.
Pharmacien® Avez-vous de la fièvre ?

Je peux vous proposer des pastilles.
Cliente
1 Non, pas de fièvre. Les pastilles, c'est parfait.
Pharmacien D'accord. Prenez-en trois par jour.
Pharmacien
• Et buvez beaucoup d'eau chaude.
Cliente A Merci beaucoup. Bonne journée.
12"""

EXPECTED_CHAT = """À la pharmacie

Pharmacien : Bonjour Madame, que puis-je pour vous ?
Cliente : Bonjour, j'ai mal à la gorge depuis deux jours.
Pharmacien : Avez-vous de la fièvre ? Je peux vous proposer des pastilles.
Cliente : Non, pas de fièvre. Les pastilles, c'est parfait.
Pharmacien : D'accord. Prenez-en trois par jour.
Pharmacien : Et buvez beaucoup d'eau chaude.
Cliente : Merci beaucoup. Bonne journée."""


def test_ocr_chat_becomes_a_script():
    script, removed = format_script(OCR_CHAT)
    assert script == EXPECTED_CHAT
    assert removed == ["12"]
    assert parse_dialogue(script).speakers == ["Pharmacien", "Cliente"]


def test_theatre_and_interview_labels():
    script, _ = format_script("ACTE I\n\nMARIE. - Tu es là ?\nPAUL. - Depuis une heure.\nMARIE. - Pardon.")
    assert script == "ACTE I\n\nMarie : Tu es là ?\nPaul : Depuis une heure.\nMarie : Pardon."
    script, removed = format_script("JOURNALISTE : Depuis quand pei-\ngnez-vous ?\n|\nARTISTE : Depuis l'enfance.")
    assert script == "Journaliste : Depuis quand peignez-vous ?\nArtiste : Depuis l'enfance."
    assert removed == ["|"]


def test_narration_between_turns_stays_narration():
    script, _ = format_script("Paul : Tu viens ?\nMarie : Non.\nIl haussa les épaules.\nPaul : Tant pis.")
    assert script == "Paul : Tu viens ?\nMarie : Non.\n\nIl haussa les épaules.\n\nPaul : Tant pis."


def test_texts_without_names_are_left_to_the_ai():
    for text in (
        "— Tu viens ? demanda Thomas.\n— Non.",
        "Il entra. Bonjour ! Tu es en avance.",
        "Introduction\nCe livre parle de Paris.\nConclusion\nParis est belle.",  # headings, not names
        "Paris : la ville était calme ce jour-là.",  # one capitalized start is not a script
    ):
        assert format_script(text) is None, text
    assert find_labels(["Bonjour ! Il vous reste du pain ?", "Oui • il en reste."]) == set()


class Untouchable(Engine):
    label = "jamais appelé"

    def assign(self, message, count):  # pragma: no cover - must not run
        raise AssertionError("the AI must not run on a text that names its speakers")


def test_corrector_uses_no_ai_when_names_are_written():
    r = Corrector(Untouchable()).correct(OCR_CHAT)
    assert r.text == EXPECTED_CHAT and r.engine == NO_AI and r.removed == ["12"]
    assert r.speakers == ["Pharmacien", "Cliente"]


def test_ocr_puts_a_name_column_in_front_of_its_reply():
    boxes = [  # text, y, height, x, width (Vision's order: the name column first)
        ("Médecin", 0.80, 0.03, 0.10, 0.12),
        ("Patient", 0.70, 0.03, 0.10, 0.10),
        ("• Bonjour, entrez.", 0.795, 0.035, 0.30, 0.50),
        ("Merci, docteur.", 0.70, 0.03, 0.30, 0.40),
        ("Asseyez-vous ici", 0.60, 0.03, 0.30, 0.40),  # short, but not in the left column
    ]
    assert [b[0] for b in _attach_names(boxes)] == [
        "Médecin • Bonjour, entrez.",
        "Patient Merci, docteur.",
        "Asseyez-vous ici",
    ]


def test_icons_read_as_commas_and_letters():
    text = "Vendeur , Bonjour !\nCliente , • Bonjour.\nVendeur y , Six euros.\nCliente a Voilà."
    script, _ = format_script(text)
    assert script == "Vendeur : Bonjour !\nCliente : Bonjour.\nVendeur : Six euros.\nCliente : Voilà."


def test_prose_with_names_and_commas_is_not_a_script():
    text = "Marie, Paul et Léa partirent tôt.\nA Paris, il pleuvait.\nPaul, Léa et Marie rentrèrent tard."
    assert format_script(text) is None
    # narration keeps its first word, even when it looks like an icon
    script, _ = format_script("Paul : Tu viens ?\nMarie : Non.\nA Paris, il pleuvait.")
    assert script.endswith("\n\nA Paris, il pleuvait.")
