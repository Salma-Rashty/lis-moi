"""Optional AI correction of extracted text (fully on-device).

Engines: Apple's on-device model (Apple Intelligence) or a bundled GGUF model run by
llama.cpp. Every corrected chunk is checked by a similarity/word-count guard; chunks that
changed too much are replaced by the rule-based cleaning of the original.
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
