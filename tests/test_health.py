"""Start-up check of the AI correction engines (no real engine is used)."""

import pytest

from lis_moi.correction import engines as E
from lis_moi.correction.health import (
    SETTINGS_APPLE_INTELLIGENCE,
    SETTINGS_SOFTWARE_UPDATE,
    diagnose,
)

APPLE_OK = lambda: (True, None, "")  # noqa: E731
BUNDLED_OK = lambda: (True, None, "")  # noqa: E731


def apple_fails(code):
    return lambda: (False, code, "détail")


def bundled_fails(code):
    return lambda: (False, code, "détail")


def codes(h):
    return [p.code for p in h.problems]


def test_all_good_auto_uses_apple_with_no_problem():
    h = diagnose(E.AUTO, apple=APPLE_OK, bundled=BUNDLED_OK)
    assert h.engine == E.APPLE and h.problems == []
    assert h.status == "Apple Intelligence (sur l'appareil)"


def test_disabled_checks_nothing():
    h = diagnose(E.DISABLED, apple=pytest.fail, bundled=pytest.fail)
    assert h.engine is None and h.problems == []


def test_apple_off_falls_back_to_bundled_with_settings_button():
    h = diagnose(E.AUTO, apple=apple_fails(E.APPLE_NOT_ENABLED), bundled=BUNDLED_OK)
    assert h.engine == E.BUNDLED
    assert codes(h) == [E.APPLE_NOT_ENABLED]
    p = h.problems[0]
    assert p.settings_url == SETTINGS_APPLE_INTELLIGENCE
    assert "Réglages Système" in p.body and "Apple Intelligence et Siri" in p.body
    assert "modèle intégré" in h.outcome
    assert h.status.startswith("Apple Intelligence non activé → modèle intégré")


@pytest.mark.parametrize(
    "code,url",
    [
        (E.APPLE_NOT_READY, SETTINGS_APPLE_INTELLIGENCE),
        (E.APPLE_NOT_ELIGIBLE, None),
        (E.APPLE_OLD_MACOS, SETTINGS_SOFTWARE_UPDATE),
        (E.APPLE_MISSING, SETTINGS_APPLE_INTELLIGENCE),
        (E.APPLE_ERROR, SETTINGS_APPLE_INTELLIGENCE),
    ],
)
def test_every_apple_reason_has_french_help(code, url):
    h = diagnose(E.AUTO, apple=apple_fails(code), bundled=BUNDLED_OK)
    p = h.problems[0]
    assert p.settings_url == url
    assert p.title and p.body.endswith(".")


def test_bundled_load_failure_is_caught_and_explained():
    def load():
        raise MemoryError("ggml_metal: out of memory")

    h = diagnose(E.BUNDLED, load_bundled=load, apple=pytest.fail, bundled=BUNDLED_OK)
    assert h.engine is None
    assert codes(h) == [E.BUNDLED_LOAD]
    assert "mémoire" in h.problems[0].body
    assert "out of memory" in h.problems[0].detail
    assert "nettoyage simple" in h.outcome and "lecture à voix haute" in h.outcome


def test_load_is_called_once_when_bundled_is_needed():
    calls = []
    diagnose(E.AUTO, load_bundled=lambda: calls.append(1), apple=APPLE_OK, bundled=BUNDLED_OK)
    assert calls == [1]  # Auto loads the backup model too


def test_apple_only_does_not_load_bundled_when_apple_works():
    h = diagnose(E.APPLE, load_bundled=pytest.fail, apple=APPLE_OK, bundled=pytest.fail)
    assert h.engine == E.APPLE and h.problems == []


def test_auto_with_missing_backup_keeps_apple_and_says_so():
    h = diagnose(E.AUTO, apple=APPLE_OK, bundled=bundled_fails(E.BUNDLED_MISSING))
    assert h.engine == E.APPLE
    assert codes(h) == [E.BUNDLED_MISSING]
    assert "sans modèle de secours" in h.status and "sans modèle de secours" in h.outcome
    assert "réinstallez Lis-moi" in h.problems[0].body


def test_nothing_works_means_simple_cleaning_and_two_problems():
    h = diagnose(E.AUTO, apple=apple_fails(E.APPLE_NOT_ELIGIBLE), bundled=bundled_fails(E.BUNDLED_RUNTIME))
    assert h.engine is None
    assert codes(h) == [E.APPLE_NOT_ELIGIBLE, E.BUNDLED_RUNTIME]
    assert h.status.endswith("→ nettoyage simple")


def test_bundled_preference_ignores_apple():
    h = diagnose(E.BUNDLED, apple=pytest.fail, bundled=BUNDLED_OK)
    assert h.engine == E.BUNDLED and h.problems == []
    assert h.status.startswith("Modèle intégré")


def test_bundled_check_rejects_damaged_file(tmp_path, monkeypatch):
    bad = tmp_path / "model.gguf"
    bad.write_bytes(b"<html>not a model</html>")
    monkeypatch.setattr(E, "bundled_path", lambda: bad)
    ok, code, detail = E.bundled_check()
    assert not ok and code == E.BUNDLED_MISSING and "endommagé" in detail
    monkeypatch.setattr(E, "bundled_path", lambda: tmp_path / "absent.gguf")
    assert E.bundled_check()[1] == E.BUNDLED_MISSING


def test_old_macos_reported_without_importing_the_sdk(monkeypatch):
    monkeypatch.setattr(E, "macos_version", lambda: (15, 6))
    ok, code, _ = E.apple_check()
    assert not ok and code == E.APPLE_OLD_MACOS


def test_hidden_notices_round_trip(tmp_path):
    from PySide6.QtCore import QSettings

    from lis_moi.correction_ui import hide_notices, hidden_notices, notices_to_show

    st = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    h = diagnose(E.AUTO, apple=apple_fails(E.APPLE_NOT_ENABLED), bundled=bundled_fails(E.BUNDLED_LOAD))
    assert len(notices_to_show(h, st)) == 2
    hide_notices(st, [E.APPLE_NOT_ENABLED])
    assert hidden_notices(st) == {E.APPLE_NOT_ENABLED}
    assert [p.code for p in notices_to_show(h, st)] == [E.BUNDLED_LOAD]  # a new problem still shows
    hide_notices(st, [E.BUNDLED_LOAD])
    assert notices_to_show(h, st) == []
