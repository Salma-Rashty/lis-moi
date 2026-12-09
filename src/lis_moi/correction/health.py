"""Start-up check of what AI dialogue formatting needs: which engine will be used, and for each problem
found a friendly French explanation with the fix (and the System Settings page, when there is
one). Nothing here is required for reading aloud: problems only change the formatting engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from . import engines as E

# System Settings panes (macOS 26). The pane id is the settings extension's bundle id.
SETTINGS_APPLE_INTELLIGENCE = "x-apple.systempreferences:com.apple.Siri-Settings.extension"
SETTINGS_SOFTWARE_UPDATE = "x-apple.systempreferences:com.apple.Software-Update-Settings.extension"

REINSTALL = (
    "Pour réparer, réinstallez Lis-moi : ouvrez Lis-moi.dmg et faites glisser Lis-moi dans "
    "le dossier Applications, en remplaçant l'ancienne version."
)


@dataclass(frozen=True)
class Problem:
    code: str
    title: str
    body: str
    settings_url: str | None = None
    detail: str = ""


@dataclass
class Health:
    preference: str
    engine: str | None  # APPLE, BUNDLED or None (rule-based cleaning only)
    status: str  # short text for the settings label
    problems: list[Problem] = field(default_factory=list)
    backup: str | None = None  # engine to try when the main one fails on a passage (Auto only)

    @property
    def outcome(self) -> str:
        """What Lis-moi does meanwhile, as one French sentence."""
        if self.engine == E.APPLE:
            return "En attendant, Lis-moi met les dialogues en forme avec Apple Intelligence, sur ce Mac."
        if self.engine == E.BUNDLED:
            return (
                "En attendant, Lis-moi met les dialogues en forme avec son modèle intégré, sur ce Mac : "
                "vous n'avez rien à faire."
            )
        return (
            "En attendant, la mise en forme IA est en pause : Lis-moi fait seulement un nettoyage simple "
            "du texte. La lecture à voix haute fonctionne normalement."
        )


def apple_problem(code: str, detail: str = "") -> Problem:
    if code == E.APPLE_NOT_ENABLED:
        return Problem(
            code,
            "Apple Intelligence est désactivée",
            "Lis-moi peut mettre les dialogues en forme avec Apple Intelligence, directement sur ce Mac et sans "
            "Internet. Pour l'activer, ouvrez Réglages Système → Apple Intelligence et Siri, puis "
            "activez Apple Intelligence.",
            SETTINGS_APPLE_INTELLIGENCE,
        )
    if code == E.APPLE_NOT_READY:
        return Problem(
            code,
            "Apple Intelligence n'est pas encore prête",
            "macOS télécharge le modèle d'Apple Intelligence. Laissez le Mac allumé et connecté à "
            "Internet, cela peut prendre un moment. L'avancement s'affiche dans Réglages Système → "
            "Apple Intelligence et Siri.",
            SETTINGS_APPLE_INTELLIGENCE,
        )
    if code == E.APPLE_NOT_ELIGIBLE:
        return Problem(
            code,
            "Apple Intelligence n'est pas disponible sur ce Mac",
            "Ce Mac, ou le pays choisi pour l'identifiant Apple, ne permet pas d'utiliser Apple Intelligence.",
        )
    if code == E.APPLE_OLD_MACOS:
        return Problem(
            code,
            "Apple Intelligence demande macOS 26 ou plus récent",
            "Mettez macOS à jour dans Réglages Système → Général → Mise à jour de logiciels.",
            SETTINGS_SOFTWARE_UPDATE,
            detail,
        )
    return Problem(
        code,
        "Apple Intelligence ne répond pas",
        "Lis-moi n'a pas pu utiliser Apple Intelligence. Vérifiez qu'elle est activée dans Réglages "
        "Système → Apple Intelligence et Siri. Redémarrer le Mac règle souvent le problème.",
        SETTINGS_APPLE_INTELLIGENCE,
        detail,
    )


def bundled_problem(code: str, detail: str = "") -> Problem:
    if code == E.BUNDLED_LOAD:
        return Problem(
            code,
            "Le modèle IA intégré n'a pas pu démarrer",
            "Il a besoin d'environ 2 Go de mémoire libre. Fermez les applications dont vous n'avez "
            "pas besoin, puis relancez Lis-moi. Si cela ne suffit pas : " + REINSTALL[0].lower() + REINSTALL[1:],
            None,
            detail,
        )
    if code == E.BUNDLED_RUNTIME:
        return Problem(code, "Le moteur du modèle intégré ne démarre pas", REINSTALL, None, detail)
    return Problem(
        code,
        "Le modèle IA intégré est introuvable",
        "Un fichier de Lis-moi manque ou est abîmé. " + REINSTALL,
        None,
        detail,
    )


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def diagnose(
    preference: str = E.AUTO,
    load_bundled: Callable[[], object] | None = None,
    apple: Callable[[], tuple[bool, str | None, str]] = E.apple_check,
    bundled: Callable[[], tuple[bool, str | None, str]] = E.bundled_check,
) -> Health:
    """Check the engines the preference can use.

    Auto uses the bundled model (it formats dialogue better, see docs/correction-eval.md) with
    Apple Intelligence as backup; a problem with the backup alone is not worth a notice.
    load_bundled, when given, really loads the bundled model (and should keep it for later), so
    a model that can't start (not enough memory, Metal error) is caught at start-up too."""
    if preference == E.DISABLED:
        return Health(preference, None, "Mise en forme IA désactivée")

    def check_bundled() -> tuple[bool, str | None, str]:
        ok, code, detail = bundled()
        if ok and load_bundled is not None:
            try:
                load_bundled()
            except Exception as e:  # noqa: BLE001
                return False, E.BUNDLED_LOAD, str(e)
        return ok, code, detail

    info = E.bundled_info()
    name = f" ({info.name})" if info else ""
    problems: list[Problem] = []
    bundled_ok = apple_ok = False
    bundled_code = apple_code = None

    if preference == E.APPLE:
        apple_ok, apple_code, detail = apple()
        if not apple_ok:
            problems.append(apple_problem(apple_code, detail))
            bundled_ok, bundled_code, detail = check_bundled()  # fallback
            if not bundled_ok:
                problems.append(bundled_problem(bundled_code, detail))
    else:
        bundled_ok, bundled_code, detail = check_bundled()
        if not bundled_ok:
            problems.append(bundled_problem(bundled_code, detail))
        if preference == E.AUTO:
            apple_ok, apple_code, a_detail = apple()
            if not apple_ok and not bundled_ok:
                problems.append(apple_problem(apple_code, a_detail))

    apple_why = E.APPLE_REASONS.get(apple_code, "")
    bundled_why = E.BUNDLED_REASONS.get(bundled_code, "")
    if preference == E.APPLE and apple_ok:
        engine, status = E.APPLE, "Apple Intelligence (sur l'appareil)"
    elif bundled_ok:
        engine = E.BUNDLED
        status = f"Modèle intégré{name}"
        if preference == E.AUTO and apple_ok:
            status += ", Apple Intelligence en secours"
        elif preference == E.APPLE:
            status = f"{apple_why} → modèle intégré{name}"
    elif apple_ok:
        engine, status = E.APPLE, f"{_cap(bundled_why)} → Apple Intelligence"
    else:
        engine = None
        status = f"{_cap(bundled_why or apple_why)} → nettoyage simple"
    backup = None
    if preference == E.AUTO and bundled_ok and apple_ok:
        backup = E.APPLE if engine == E.BUNDLED else E.BUNDLED
    return Health(preference, engine, status, problems, backup)
