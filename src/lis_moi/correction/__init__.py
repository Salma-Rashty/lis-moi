"""Optional AI dialogue formatting of extracted text (fully on-device).

The text is cut into pieces; an engine (Apple's on-device model, or a bundled GGUF model
run by llama.cpp) says who says each piece; the result is a "Nom : texte" script that the
dialogue parser reads directly. The engine never writes text, so words can't change.
"""

from .corrector import ChunkReport, CorrectionResult, Corrector
from .engines import APPLE, AUTO, BUNDLED, CHOICES, DISABLED, create_engine, select_engine

__all__ = [
    "APPLE",
    "AUTO",
    "BUNDLED",
    "CHOICES",
    "DISABLED",
    "ChunkReport",
    "CorrectionResult",
    "Corrector",
    "create_engine",
    "select_engine",
]
