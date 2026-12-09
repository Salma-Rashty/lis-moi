# PyInstaller spec for Lis-moi (macOS, arm64, onedir .app). Build with scripts/build.sh.
# -*- mode: python ; coding: utf-8 -*-

import json
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

ROOT = Path(SPECPATH)
SRC = ROOT / "src"
PKG = SRC / "lis_moi"
MODELS = ROOT / "models"

about = {}
exec((PKG / "__init__.py").read_text(), about)
VERSION = about["__version__"]

# --- models: only the files the voice catalog needs ------------------------------
catalog = json.loads((PKG / "voices.json").read_text(encoding="utf-8"))
model_files = set()
if any(v["engine"] == "kokoro" for v in catalog["voices"]):
    model_files |= {catalog["kokoro"]["model"], catalog["kokoro"]["voices"]}
for v in catalog["voices"]:
    if v["engine"] == "piper":
        model_files |= {f"{v['model']}.onnx", f"{v['model']}.onnx.json"}
if catalog.get("corrector"):  # GGUF model for AI text correction (llama.cpp)
    model_files.add(catalog["corrector"]["file"])
missing = [f for f in sorted(model_files) if not (MODELS / f).exists()]
if missing:
    raise SystemExit(f"Missing model files {missing}: run `uv run python scripts/download_models.py`")

datas = [(str(MODELS / f), "models") for f in sorted(model_files)]
datas += [
    (str(PKG / "voices.json"), "lis_moi"),
    (str(PKG / "resources"), "lis_moi/resources"),
]
# espeak-ng for Kokoro (loaded with ctypes) and its phoneme data
datas += collect_data_files("espeakng_loader")
# Piper's own espeak-ng data; skip data for languages we never use (Hebrew, Arabic, Lithuanian…)
datas += collect_data_files(
    "piper_tts",
    excludes=["hebrew/**", "lithuanian/**", "tashkeel/**", "train/**", "img/**", "templates/**", "**/*.c", "**/*.pyi"],
)
datas += collect_data_files("kokoro_onnx")  # config.json (default vocab)
datas += collect_data_files("phonemizer")
# packages that read their own version at runtime
for dist in ("kokoro-onnx", "onnxruntime", "phonemizer", "piper-tts", "numpy"):
    datas += copy_metadata(dist)

binaries = collect_dynamic_libs("espeakng_loader")
# llama.cpp (Metal, shaders embedded) and Apple's Foundation Models bridge are loaded with
# ctypes from <package>/lib, so they must keep that layout.
binaries += collect_dynamic_libs("llama_cpp")
binaries += [(src, dst) for src, dst in collect_dynamic_libs("apple_fm_sdk") if src.endswith(".dylib")]

hiddenimports = [
    "lis_moi.selftest",
    *collect_submodules("lis_moi.correction"),
    "lis_moi.correction_ui",
    "llama_cpp",
    "llama_cpp.llama_chat_format",
    "llama_cpp.llama_grammar",
    "jinja2",
    *collect_submodules("apple_fm_sdk"),
    "rapidfuzz",
    "rapidfuzz.distance.Levenshtein",
    "rapidfuzz.fuzz",
    "piper_tts.espeakbridge",
    "piper_tts.phonemize_espeak",
    "onnxruntime",
    "onnxruntime.capi._pybind_state",
    "Vision",
    "Quartz",
    "Foundation",
    "objc",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "sounddevice",
    "_sounddevice_data",
    "soxr",
    "docx",
    "striprtf.striprtf",
    "pypdfium2",
    "pypdfium2_raw",
    "PIL.Image",
    "PIL.PngImagePlugin",
]

excludes = [
    "tkinter", "matplotlib", "IPython", "pytest", "PyInstaller",
    "flask", "werkzeug",  # piper's optional HTTP server
    "llama_cpp.server", "fastapi", "uvicorn", "sse_starlette", "starlette_context", "pydantic_settings",
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtMultimedia", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtPdf",
    "PySide6.QtSvg", "PySide6.QtDBus", "PySide6.QtConcurrent", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtXml", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools",
]

a = Analysis(
    [str(PKG / "__main__.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Lis-moi",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    target_arch="arm64",
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Lis-moi")

DOC_TYPES = [
    ("Document PDF", ["com.adobe.pdf"]),
    ("Texte", ["public.plain-text", "net.daringfireball.markdown"]),
    ("Document Word", ["org.openxmlformats.wordprocessingml.document"]),
    ("Document RTF", ["public.rtf"]),
    ("Image", ["public.png", "public.jpeg", "public.heic", "public.tiff", "com.microsoft.bmp", "com.compuserve.gif", "org.webmproject.webp"]),
]

app = BUNDLE(
    coll,
    name="Lis-moi.app",
    icon=str(PKG / "resources" / "icon.icns"),
    bundle_identifier="io.github.lis-moi",
    version=VERSION,
    info_plist={
        "CFBundleName": "Lis-moi",
        "CFBundleDisplayName": "Lis-moi",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "CFBundleDevelopmentRegion": "fr",
        "CFBundleLocalizations": ["fr"],
        "LSMinimumSystemVersion": "13.0",
        "LSApplicationCategoryType": "public.app-category.education",
        "LSArchitecturePriority": ["arm64"],
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": True,  # the UI is designed for light mode
        "NSHumanReadableCopyright": "Lis-moi — logiciel libre (GPL-3.0)",
        "CFBundleDocumentTypes": [
            {"CFBundleTypeName": name, "CFBundleTypeRole": "Viewer", "LSItemContentTypes": utis, "LSHandlerRank": "Alternate"}
            for name, utis in DOC_TYPES
        ],
    },
)
