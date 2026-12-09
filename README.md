# Lis-moi

**Français** · [English](#english)

Lis-moi est une application pour Mac qui lit à voix haute des textes en français, avec des voix
naturelles. Elle fonctionne entièrement **hors connexion** : rien n'est envoyé sur Internet.

Elle lit un texte avec une seule voix (mode **Narrateur**), ou attribue une voix différente à
chaque personnage d'un dialogue (mode **Dialogue**).

![Lis-moi lit un dialogue : la phrase en cours est surlignée en jaune](docs/screenshot.png)

## Utilisation

### Installer

Lis-moi fonctionne sur un Mac avec puce Apple (M1 ou plus récent) et **macOS 26 (Tahoe) ou plus
récent**. Il n'y a rien d'autre à installer : ni Xcode, ni Python, ni connexion Internet.

1. Ouvrez le fichier **Lis-moi.dmg**.
2. Faites glisser **Lis-moi** sur le dossier **Applications**.
3. Ouvrez Lis-moi depuis le dossier Applications ou le Launchpad.

**La première fois, macOS peut bloquer l'application** avec un message comme « Impossible de
vérifier le développeur » ou « Apple n'a pas pu vérifier… ». L'application n'est pas vendue sur
l'App Store, ce message est donc normal. Pour l'ouvrir :

1. Fermez le message (cliquez sur **OK** ou **Terminé**, pas sur « Placer dans la corbeille »).
2. Ouvrez **Réglages Système → Confidentialité et sécurité**.
3. Descendez jusqu'à la section **Sécurité** : vous y verrez « Lis-moi a été bloquée… ».
   Cliquez sur **Ouvrir quand même**.
4. Confirmez avec votre mot de passe ou Touch ID, puis cliquez sur **Ouvrir**.

Vous n'aurez à le faire qu'une seule fois.

### Lire un texte

1. **Glissez un fichier** dans la fenêtre, ou cliquez sur **Ouvrir un fichier…**
   Formats acceptés : PDF, photos et images (PNG, JPG, HEIC…), Word (.docx), RTF, texte (.txt, .md).
   Vous pouvez aussi coller un texte directement (⌘V ou bouton **Coller le texte**).
2. Le texte apparaît et vous pouvez le corriger. Les PDF scannés et les photos sont reconnus
   automatiquement. Relisez-les rapidement, car la reconnaissance peut faire quelques erreurs.
3. Choisissez le mode :
   - **Narrateur** : tout le texte est lu par la voix choisie.
   - **Dialogue** : Lis-moi repère les personnages et vous choisissez une voix pour chacun.
     Le récit autour des répliques est lu par la voix de la narration.
4. Cliquez sur **Lire**. La phrase lue est surlignée en jaune.
   **Pause**, **Reprendre** et **Arrêter** contrôlent la lecture. Le curseur **Vitesse** va de 0,7× à 1,5×.
5. **Enregistrer l'audio…** crée un fichier **M4A** (compact, pour l'iPhone ou l'app Musique) ou
   **WAV** avec tout le texte.

Le bouton **Écouter** à côté de chaque voix fait entendre un court extrait.

### Correction IA du texte

Les textes issus d'une photo ou d'un PDF contiennent souvent des fautes de reconnaissance, des
lignes coupées ou des dialogues mal présentés. Quand **✨ Correction IA** est cochée (c'est le
réglage par défaut), Lis-moi corrige le texte juste après l'avoir ouvert, **sur votre Mac, sans
Internet** :

- fautes de reconnaissance, accents et ponctuation française (espaces avant « : ; ! ? », guillemets) ;
- lignes et paragraphes reconstitués ;
- répliques présentées en `Nom : texte` quand le nom est écrit, sinon en `— texte` ;
- le récit reste du récit.

La correction ne réécrit pas, ne résume pas et ne change pas le style. Si un passage corrigé
s'éloigne trop de l'original (mots ajoutés, supprimés ou remplacés), Lis-moi garde l'original pour
ce passage et le signale.

Une fois la correction terminée, la fenêtre **Vérifier la correction** montre l'avant et l'après
(vert : ajouté, rouge : supprimé, orange : passage gardé tel quel). Vous pouvez retoucher le texte
corrigé, puis cliquer sur **Accepter** ou **Garder l'original**. Le bouton **Corriger le texte**
relance la correction sur le texte affiché.

Le moteur se choisit dans la liste sous la case à cocher :

| Choix | Ce qu'il fait |
|---|---|
| **Auto** | Apple Intelligence si elle est disponible, avec le modèle intégré en secours ; sinon le modèle intégré |
| **Apple** | Apple Intelligence (macOS 26 ou plus récent, Apple Intelligence activée dans les Réglages) |
| **Modèle intégré** | Ministral 3 3B, inclus dans l'application (fonctionne sur tout Mac Apple Silicon) |
| **Désactivé** | Seulement le nettoyage simple |

La ligne « Actif : … » indique le moteur utilisé et, le cas échéant, pourquoi un autre n'est pas
disponible.

**Au démarrage**, Lis-moi vérifie que la correction IA a tout ce qu'il lui faut. Si quelque chose
manque (Apple Intelligence désactivée ou en cours de téléchargement, modèle intégré abîmé ou
mémoire insuffisante), une fenêtre explique le problème et comment le régler. Le bouton **Ouvrir
les Réglages** ouvre directement la bonne page des Réglages Système. Lis-moi continue de fonctionner
en attendant : avec le modèle intégré, ou avec un simple nettoyage du texte. Cochez **Ne plus
afficher ce message** pour ne plus voir cet avertissement (un autre problème sera quand même signalé).

### Dialogues reconnus

| Écriture | Exemple |
|---|---|
| Nom suivi de deux-points | `Marie : Bonjour !` |
| Tiret en début de ligne (les personnages alternent) | `— Tu viens ?` / `— Oui !` |
| Guillemets | `« J'arrive », dit-elle.` |

Les incises comme « dit-il » ou « s'exclama Marie » sont lues par la voix de la narration.

### Voix incluses

| Voix | Type |
|---|---|
| Siwis | femme, très naturelle (Kokoro) |
| Tom | homme (Piper) |
| Pierre | homme (Piper) |
| Jessica | femme (Piper) |

---

<a id="english"></a>

## English

Lis-moi ("read to me") is a macOS app that reads French text aloud with natural voices,
**fully offline**. It reads with one narrator voice, or gives each character in a dialogue a
voice of its own.

- Opens PDF (text layer, and OCR for scanned pages), images (OCR), .docx, .rtf, .txt and .md
  files, or pasted text.
- Cleans text from PDFs: hyphenated line breaks, wrapped lines, page numbers, running headers,
  spaces and quotes.
- Detects French dialogue conventions: `Nom : texte`, lines starting with a dash (—, – or -),
  and « guillemets ». Speech tags ("dit-il") go to the narrator.
- Reads sentence by sentence in the background, so audio starts quickly and long documents work.
  The sentence being read is highlighted.
- Play, pause/resume and stop controls, a 0.7×–1.5× speed slider, and a preview for each voice.
- Exports the whole text to WAV or M4A.
- Optional on-device AI correction (see below).

### AI text correction

After a file is opened or text is pasted, Lis-moi can fix OCR errors, French typography, broken
lines and paragraphs, and lay out dialogue as `Nom : texte` (when the name is written as a
label) or `— texte`. Everything runs locally. It must not rewrite, summarize, translate, add or
remove content.

- **Engines.** *Auto* (default) uses Apple Intelligence through
  [apple-fm-sdk](https://pypi.org/project/apple-fm-sdk/) when it is available (macOS 26+,
  Apple Intelligence on), with the bundled model as a per-chunk backup. Otherwise it uses the
  bundled **Ministral 3 3B Instruct 2512** (Q3_K_S GGUF, 1.6 GB, Apache-2.0) through
  llama-cpp-python with Metal. If neither works, only the rule-based cleaning runs. The user can
  force *Apple*, *Modèle intégré* or *Désactivé*.
- **How it stays faithful.** Text is split into paragraph-aligned chunks of about 1,100 characters
  with 220 characters of overlap. The model returns structured segments
  (`narration`/`dialogue`, speaker, text) under a JSON schema at temperature 0. Lis-moi
  formats them itself, keeps a speaker name only if that label appears in the source, and
  stitches the chunks by aligning the overlaps. A guard compares each chunk with the original
  (similarity ≥ 0.85, word count within 8 %, no new or dropped words beyond OCR-style edits). A
  failing chunk is retried once, then given to the backup engine, then kept as the rule-cleaned
  original and flagged in the review dialog.
- **Review.** A diff dialog shows before and after, with the corrected side editable, and
  *Accepter* / *Garder l'original* buttons.
- **Start-up check.** At launch, a background check (`correction/health.py`) asks Apple's model
  whether it is available and loads the bundled model. Each problem (Apple Intelligence off, model
  still downloading, Mac not eligible, bundled model missing, damaged or out of memory) gets a
  French explanation, the fix, what Lis-moi does meanwhile and, where there is one, an *Ouvrir
  les Réglages* button for the right System Settings pane. *Ne plus afficher ce message* hides
  that problem for good; a different problem still shows. A file opened during the check is
  corrected as soon as it ends.

Evaluation on the noisy samples in `samples/noisy/` (full results in
[docs/correction-eval.md](docs/correction-eval.md)):

| Engine | Mean CER | Turns detected | Lines correct | Time (5 samples) | Rejected chunks |
|---|---|---|---|---|---|
| Rules only | 0.059 | 5/20 | 12/33 | 0 s | — |
| Apple Intelligence | 0.009 | 17/20 | 25/33 | 25 s | 1 |
| Auto (Apple + bundled backup) | 0.001 | 20/20 | 30/33 | 31 s | 0 |
| Ministral 3 3B Q3_K_S (bundled) | 0.001 | 20/20 | 31/33 | 21 s | 0 |
| Qwen3.5 2B Q4_K_M | 0.012 | 18/20 | 27/33 | 31 s | 0 |
| Luth 2 2B Q4_K_M | 0.011 | 16/20 | 27/33 | 32 s | 0 |

Re-run it with:

```sh
uv run python scripts/eval_correction.py --engines rules apple auto bundled path/to/other.gguf
```

### Installing (for the person you send it to)

Lis-moi needs an Apple Silicon Mac with macOS 26 (Tahoe) or later. Open `Lis-moi.dmg` and drag
**Lis-moi** onto **Applications**. The app is not notarized, so the
first launch is blocked. Click **Done**/**OK** in the message, then open **System Settings →
Privacy & Security**, scroll to **Security**, click **Open Anyway** next to "Lis-moi was
blocked…", and confirm. This is only needed once.

### Building

Requirements to build: a Mac with Apple Silicon (arm64), Xcode with the macOS 26 SDK or later
(apple-fm-sdk is compiled with Swift), and [uv](https://docs.astral.sh/uv/).

The app runs on **macOS 26.0 or later**, even when built on a newer macOS. Every compiled part
targets 26.0: llama-cpp-python through `MACOSX_DEPLOYMENT_TARGET`/`CMAKE_OSX_DEPLOYMENT_TARGET`,
and apple-fm-sdk through its Swift package (`.macOS(.v26)`; the few newer APIs it wraps are behind
`#available` checks, weak-linked or back-deployed, and Lis-moi doesn't use them). `build.sh` fails
if any binary in the app needs a newer macOS:

```sh
uv run python scripts/check_macos_target.py dist/Lis-moi.app --max 26.0
```

The target Mac needs neither Xcode nor the Command Line Tools: the app links only system
libraries (FoundationModels, the Swift runtime in `/usr/lib/swift`, Metal) and what it bundles. Homebrew is not needed, and the system Python is never used.

```sh
./scripts/build.sh            # uv sync → download models → tests → PyInstaller → codesign → dmg
SKIP_TESTS=1 ./scripts/build.sh
```

This produces `dist/Lis-moi.app` (about 2.0 GB) and `dist/Lis-moi.dmg` (about 1.92 GB, LZMA
compressed, under GitHub's 2 GB release limit). The app contains Python, Qt, ONNX Runtime,
espeak-ng, llama.cpp, the voice models and the 1.6 GB correction model.

`llama-cpp-python` is compiled from source with Metal. `build.sh` sets the flags for you; to sync
by hand, export the same variables first:

```sh
export MACOSX_DEPLOYMENT_TARGET=26.0
export CMAKE_ARGS="-DGGML_METAL=on -DGGML_METAL_EMBED_LIBRARY=on -DGGML_NATIVE=off \
  -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod+fp16 -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=26.0 -DLLAMA_BUILD_TESTS=off -DLLAMA_BUILD_EXAMPLES=off"
uv sync --reinstall-package llama-cpp-python --no-cache   # uv would reuse an older build
``` It does not need anything
installed on the target Mac, and it never connects to the internet.

Development:

```sh
uv python install 3.12
uv sync
uv run python scripts/download_models.py   # into models/ (gitignored)
uv run pytest                              # 96 tests
uv run python -m lis_moi                   # run the app
```

To check a built app end to end without the GUI (all samples, every voice, WAV and M4A export,
each correction engine and the start-up check):

```sh
dist/Lis-moi.app/Contents/MacOS/Lis-moi --selftest samples /tmp/lismoi-out
```

### Project layout

| Path | What it does |
|---|---|
| `src/lis_moi/extract.py`, `ocr.py` | File reading; PDF via pypdfium2; OCR via Apple Vision (fr-FR + en-US, accurate mode) |
| `src/lis_moi/cleaning.py` | French text cleaning |
| `src/lis_moi/dialogue.py` | Sentence splitting and dialogue/speaker detection, with character offsets for highlighting |
| `src/lis_moi/tts.py`, `voices.json` | Voice registry: Kokoro (`ff_siwis`) and Piper voices, all resampled to 24 kHz |
| `src/lis_moi/pipeline.py`, `audio.py`, `player.py` | Utterances and pauses, WAV/M4A rendering (`afconvert`), streaming playback |
| `src/lis_moi/correction/` | AI correction: engines (Apple, llama.cpp), prompt and schema, chunking and stitching, guard, rendering |
| `src/lis_moi/app.py`, `correction_ui.py` | PySide6 user interface, correction settings and review dialog |
| `scripts/` | `build.sh`, `check_macos_target.py`, `download_models.py`, `eval_correction.py`, `make_icon.py`, `make_samples.py`, `make_noisy_samples.py` |
| `samples/` | Sample French dialogue, a PDF with one scanned page, an image; `noisy/` holds messy inputs with expected corrections |

### Adding a voice

Add an entry to `src/lis_moi/voices.json` with `"engine": "piper"` and a model name from
[rhasspy/piper-voices → fr/fr_FR](https://huggingface.co/rhasspy/piper-voices/tree/main/fr/fr_FR)
(e.g. `fr_FR-gilles-low`, or `fr_FR-mls-medium` with a `"speaker"`). Then run
`scripts/download_models.py` and rebuild.

### Changing the correction model

The bundled model is the `"corrector"` entry in `voices.json` (file name, pinned download URL,
licence). Any instruct GGUF that llama.cpp supports can go there; compare it first with
`scripts/eval_correction.py --engines rules bundled path/to/new.gguf`. Keep the dmg under 2 GB:
the rest of the app takes about 300 MB.

### Licence

GPL-3.0 (see [LICENSE](LICENSE)), because piper-tts and espeak-ng are GPL-3.0. Voice and library
licences are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
