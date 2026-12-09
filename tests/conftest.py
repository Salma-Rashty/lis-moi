from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
MODELS = ROOT / "models"


@pytest.fixture
def samples() -> Path:
    return SAMPLES


def models_available() -> bool:
    return (MODELS / "kokoro-v1.0.int8.onnx").exists() and (MODELS / "fr_FR-tom-medium.onnx").exists()


requires_models = pytest.mark.skipif(not models_available(), reason="run scripts/download_models.py first")
