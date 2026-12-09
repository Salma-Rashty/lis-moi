# Third-party notices

Lis-moi is free software under the GNU General Public License v3.0 (see `LICENSE`).
The app bundles the models, voices and libraries below. Their own licenses apply to them.

## Voice models (bundled in the app, not stored in this repository)

| Voice | Files | Licence | Source |
|---|---|---|---|
| Kokoro-82M (engine for **Siwis**) | `kokoro-v1.0.int8.onnx`, `voices-v1.0.bin` | Apache-2.0 | [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), ONNX export by [thewh1teagle/kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) |
| Kokoro voice `ff_siwis` | inside `voices-v1.0.bin` | Apache-2.0 (model); trained on the SIWIS French Speech Synthesis Database, CC BY 4.0 | [SIWIS database](https://datashare.ed.ac.uk/handle/10283/2353) |
| Piper **Tom** (`fr_FR-tom-medium`) | `fr_FR-tom-medium.onnx` + `.json` | AGPL-3.0 (per the model card) | [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/tree/main/fr/fr_FR/tom/medium), dataset [Tjiho/French-tts-model-piper](https://git.bksp.space/Tjiho/French-tts-model-piper) |
| Piper **Pierre** and **Jessica** (`fr_FR-upmc-medium`) | `fr_FR-upmc-medium.onnx` + `.json` | CC BY-SA 4.0 (dataset) | [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/tree/main/fr/fr_FR/upmc/medium), datasets [upmc-jessica-data](https://github.com/marytts/upmc-jessica-data), [upmc-pierre-data](https://github.com/marytts/upmc-pierre-data) |

The AGPL-3.0 Tom voice can be distributed together with this GPL-3.0 program (GPL-3.0 §13).
Recordings made with the Pierre/Jessica voices may be subject to the CC BY-SA 4.0 attribution
and share-alike terms of the upmc datasets.

## Text-correction model (bundled in the app, not stored in this repository)

| Model | File | Licence | Source |
|---|---|---|---|
| Ministral 3 3B Instruct 2512, by Mistral AI | `mistralai_Ministral-3-3B-Instruct-2512-Q3_K_S.gguf` (Q3_K_S quantization, 1.6 GB) | Apache-2.0 | [mistralai/Ministral-3-3B-Instruct-2512](https://huggingface.co/mistralai/Ministral-3-3B-Instruct-2512), GGUF quantization by [bartowski](https://huggingface.co/bartowski/mistralai_Ministral-3-3B-Instruct-2512-GGUF) |

Apache-2.0 allows redistribution, including in a GPL-3.0 program, provided this notice and the
licence text are kept. The model file is unmodified apart from the quantization.

Apple Intelligence correction uses Apple's Foundation Models framework, which is part of macOS
26 and later. It is not redistributed: Lis-moi only calls it when it is present on the Mac.

## Software bundled in the app

| Component | Licence |
|---|---|
| [piper-tts](https://github.com/OHF-Voice/piper1-gpl) (includes espeak-ng) | GPL-3.0-or-later |
| [espeak-ng](https://github.com/espeak-ng/espeak-ng) (via espeakng-loader and piper-tts) | GPL-3.0-or-later |
| [espeakng-loader](https://github.com/thewh1teagle/espeakng-loader) | MIT |
| [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | MIT |
| [phonemizer](https://github.com/bootphon/phonemizer) | GPL-3.0-or-later |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT |
| [Qt 6](https://www.qt.io/) / [PySide6](https://doc.qt.io/qtforpython-6/) | LGPL-3.0 |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) and PDFium | BSD-3-Clause / Apache-2.0 |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc) (access to Apple Vision) | MIT |
| [python-docx](https://github.com/python-openxml/python-docx) | MIT |
| [striprtf](https://github.com/joshy/striprtf) | BSD-3-Clause |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) and PortAudio | MIT |
| [python-soxr](https://github.com/dofuuz/python-soxr) / libsoxr | LGPL-2.1-or-later |
| [NumPy](https://numpy.org/) | BSD-3-Clause |
| [Pillow](https://python-pillow.org/) | MIT-CMU |
| [lxml](https://lxml.de/) | BSD-3-Clause |
| [protobuf](https://github.com/protocolbuffers/protobuf), [flatbuffers](https://github.com/google/flatbuffers) | BSD-3-Clause, Apache-2.0 |
| CPython 3.12 | PSF-2.0 |
| [llama.cpp / ggml](https://github.com/ggml-org/llama.cpp) (Metal build) | MIT |
| [llama-cpp-python](https://github.com/abetlen/llama-cpp-python) | MIT |
| [apple-fm-sdk](https://github.com/apple/python-apple-fm-sdk) (Python bindings for Foundation Models) | Apache-2.0 |
| [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) | MIT |
| [Jinja2](https://github.com/pallets/jinja), [MarkupSafe](https://github.com/pallets/markupsafe) | BSD-3-Clause |
| [diskcache](https://github.com/grantjenks/python-diskcache) | Apache-2.0 |

Text recognition uses Apple's Vision framework, and M4A export uses `afconvert`. Both are part
of macOS and are not redistributed.

The source code of every bundled component is available from the links above. The exact
versions are pinned in `uv.lock`.
