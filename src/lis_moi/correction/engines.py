"""Correction engines: Apple's on-device model (apple-fm-sdk) and a bundled GGUF model
(llama-cpp-python, Metal). Both return a list of segments for one chunk of text."""

from __future__ import annotations

import asyncio
import json
import platform
import threading
from dataclasses import dataclass
from pathlib import Path

from .. import paths
from .prompt import SCHEMA, SYSTEM_PROMPT, parse_json, user_message
from .render import Segment, segments_from_dicts

AUTO, APPLE, BUNDLED, DISABLED = "auto", "apple", "bundled", "disabled"
CHOICES = [
    (AUTO, "Automatique"),
    (APPLE, "Apple Intelligence"),
    (BUNDLED, "Modèle intégré"),
    (DISABLED, "Désactivé"),
]


class EngineError(RuntimeError):
    pass


class Engine:
    key = ""
    label = ""

    def correct(self, text: str, retry: bool = False) -> list[Segment]:
        raise NotImplementedError

    def close(self) -> None:
        pass


# ---------------------------------------------------------------- Apple


# Why Apple's model can't be used: stable codes (used by the start-up notice) and short labels.
APPLE_OLD_MACOS = "apple_old_macos"
APPLE_MISSING = "apple_missing"
APPLE_NOT_ENABLED = "apple_not_enabled"
APPLE_NOT_ELIGIBLE = "apple_not_eligible"
APPLE_NOT_READY = "apple_not_ready"
APPLE_ERROR = "apple_error"

APPLE_REASONS = {
    APPLE_OLD_MACOS: "macOS 26 requis pour Apple Intelligence",
    APPLE_MISSING: "Apple Intelligence indisponible sur ce Mac",
    APPLE_NOT_ENABLED: "Apple Intelligence non activé",
    APPLE_NOT_ELIGIBLE: "Mac non compatible avec Apple Intelligence",
    APPLE_NOT_READY: "Modèle Apple en cours de téléchargement",
    APPLE_ERROR: "Apple Intelligence indisponible",
}

# The app requires macOS 26.0. Anything newer that apple-fm-sdk offers (macOS 26.4 token counts,
# macOS 27 attachments and model variants) is not used here.
APPLE_MIN_MACOS = 26


def macos_version() -> tuple[int, int]:
    parts = (platform.mac_ver()[0] or "0").split(".") + ["0"]
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return 0, 0


def apple_check() -> tuple[bool, str | None, str]:
    """(available, reason code or None, technical detail)."""
    if macos_version()[0] < APPLE_MIN_MACOS:
        return False, APPLE_OLD_MACOS, platform.mac_ver()[0]
    try:
        # Imported lazily: the library links FoundationModels.framework (macOS 26+).
        import apple_fm_sdk as fm
    except Exception as e:  # noqa: BLE001 - ImportError, OSError when the framework is missing
        return False, APPLE_MISSING, str(e)
    try:
        model = fm.SystemLanguageModel(
            guardrails=fm.SystemLanguageModelGuardrails.PERMISSIVE_CONTENT_TRANSFORMATIONS
        )
        ok, reason = model.is_available()
    except Exception as e:  # noqa: BLE001
        return False, APPLE_ERROR, str(e)
    if ok:
        return True, None, ""
    R = fm.SystemLanguageModelUnavailableReason
    code = {
        R.APPLE_INTELLIGENCE_NOT_ENABLED: APPLE_NOT_ENABLED,
        R.DEVICE_NOT_ELIGIBLE: APPLE_NOT_ELIGIBLE,
        R.MODEL_NOT_READY: APPLE_NOT_READY,
    }.get(reason, APPLE_ERROR)
    return False, code, getattr(reason, "name", str(reason))


def apple_status() -> tuple[bool, str]:
    """(available, French reason when not)."""
    ok, code, _ = apple_check()
    return ok, "" if ok else APPLE_REASONS[code]


class AppleEngine(Engine):
    key = APPLE
    label = "Apple Intelligence"

    def __init__(self) -> None:
        import apple_fm_sdk as fm

        self.fm = fm
        self.model = fm.SystemLanguageModel(
            guardrails=fm.SystemLanguageModelGuardrails.PERMISSIVE_CONTENT_TRANSFORMATIONS
        )
        self.options = fm.GenerationOptions(sampling=fm.SamplingMode.greedy(), temperature=0.0)
        self.schema = SCHEMA

    def correct(self, text: str, retry: bool = False) -> list[Segment]:
        fm = self.fm

        async def run():
            # A fresh session per chunk keeps the small context window free.
            session = fm.LanguageModelSession(instructions=SYSTEM_PROMPT, model=self.model)
            return await session.respond(user_message(text, retry), json_schema=self.schema, options=self.options)

        try:
            result = asyncio.run(run())
        except fm.ExceededContextWindowSizeError as e:
            raise EngineError("texte trop long pour le modèle Apple") from e
        except fm.GuardrailViolationError as e:
            raise EngineError("refusé par les garde-fous d'Apple") from e
        except fm.FoundationModelsError as e:
            raise EngineError(f"erreur du modèle Apple : {e}") from e
        return segments_from_dicts(_content_to_items(result))


def _content_to_items(result) -> list[dict]:
    """GeneratedContent / dict / JSON string -> list of segment dicts."""
    if isinstance(result, str):
        return parse_json(result)
    for attr in ("to_dict", "value", "json"):
        v = getattr(result, attr, None)
        if v is None:
            continue
        v = v() if callable(v) else v
        if isinstance(v, str):
            return parse_json(v)
        if isinstance(v, dict):
            return v.get("segments") or []
    if isinstance(result, dict):
        return result.get("segments") or []
    return parse_json(json.dumps(result, default=lambda o: getattr(o, "__dict__", str(o))))


# ---------------------------------------------------------------- bundled GGUF


@dataclass
class BundledModelInfo:
    name: str
    file: str
    url: str = ""
    license: str = ""


def bundled_info() -> BundledModelInfo | None:
    data = json.loads(paths.catalog_path().read_text(encoding="utf-8"))
    c = data.get("corrector")
    return BundledModelInfo(**c) if c else None


def bundled_path() -> Path | None:
    info = bundled_info()
    return paths.models_dir() / info.file if info else None


BUNDLED_MISSING = "bundled_missing"
BUNDLED_RUNTIME = "bundled_runtime"
BUNDLED_LOAD = "bundled_load"

BUNDLED_REASONS = {
    BUNDLED_MISSING: "modèle intégré absent",
    BUNDLED_RUNTIME: "moteur llama.cpp indisponible",
    BUNDLED_LOAD: "le modèle intégré n'a pas pu démarrer",
}

# A GGUF file starts with these bytes; a truncated or damaged download usually doesn't.
GGUF_MAGIC = b"GGUF"


def bundled_check() -> tuple[bool, str | None, str]:
    """(usable, reason code or None, technical detail), without loading the model."""
    p = bundled_path()
    if p is None or not p.is_file():
        return False, BUNDLED_MISSING, str(p)
    try:
        with p.open("rb") as f:
            if f.read(4) != GGUF_MAGIC:
                return False, BUNDLED_MISSING, f"{p.name}: fichier endommagé"
    except OSError as e:
        return False, BUNDLED_MISSING, str(e)
    try:
        import llama_cpp  # noqa: F401
    except Exception as e:  # noqa: BLE001
        return False, BUNDLED_RUNTIME, str(e)
    return True, None, ""


def bundled_status() -> tuple[bool, str]:
    ok, code, detail = bundled_check()
    return ok, "" if ok else BUNDLED_REASONS[code]


class LlamaEngine(Engine):
    key = BUNDLED
    label = "Modèle intégré"

    _lock = threading.Lock()

    def __init__(self, model_path: str | Path | None = None, n_ctx: int = 6144) -> None:
        from llama_cpp import Llama, LlamaGrammar

        path = Path(model_path or bundled_path())
        info = bundled_info()
        if model_path is None and info:
            self.label = f"Modèle intégré ({info.name})"
        self.llm = Llama(
            model_path=str(path),
            n_ctx=n_ctx,
            n_gpu_layers=-1,
            seed=0,
            verbose=False,
        )
        self.grammar = LlamaGrammar.from_json_schema(json.dumps(SCHEMA), verbose=False)

    def correct(self, text: str, retry: bool = False) -> list[Segment]:
        n_in = len(self.llm.tokenize(text.encode("utf-8"), add_bos=False))
        with self._lock:
            out = self.llm.create_chat_completion(
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_message(text, retry)},
                ],
                temperature=0.0,
                top_k=1,
                repeat_penalty=1.0,
                max_tokens=int(n_in * 2.2) + 200,
                grammar=self.grammar,
            )
        raw = out["choices"][0]["message"]["content"] or ""
        try:
            return segments_from_dicts(parse_json(raw))
        except json.JSONDecodeError as e:
            raise EngineError("réponse du modèle incomplète") from e

    def close(self) -> None:
        try:
            self.llm.close()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- selection


def select_engine(preference: str = AUTO) -> tuple[str | None, str]:
    """Which engine to use, and a French explanation for the settings label.

    Returns (engine_key or None, message). See health.diagnose for the full check."""
    from .health import diagnose

    h = diagnose(preference)
    return h.engine, h.status


def create_engine(key: str) -> Engine:
    if key == APPLE:
        return AppleEngine()
    if key == BUNDLED:
        return LlamaEngine()
    raise EngineError(f"moteur inconnu : {key}")
