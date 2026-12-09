from lis_moi.cleaning import clean_text, fix_hyphenation, join_broken_lines, normalize_chars, remove_page_artifacts


def test_hyphenated_line_break_is_joined():
    assert fix_hyphenation("une exem-\nple de texte") == "une exemple de texte"


def test_real_compound_words_keep_their_hyphen():
    assert fix_hyphenation("il est peut-\nêtre là") == "il est peut-être là"
    assert fix_hyphenation("viendra-t-\nil demain") == "viendra-t-il demain"
    assert fix_hyphenation("Jean-\nPierre arrive") == "Jean-Pierre arrive"


def test_broken_lines_are_joined_inside_a_paragraph():
    text = "Chaque matin, la vieille dame descendait dans son\njardin pour arroser les tomates."
    assert join_broken_lines(text) == "Chaque matin, la vieille dame descendait dans son jardin pour arroser les tomates."


def test_dialogue_lines_stay_separate():
    text = "— Bonjour, madame !\n— Bonjour, mon garçon.\nMarie : Salut\nPaul : Coucou"
    assert join_broken_lines(text).split("\n") == text.split("\n")


def test_title_is_not_glued_to_paragraph():
    assert join_broken_lines("Chapitre 1\nIl était une fois un roi.") == "Chapitre 1\nIl était une fois un roi."


def test_spaces_and_quotes_are_normalized():
    raw = "Il dit : “Bonjour” ! C’est l’été…  fin\r\n"
    out = normalize_chars(raw)
    assert out == "Il dit : « Bonjour » ! C'est l'été... fin\n"


def test_straight_quotes_become_guillemets():
    assert normalize_chars('Il cria "Au secours !" puis partit.') == "Il cria « Au secours ! » puis partit."


def test_ligatures_are_expanded():
    assert normalize_chars("un ﬁlm magniﬁque") == "un film magnifique"


def test_page_numbers_and_running_headers_are_removed():
    pages = [
        "Mon Livre — chapitre 1\nPremière page du texte.\n12",
        "Mon Livre — chapitre 1\nDeuxième page du texte.\n- 13 -",
        "Mon Livre — chapitre 1\nTroisième page.\nPage 14",
    ]
    out = remove_page_artifacts(pages)
    assert out == ["Première page du texte.", "Deuxième page du texte.", "Troisième page."]


def test_clean_text_full_pipeline():
    pages = ["Titre courant\nIl était une fois une prin-\ncesse qui vivait dans un très grand\nchâteau.\n1",
             "Titre courant\nElle aimait les livres.\n2"]
    assert clean_text("", pages=pages) == (
        "Il était une fois une princesse qui vivait dans un très grand château.\n\nElle aimait les livres."
    )
