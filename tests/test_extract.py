import sys

import pytest

from lis_moi.extract import ExtractError, extract, strip_markdown

mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="Apple Vision OCR")


def test_txt_utf8_and_cp1252(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("Été à la plage.\nC'était très chaud.", encoding="utf-8")
    assert extract(f).text == "Été à la plage.\nC'était très chaud."
    g = tmp_path / "b.txt"
    g.write_bytes("Un garçon français.".encode("cp1252"))
    assert extract(g).text == "Un garçon français."


def test_markdown_is_stripped(tmp_path):
    f = tmp_path / "a.md"
    f.write_text("# Titre\n\nUn **mot** et un [lien](http://x.fr).\n\n* point un\n", encoding="utf-8")
    assert extract(f).text == "Titre\n\nUn mot et un lien.\n\npoint un"


def test_markdown_keeps_dialogue_dashes():
    assert strip_markdown("— Bonjour !\n- Salut.") == "— Bonjour !\n- Salut."


def test_docx(tmp_path):
    import docx

    d = docx.Document()
    d.add_heading("Chapitre premier", level=1)
    d.add_paragraph("Il était une fois une forêt enchantée.")
    d.add_paragraph("— Qui va là ? demanda le hibou.")
    f = tmp_path / "a.docx"
    d.save(f)
    assert extract(f).text == "Chapitre premier\n\nIl était une fois une forêt enchantée.\n\n— Qui va là ? demanda le hibou."


def test_rtf(tmp_path):
    f = tmp_path / "a.rtf"
    f.write_text(r"{\rtf1\ansi\ansicpg1252 {\fonttbl\f0 Helvetica;}\f0 Un \'e9t\'e9 en for\'eat.\par Deuxi\'e8me ligne.}", encoding="latin-1")
    assert extract(f).text == "Un été en forêt.\nDeuxième ligne."


def test_pdf_with_text_layer_and_scanned_page(samples):
    r = extract(samples / "conte.pdf")
    assert r.pages == 3
    assert "beaucoup de gentillesse" in r.text  # hyphenated line break fixed
    assert "Contes du mercredi" not in r.text  # running header removed
    assert "\n2\n" not in r.text and not r.text.endswith("2")  # page numbers removed
    assert "— Je pourrai revenir ? demanda-t-il." in r.text
    if sys.platform == "darwin":
        assert r.ocr_pages == 1
        assert "partager son jardin" in r.text  # page 3 has no text layer: OCR


@mac_only
def test_image_ocr(samples):
    r = extract(samples / "affiche.png")
    assert "bibliothèque municipale" in r.text
    assert "Merci de votre compréhension" in r.text


def test_unsupported_and_missing_files(tmp_path):
    f = tmp_path / "a.xyz"
    f.write_text("x")
    with pytest.raises(ExtractError, match="pas pris en charge"):
        extract(f)
    with pytest.raises(ExtractError, match="introuvable"):
        extract(tmp_path / "absent.pdf")


def test_broken_pdf(tmp_path):
    f = tmp_path / "bad.pdf"
    f.write_bytes(b"%PDF-1.4 garbage")
    with pytest.raises(ExtractError):
        extract(f)
