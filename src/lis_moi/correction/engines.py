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


def apple_status() -> tuple[bool, str]:
    """(available, French reason when not)."""
    major = int((platform.mac_ver()[0] or "0").split(".")[0])
    if major < 26:
        return False, "macOS 26 requis pour Apple Intelligence"
    try:
        import apple_fm_sdk as fm
    except Exception:  # noqa: BLE001 - ImportError, OSError when the framework is missing
        return False, "Apple Intelligence indisponible sur ce Mac"
    try:
        model = fm.SystemLanguageModel(
            guardrails=fm.SystemLanguageModelGuardrails.PERMISSIVE_CONTENT_TRANSFORMATIONS
        )
        ok, reason = model.is_available()
    except Exception as e:  # noqa: BLE001
        return False, f"Apple Intelligence indisponible ({e})"
    if ok:
        return True, ""
    R = fm.SystemLanguageModelUnavailableReason
    return False, {
        R.APPLE_INTELLIGENCE_NOT_ENABLED: "Apple Intelligence non activé",
        R.DEVICE_NOT_ELIGIBLE: "Mac non compatible avec Apple Intelligence",
        R.MODEL_NOT_READY: "Modèle Apple en cours de téléchargement",
    }.get(reason, "Apple Intelligence indisponible")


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


def bundled_status() -> tuple[bool, str]:
    p = bundled_path()
    if p is None or not p.exists():
        return False, "modèle intégré absent"
    try:
        import llama_cpp  # noqa: F401
    except Exception as e:  # noqa: BLE001
        return False, f"moteur llama.cpp indisponible ({e})"
    return True, ""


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

    Returns (engine_key or None, message)."""
    if preference == DISABLED:
        return None, "Correction IA désactivée"
    apple_ok, apple_why = apple_status() if preference in (AUTO, APPLE) else (False, "")
    if apple_ok:
        return APPLE, "Apple Intelligence (sur l'appareil)"
    bundled_ok, bundled_why = bundled_status()
    if preference == APPLE:
        if bundled_ok:
            return BUNDLED, f"{apple_why} → modèle intégré"
        return None, f"{apple_why} → nettoyage simple"
    if bundled_ok:
        info = bundled_info()
        name = f" ({info.name})" if info else ""
        if preference == BUNDLED:
            return BUNDLED, f"Modèle intégré{name}"
        return BUNDLED, f"{apple_why} → modèle intégré{name}"
    return None, f"{bundled_why.capitalize()} → nettoyage simple"


def create_engine(key: str) -> Engine:
    if key == APPLE:
        return AppleEngine()
    if key == BUNDLED:
        return LlamaEngine()
    raise EngineError(f"moteur inconnu : {key}")
